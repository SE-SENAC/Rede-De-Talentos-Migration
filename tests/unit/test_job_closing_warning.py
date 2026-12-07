from datetime import date, datetime
from unittest.mock import MagicMock
from uuid import UUID

from src.application.factories.uuid_factory import UUIDFactory
from src.application.use_cases.migrate_jobs_use_case import MigrateJobsUseCase
from src.domain.ports.outbound.job_closing_warning_marker_port import JobClosingWarningMarkerPort
from src.infrastructure.id_mapping.in_memory_id_mapper import InMemoryIdMapper
from src.infrastructure.scheduler.redis_job_closing_warning_marker import RedisJobClosingWarningMarker

TODAY = date(2026, 12, 7)


class FakeMarker(JobClosingWarningMarkerPort):
    def __init__(self, configured: bool = True, fail: bool = False):
        self.configured = configured
        self.fail = fail
        self.marked: list[tuple[UUID, date]] = []

    def is_configured(self) -> bool:
        return self.configured

    def mark_closing_warning_sent(self, job_id: UUID, closing_date: date) -> None:
        if self.fail:
            raise ConnectionError("redis fora do ar")
        self.marked.append((job_id, closing_date))


def _vaga(vaga_id: int, status: str, encerramento: datetime | None) -> dict:
    return {
        "VagaId": vaga_id,
        "EmpresaId": 100,
        "Titulo": "Auxiliar Administrativo",
        "Descricao": "Atividades administrativas gerais",
        "Status": status,
        "DataPublicacao": datetime(2026, 11, 1),
        "DataEncerramento": encerramento,
    }


def _use_case(vagas: list[dict], marker: JobClosingWarningMarkerPort | None):
    source = MagicMock()
    source.get_recruiters.return_value = iter([])
    source.get_vagas.return_value = iter(vagas)
    target = MagicMock()
    target.save_jobs.side_effect = lambda jobs: len(jobs)
    mapper = InMemoryIdMapper()
    mapper.set_mapping("company", 100, UUIDFactory.create_deterministic("company", 100))
    reporter = MagicMock()
    use_case = MigrateJobsUseCase(
        source, target, mapper, reporter,
        closing_warning_marker=marker, today_provider=lambda: TODAY,
    )
    return use_case, reporter


VAGAS = [
    _vaga(1, "aprovada", datetime(2026, 12, 7, 23, 59)),   # encerra hoje -> janela
    _vaga(2, "aprovada", datetime(2026, 12, 14)),          # 7 dias -> janela
    _vaga(3, "aprovada", datetime(2026, 12, 15)),          # 8 dias -> fora (aviso legítimo depois)
    _vaga(4, "aprovada", datetime(2026, 12, 1)),           # vencida -> CLOSED
    _vaga(5, "finalizada", datetime(2026, 12, 10)),        # não está aberta
    _vaga(6, "aprovada", None),                            # sem data de encerramento
]


def test_marks_only_open_jobs_closing_within_seven_days():
    marker = FakeMarker()
    use_case, _ = _use_case(VAGAS, marker)

    result = use_case.execute()

    assert sorted(marker.marked, key=lambda m: m[1]) == [
        (UUIDFactory.create_deterministic("job", 1), date(2026, 12, 7)),
        (UUIDFactory.create_deterministic("job", 2), date(2026, 12, 14)),
    ]
    assert result["closing_warnings_suppressed"] == 2
    assert result["errors"] == 0


def test_dry_run_does_not_touch_redis():
    marker = FakeMarker()
    use_case, _ = _use_case(VAGAS, marker)

    result = use_case.execute(dry_run=True)

    assert marker.marked == []
    assert result["closing_warnings_suppressed"] == 0
    assert result["errors"] == 0


def test_missing_redis_configuration_is_reported_as_error():
    use_case, reporter = _use_case(VAGAS, FakeMarker(configured=False))

    result = use_case.execute()

    assert result["errors"] == 2
    assert result["closing_warnings_suppressed"] == 0
    assert any("não está configurado" in call.args[0] for call in reporter.log_error.call_args_list)


def test_redis_failure_is_reported_as_error():
    use_case, _ = _use_case(VAGAS, FakeMarker(fail=True))

    result = use_case.execute()

    assert result["errors"] == 2
    assert result["closing_warnings_suppressed"] == 0


def test_no_jobs_in_window_needs_no_redis():
    use_case, _ = _use_case([_vaga(3, "aprovada", datetime(2026, 12, 20))], None)

    result = use_case.execute()

    assert result["errors"] == 0


def test_redis_key_matches_backend_format():
    job_id = UUID("6F1C2B9A-0000-4000-8000-0000000000AB")

    key = RedisJobClosingWarningMarker.build_key(job_id, date(2026, 12, 14))

    # JobLifecycleScheduler: "job-closing-warning:" + job.getId() + ":" + closingLocalDate,
    # prefixado por DistributedJobLock.markOnceOrSkip com "scheduler:once:".
    assert key == "scheduler:once:job-closing-warning:6f1c2b9a-0000-4000-8000-0000000000ab:2026-12-14"
    assert RedisJobClosingWarningMarker.TTL.days == 8
