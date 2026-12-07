import time
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, Any, List, Tuple
from uuid import UUID

from src.application.dtos.legacy_dtos import LegacyVagaDTO
from src.application.factories.entity_factory import EntityFactory
from src.domain.entities.job import JobEntity
from src.domain.enums.job_enums import JobStatus
from src.domain.ports.inbound.step_migration_port import StepMigrationPort
from src.domain.ports.outbound.source_database_port import SourceDatabasePort
from src.domain.ports.outbound.target_database_port import TargetDatabasePort
from src.domain.ports.outbound.id_mapping_port import IdMappingPort
from src.domain.ports.outbound.migration_reporter_port import MigrationReporterPort
from src.domain.ports.outbound.job_closing_warning_marker_port import JobClosingWarningMarkerPort

# Mesmo fuso e mesma janela do JobLifecycleScheduler do backend (America/Maceio não tem horário de verão).
BACKEND_ZONE = timezone(timedelta(hours=-3))
CLOSING_WARNING_DAYS = 7


class MigrateJobsUseCase(StepMigrationPort):
    """
    Caso de Uso: Migração de Vagas para a tabela job.
    ATENÇÃO: A tabela Recruiter foi descontinuada no novo schema.
    Este caso de uso elimina o campo RecrutadorId e vincula a oportunidade
    diretamente à organização conveniada (company_id).
    """

    def __init__(
        self,
        source_db: SourceDatabasePort,
        target_db: TargetDatabasePort,
        id_mapper: IdMappingPort,
        reporter: MigrationReporterPort,
        batch_size: int = 250,
        closing_warning_marker: JobClosingWarningMarkerPort | None = None,
        today_provider: Callable[[], date] | None = None,
    ):
        self.source_db = source_db
        self.target_db = target_db
        self.id_mapper = id_mapper
        self.reporter = reporter
        self.batch_size = batch_size
        self.closing_warning_marker = closing_warning_marker
        self.today_provider = today_provider or (lambda: datetime.now(BACKEND_ZONE).date())

    def _closing_date_in_warning_window(self, job: JobEntity, today: date) -> date | None:
        """Data de encerramento se a vaga entraria no aviso de 'encerra em até 7 dias' do backend."""
        if job.status != JobStatus.OPEN or job.closing_date is None:
            return None
        closing = job.closing_date
        if isinstance(closing, datetime):
            closing = closing.date()
        if not isinstance(closing, date):
            return None
        if today <= closing <= today + timedelta(days=CLOSING_WARNING_DAYS):
            return closing
        return None

    def _suppress_closing_warnings(self, pending: List[Tuple[UUID, date]], dry_run: bool) -> Tuple[int, int]:
        """Marca no backend os avisos de encerramento como já enviados. Devolve (marcadas, falhas)."""
        if not pending:
            return 0, 0
        if dry_run:
            self.reporter.log_info(
                f"Aviso de encerramento: {len(pending)} vaga(s) aberta(s) encerram em até {CLOSING_WARNING_DAYS} dias "
                "e seriam marcadas como já avisadas no Redis do backend."
            )
            return 0, 0
        if self.closing_warning_marker is None or not self.closing_warning_marker.is_configured():
            self.reporter.log_error(
                f"Aviso de encerramento: {len(pending)} vaga(s) aberta(s) encerram em até {CLOSING_WARNING_DAYS} dias, "
                "mas o Redis do backend não está configurado (TARGET_REDIS_* / TARGET_PROD_REDIS_*). "
                "Sem a marcação, o backend enviará o e-mail de encerramento para essas empresas na próxima rotina das 9h."
            )
            return 0, len(pending)

        failures = 0
        last_error: Exception | None = None
        for job_id, closing in pending:
            try:
                self.closing_warning_marker.mark_closing_warning_sent(job_id, closing)
            except Exception as e:
                failures += 1
                last_error = e
        if failures:
            self.reporter.log_error(
                f"Aviso de encerramento: {failures}/{len(pending)} vaga(s) não puderam ser marcadas como já avisadas.",
                last_error,
            )
        marked = len(pending) - failures
        if marked:
            self.reporter.log_info(
                f"Aviso de encerramento: {marked} vaga(s) marcadas como já avisadas no Redis do backend "
                "(o e-mail de 'encerra em até 7 dias' não será enviado para elas)."
            )
        return marked, failures

    def execute(self, dry_run: bool = False) -> Dict[str, Any]:
        start_time = time.time()
        self.reporter.log_step_start("Vagas -> [job] (Desacoplamento de Recruiter)")

        # 1. Carregar mapa auxiliar de Recrutador -> Empresa para fallback
        recruiter_empresa_map: Dict[Any, Any] = {}
        for rec in self.source_db.get_recruiters():
            rec_id = rec.get("id") or rec.get("Id") or rec.get("UsuarioId")
            emp_id = rec.get("EmpresaId")
            if rec_id and emp_id:
                recruiter_empresa_map[rec_id] = emp_id

        extracted_count = 0
        migrated_count = 0
        skipped_count = 0
        errors_count = 0

        jobs: List[JobEntity] = []
        today = self.today_provider()
        pending_warnings: List[Tuple[UUID, date]] = []

        def flush_jobs_batch():
            nonlocal migrated_count, errors_count
            if not dry_run and jobs:
                try:
                    saved = self.target_db.save_jobs(jobs)
                    migrated_count += saved
                    if saved < len(jobs):
                        diff = len(jobs) - saved
                        errors_count += diff
                        self.reporter.log_error(f"{diff} vagas não puderam ser persistidas no banco de destino.")
                except Exception as e:
                    errors_count += len(jobs)
                    self.reporter.log_error(f"Erro ao salvar lote de vagas: {e}", e)
                finally:
                    jobs.clear()
            elif dry_run and jobs:
                migrated_count += len(jobs)
                jobs.clear()

        for row in self.source_db.get_vagas():
            extracted_count += 1
            vaga_legacy_id = row.get("VagaId") or row.get("Id") or row.get("_pk")
            try:
                dto = LegacyVagaDTO(
                    id=vaga_legacy_id,
                    empresa_id=row.get("EmpresaId"),
                    titulo=row.get("Titulo"),
                    descricao=row.get("Descricao"),
                    data_publicacao=row.get("DataPublicacao") or row.get("DataCriacao"),
                    data_atualizacao=row.get("DataAtualizacao") or row.get("DataCriacao"),
                    data_encerramento=row.get("DataEncerramento"),
                    segmento=row.get("Segmento"),
                    modalidade=row.get("Modalidade"),
                    tipo=row.get("Tipo"),
                    pcd=row.get("PCD"),
                    escolaridade_minima=row.get("EscolaridadeMinima"),
                    idade_minima=row.get("IdadeMinima"),
                    status=row.get("Status"),
                    salario=row.get("Salario"),
                    salario_maximo=row.get("SalarioMaximo"),
                    beneficios=row.get("Beneficios"),
                    recrutador_id=row.get("RecrutadorId"),
                    mostrar_email_contato=row.get("MostrarEmailContato"),
                    mostrar_salario=row.get("MostrarSalario"),
                    mostrar_telefone_contato=row.get("MostrarTelefoneContato"),
                    quantidade_vagas=row.get("QuantidadeVagas"),
                )

                job_entity = EntityFactory.create_job_from_legacy(
                    dto, self.id_mapper, recruiter_empresa_map=recruiter_empresa_map
                )

                if job_entity is None:
                    self.reporter.log_warning(
                        f"Vaga {dto.id} ('{dto.titulo}') ignorada: empresa correspondente não localizada."
                    )
                    skipped_count += 1
                    continue

                jobs.append(job_entity)
                closing_in_window = self._closing_date_in_warning_window(job_entity, today)
                if closing_in_window:
                    pending_warnings.append((job_entity.id, closing_in_window))

                if len(jobs) >= self.batch_size:
                    flush_jobs_batch()

            except Exception as e:
                errors_count += 1
                self.reporter.log_error(f"Erro ao processar vaga legada {vaga_legacy_id}: {e}", e)

        flush_jobs_batch()
        warnings_suppressed, warning_failures = self._suppress_closing_warnings(pending_warnings, dry_run)
        errors_count += warning_failures

        duration = time.time() - start_time
        self.reporter.log_info("Regra de Recruiter: Todas as vagas foram vinculadas diretamente às empresas contratantes.")
        self.reporter.log_step_completed("Vagas de Emprego", extracted_count, migrated_count, skipped_count)

        return {
            "step": "jobs",
            "extracted": extracted_count,
            "migrated": migrated_count,
            "skipped": skipped_count,
            "errors": errors_count,
            "closing_warnings_suppressed": warnings_suppressed,
            "duration_seconds": duration,
        }
