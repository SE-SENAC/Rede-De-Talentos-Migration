from datetime import datetime
import re
from typing import Tuple, Dict, Any
from uuid import UUID

from src.application.dtos.legacy_dtos import (
    LegacyUserDTO,
    LegacyAdminDTO,
    LegacyCompanyDTO,
    LegacyStudentDTO,
    LegacyVagaDTO,
    LegacyExperienceDTO,
    LegacyLanguageDTO,
    LegacyQualificationDTO,
    LegacyInscricaoDTO,
    LegacyNotificationDTO,
    LegacyLogAdminDTO,
    LegacyLogJobDTO,
    LegacyLogUserDTO,
)
from src.application.factories.uuid_factory import UUIDFactory
from src.domain.entities.user import UserEntity
from src.domain.entities.address import AddressEntity
from src.domain.entities.contact import ContactEntity
from src.domain.entities.phone import PhoneEntity
from src.domain.entities.company import CompanyEntity
from src.domain.entities.student import StudentEntity
from src.domain.entities.job import JobEntity
from src.domain.entities.application import ApplicationEntity
from src.domain.entities.curriculum import ExperienceEntity, LanguageEntity, QualificationEntity
from src.domain.entities.notification import NotificationEntity
from src.domain.entities.log import LogEntity
from src.domain.enums.user_role import UserRole
from src.domain.enums.user_status import UserStatus
from src.domain.enums.approval_status import ApprovalStatus
from src.domain.enums.job_enums import JobWorkMode, JobType, JobStatus, JobEducation
from src.domain.enums.student_enums import StudentTypePCD, StudentEducation
from src.domain.enums.application_enums import ApplicationStatus
from src.domain.ports.outbound.id_mapping_port import IdMappingPort
from src.domain.value_objects.cpf import CPF
from src.domain.value_objects.cnpj import CNPJ
from src.domain.value_objects.email import Email
from src.domain.value_objects.phone_number import PhoneNumber
from src.domain.legacy_parsing import parse_legacy_bool

# Limite da descrição da vaga: o backend vai aumentar job.description para 1000
# (o legado limita Vaga.Descricao a 1000 caracteres). Corta por caracteres, não por bytes
# UTF-8: com a collation padrão (Latin1) o VARCHAR guarda 1 byte por caractere acentuado.
JOB_DESCRIPTION_MAX_CHARS = 1000


class EntityFactory:
    """
    Fábrica responsável por orquestrar a conversão entre DTOs legados
    e as Entidades puras do Domínio, aplicando higienização, defaults
    e regras de transição de schema (ex: eliminação de Recruiter).
    """

    @staticmethod
    def _to_pascal_case(value: str | None) -> str | None:
        """Standardize display names with an uppercase initial for each word."""
        normalized = " ".join(value.split()) if value else ""
        return normalized.title() if normalized else None

    @staticmethod
    def _name_from_login(login: str | None) -> str | None:
        """
        Admin.Login no legado é 'nome.sobrenome' (parte local do e-mail). Converte para
        'Nome Sobrenome'; aceita também o e-mail inteiro e separadores '_' e '-'.
        """
        if not login or not login.strip():
            return None
        local_part = login.strip().split("@", 1)[0]
        return EntityFactory._to_pascal_case(re.sub(r"[._\-]+", " ", local_part))

    @staticmethod
    def _qualification_category(institution: str | None) -> str:
        """
        O legado guarda formação e cursos na mesma tabela (Qualificacoes). No sistema novo a
        seção de qualificações é exclusiva de cursos Senac; o que o egresso cadastrou de outras
        instituições (Ensino Médio, graduação, cursos livres) vai para Formação acadêmica.
        """
        return "QUALIFICACAO" if institution and "senac" in institution.lower() else "FORMACAO"

    @staticmethod
    def _normalize_log_action(value: str | None) -> str:
        """Mapeia verbos e descrições legadas para o enum TypeAction do backend."""
        text = (value or "").strip().upper()
        if text in {"POST"}:
            return "CRIAR"
        if text in {"PUT", "PATCH"}:
            return "ATUALIZAR"
        if text in {"DELETE"}:
            return "DELETAR"
        if any(token in text for token in ("DELETE", "DELET", "EXCLU", "REMOV", "CANCEL")):
            return "DELETAR"
        if any(token in text for token in ("UPDATE", "ATUALIZ", "EDIT", "ALTER", "STATUS", "APROV", "REPROV")):
            return "ATUALIZAR"
        if any(token in text for token in ("CREATE", "CRIAR", "CADASTR", "INSERT", "NOV", "PUBLIC")):
            return "CRIAR"
        return "ATUALIZAR" if text else "CRIAR"

    @staticmethod
    def _log_is_error(*values: str | None) -> bool:
        text = " ".join(value or "" for value in values).upper()
        return bool(re.search(r"(?:HTTP\s*)?[45]\d\d|\b(?:ERRO|ERROR|FALHA|FAIL|EXCECAO|EXCEÇÃO|EXCEPTION|REJEIT|NEGAD|INVALID)", text))

    @staticmethod
    def _log_text(value: str | None, fallback: str, max_length: int = 1000) -> str:
        text = (value or "").strip() or fallback
        return text[:max_length]

    @staticmethod
    def _parse_bool(value: Any, default: bool = False) -> bool:
        """
        Converte com seguranca valores legados (bool, int, str como 'SIM'/'NAO', '1'/'0', 'true'/'false') para booleano puro.
        Delega a parse_legacy_bool para haver uma única regra de leitura de flags do legado.
        """
        return bool(parse_legacy_bool(value, default=default))

    @staticmethod
    def _truncate_to_bytes(text: str | None, max_bytes: int) -> str | None:
        if not text:
            return text
        encoded = text.encode("utf-8")
        if len(encoded) <= max_bytes:
            return text
        return encoded[:max_bytes].decode("utf-8", errors="ignore")

    @staticmethod
    def _parse_int_safe(val: Any, default: int = 0) -> int:
        if val is None:
            return default
        digits = re.sub(r"\D", "", str(val))
        return int(digits) if digits else default

    @staticmethod
    def _admin_actived_at(role: UserRole, now: datetime) -> datetime | None:
        # O legado não guarda data de ativação: para ADMIN/SUPER_ADMIN usamos o momento
        # da migração, para que actived_at não fique nulo. Demais papéis seguem nulos.
        return now if role in (UserRole.ADMIN, UserRole.SUPER_ADMIN) else None

    @staticmethod
    def create_user_from_legacy(
        dto: LegacyUserDTO,
        id_mapper: IdMappingPort,
        omit_recruiters: bool = True
    ) -> UserEntity | None:
        raw_role = str(dto.tipo_usuario or "").strip().upper()
        if raw_role in ("RECRUITER", "RECRUTADOR") and omit_recruiters:
            # Recrutadores não existem no novo schema e são descartados ou inativados
            return None

        user_id = id_mapper.get_or_create(
            "user", dto.id, lambda: UUIDFactory.create_deterministic("user", dto.id)
        )
        now = datetime.now()
        created_at = dto.data_criacao or now
        updated_at = dto.data_atualizacao or created_at

        role = UserRole.from_legacy(dto.tipo_usuario)

        return UserEntity(
            id=user_id,
            name=EntityFactory._to_pascal_case(dto.nome) or "Usuário Sem Nome",
            email=Email.create(dto.email),
            password=dto.senha or "SENHA_NAO_DEFINIDA",
            role=role,
            status=UserStatus.from_legacy(dto.status),
            created_at=created_at,
            updated_at=updated_at,
            actived_at=EntityFactory._admin_actived_at(role, now),
        )

    @staticmethod
    def create_user_from_admin(
        dto: LegacyAdminDTO,
        id_mapper: IdMappingPort
    ) -> UserEntity:
        user_id = id_mapper.get_or_create(
            "user", f"admin_{dto.id}", lambda: UUIDFactory.create_deterministic("user", f"admin_{dto.id}")
        )
        raw_type = str(dto.tipo_admin or "").upper()
        role = UserRole.SUPER_ADMIN if "SUPER" in raw_type else UserRole.ADMIN

        now = datetime.now()
        created_at = dto.data_criacao or now
        updated_at = dto.data_atualizacao or created_at

        name = EntityFactory._name_from_login(dto.login) or "Administrador"

        return UserEntity(
            id=user_id,
            name=name,
            email=Email.create(dto.email),
            password=dto.senha or "SENHA_NAO_DEFINIDA",
            role=role,
            status=UserStatus.from_legacy(dto.status),
            created_at=created_at,
            updated_at=updated_at,
            actived_at=EntityFactory._admin_actived_at(role, now),
        )

    @classmethod
    def create_company_bundle(
        cls,
        dto: LegacyCompanyDTO,
        id_mapper: IdMappingPort
    ) -> Tuple[AddressEntity, ContactEntity, PhoneEntity, CompanyEntity]:
        company_id = id_mapper.get_or_create(
            "company", dto.id, lambda: UUIDFactory.create_deterministic("company", dto.id)
        )

        # Resolução do Usuário gestor da empresa
        user_id = id_mapper.get_mapping("user", dto.usuario_id)
        if not user_id:
            user_id = UUIDFactory.create_deterministic("user", dto.usuario_id)
            id_mapper.set_mapping("user", dto.usuario_id, user_id)

        # 1. Address
        address_id = UUIDFactory.create_deterministic("address", dto.id)
        raw_street = dto.logradouro.strip() if dto.logradouro else "Não informado"
        raw_bairro = dto.bairro.strip() if dto.bairro else "Centro"
        raw_cidade = dto.cidade.strip() if dto.cidade else "Aracaju"
        raw_comp = dto.complemento.strip() if dto.complemento else None

        address = AddressEntity(
            id=address_id,
            street=cls._truncate_to_bytes(raw_street, 50) or "Não informado",
            number=cls._parse_int_safe(dto.numero, default=0),
            neighborhood=cls._truncate_to_bytes(raw_bairro, 50) or "Centro",
            city=cls._truncate_to_bytes(raw_cidade, 50) or "Aracaju",
            state=(dto.estado.strip()[:2].upper() if dto.estado else "SE"),
            zipcode=re.sub(r"\D", "", str(dto.cep or "49000000"))[:10],
            complement=cls._truncate_to_bytes(raw_comp, 50) if raw_comp else None,
        )

        # 2. Contact
        contact_id = UUIDFactory.create_deterministic("contact", dto.id)
        # Sem e-mail de contato no legado: usa o e-mail de login da empresa (registrado na etapa
        # de usuários) em vez de um endereço fictício que apareceria publicamente.
        owner_email = id_mapper.get_mapping("user_email", dto.usuario_id)
        contact_email = (
            (dto.email_contato.strip() if dto.email_contato and dto.email_contato.strip() else None)
            or owner_email
            or f"contato_{company_id}@empresa.local"
        )
        contact = ContactEntity(
            id=contact_id,
            email=Email.create(contact_email),
            show_email=cls._parse_bool(dto.mostrar_email_contato, default=True),
            show_phone=cls._parse_bool(dto.mostrar_telefone_contato, default=True),
        )

        # 3. Phone
        phone_id = UUIDFactory.create_deterministic("phone", dto.id)
        phone_vo = PhoneNumber.create(dto.telefone)
        phone = PhoneEntity(
            id=phone_id,
            contact_id=contact_id,
            phone=phone_vo,
        )

        # 4. Company
        now = datetime.now()
        legal_name = (dto.razao_social or dto.nome_fantasia or "Empresa Sem Razão Social").strip()
        trade_name_source = dto.nome_fantasia if dto.nome_fantasia and dto.nome_fantasia.strip() else legal_name
        trade_name = cls._to_pascal_case(trade_name_source) or legal_name
        description = dto.descricao or f"Perfil institucional da empresa {legal_name}"

        company = CompanyEntity(
            id=company_id,
            user_id=user_id,
            cnpj=CNPJ.create(dto.cnpj),
            legal_name=legal_name[:150],
            description=description[:500],
            is_senac_partner=cls._parse_bool(dto.parceira_senac, default=False),
            approval_status=ApprovalStatus.from_legacy(dto.status_aprovacao),
            address_id=address_id,
            contact_id=contact_id,
            websiteurl=dto.website_url[:255] if dto.website_url else None,
            logourl=dto.logo_url[:255] if dto.logo_url else None,
            created_at=dto.data_criacao or now,
            updated_at=dto.data_atualizacao or now,
            trade_name=trade_name[:150],
        )

        return address, contact, phone, company

    @classmethod
    def create_student_bundle(
        cls,
        dto: LegacyStudentDTO,
        id_mapper: IdMappingPort,
        avatar_url: str | None = None
    ) -> Tuple[ContactEntity | None, StudentEntity]:
        student_id = id_mapper.get_or_create(
            "student", dto.id, lambda: UUIDFactory.create_deterministic("student", dto.id)
        )

        user_id = id_mapper.get_mapping("user", dto.usuario_id)
        if not user_id:
            user_id = UUIDFactory.create_deterministic("user", dto.usuario_id)
            id_mapper.set_mapping("user", dto.usuario_id, user_id)

        # Registra também o mapeamento do aluno para seu user_id (usado no currículo)
        id_mapper.set_mapping("student_to_user", dto.id, user_id)

        now = datetime.now()
        siga_id = dto.aluno_id_sig or f"SIG-{student_id.hex[:8].upper()}"

        # Students.PCD é texto ("SIM"/"NÃO"); PCD sem tipo informado vira OTHER, para não
        # gravar a combinação incoerente pcd=1 com type_pcd=NON.
        is_pcd = cls._parse_bool(dto.pcd, default=False)
        type_pcd = StudentTypePCD.from_legacy(dto.tipo_pcd) if is_pcd else StudentTypePCD.NON
        if is_pcd and type_pcd == StudentTypePCD.NON:
            type_pcd = StudentTypePCD.OTHER

        student = StudentEntity(
            id=student_id,
            user_id=user_id,
            cpf=CPF.create(dto.cpf),
            pcd=is_pcd,
            student_id_siga=str(siga_id)[:50],
            created_at=dto.data_criacao or now,
            updated_at=dto.data_atualizacao or now,
            contact_id=None,
            avatar_url=avatar_url or None,
            type_pcd=type_pcd,
            education=StudentEducation.from_legacy(dto.escolaridade),
            linkedin_url=dto.linkedin_url[:255] if dto.linkedin_url else None,
            portfolio=dto.portfolio[:255] if dto.portfolio else None,
        )

        return None, student

    @classmethod
    def create_job_from_legacy(
        cls,
        dto: LegacyVagaDTO,
        id_mapper: IdMappingPort,
        recruiter_empresa_map: Dict[Any, Any] | None = None
    ) -> JobEntity | None:
        """
        Mapeia Vaga para job no novo schema.
        REGRA PRINCIPAL: A tabela Recruiter foi descontinuada.
        O campo RecrutadorId da vaga antiga é eliminado e a vaga é associada
        diretamente a company_id.
        """
        job_id = id_mapper.get_or_create(
            "job", dto.id, lambda: UUIDFactory.create_deterministic("job", dto.id)
        )

        company_id = None
        # 1. Tenta obter company_id diretamente de empresa_id
        if dto.empresa_id is not None:
            company_id = id_mapper.get_mapping("company", dto.empresa_id)

        # 2. Se não encontrou, tenta fallback via recrutador_id usando o mapa legado de recrutadores
        if not company_id and dto.recrutador_id is not None and recruiter_empresa_map:
            empresa_legada = recruiter_empresa_map.get(dto.recrutador_id)
            if empresa_legada:
                company_id = id_mapper.get_mapping("company", empresa_legada)

        if not company_id:
            # Não é possível vincular uma vaga sem uma empresa válida no novo schema
            return None

        now = datetime.now()
        published_at = dto.data_publicacao or now
        updated_at = dto.data_atualizacao or published_at

        # Regra de negócio de cálculo de status por data:
        # Somente vagas abertas expiram; vagas em análise preservam a aprovação pendente.
        job_status = JobStatus.from_legacy(dto.status)
        if job_status == JobStatus.OPEN and dto.data_encerramento:
            try:
                closing_dt = dto.data_encerramento
                if hasattr(closing_dt, "date"):
                    if closing_dt.date() < now.date() or (
                        closing_dt.date() == now.date()
                        and (closing_dt.hour != 0 or closing_dt.minute != 0)
                        and closing_dt < now
                    ):
                        job_status = JobStatus.CLOSED
                elif isinstance(closing_dt, str):
                    from datetime import datetime as dt
                    parsed_dt = dt.fromisoformat(closing_dt.replace("Z", "+00:00"))
                    if parsed_dt.date() < now.date():
                        job_status = JobStatus.CLOSED
            except Exception:
                pass

        # Title normalization: >= 4 chars, <= 255 bytes
        raw_title = cls._to_pascal_case(dto.titulo) or ""
        if len(raw_title) < 4:
            raw_title = f"Vaga {raw_title}".strip() if raw_title else "Oportunidade de Trabalho"
            if len(raw_title) < 4:
                raw_title = raw_title.ljust(4, ".")
        title = cls._truncate_to_bytes(raw_title, 255)

        # Description normalization: >= 10 chars, <= JOB_DESCRIPTION_MAX_CHARS
        raw_desc = (dto.descricao or "").strip()
        if len(raw_desc) < 10:
            if raw_desc:
                raw_desc = f"Nesta vaga vai ser realizado atividades de: {raw_desc}".strip()
            else:
                raw_desc = f"Nesta vaga vai ser realizado atividades de: {raw_title}".strip()
        description = raw_desc[:JOB_DESCRIPTION_MAX_CHARS]

        return JobEntity(
            id=job_id,
            company_id=company_id,
            title=title,
            description=description,
            segment=cls._truncate_to_bytes(dto.segmento, 255) if dto.segmento else None,
            work_mode=JobWorkMode.from_legacy(dto.modalidade),
            type=JobType.from_legacy(dto.tipo),
            pcd=cls._parse_bool(dto.pcd, default=False),
            minimum_education=JobEducation.from_legacy(dto.escolaridade_minima),
            minimum_age=dto.idade_minima,
            status=job_status,
            salary=float(dto.salario) if dto.salario is not None else None,
            maximum_salary=float(dto.salario_maximo) if dto.salario_maximo is not None else None,
            number_of_openings=dto.quantidade_vagas or 1,
            show_contact_email=cls._parse_bool(dto.mostrar_email_contato, default=True),
            show_contact_phone=cls._parse_bool(dto.mostrar_telefone_contato, default=True),
            show_salary=cls._parse_bool(dto.mostrar_salario, default=True),
            benefits=cls._truncate_to_bytes(dto.beneficios, 1000) if dto.beneficios else None,
            closing_date=dto.data_encerramento,
            published_at=published_at,
            updated_at=updated_at,
        )

    @classmethod
    def create_experience_from_legacy(
        cls,
        dto: LegacyExperienceDTO,
        id_mapper: IdMappingPort
    ) -> ExperienceEntity | None:
        user_id = id_mapper.get_mapping("student_to_user", dto.aluno_id)
        if not user_id:
            user_id = id_mapper.get_mapping("user", dto.aluno_id)
        if not user_id:
            return None

        exp_id = UUIDFactory.create_deterministic("experience", dto.id)
        now = datetime.now()

        return ExperienceEntity(
            id=exp_id,
            user_id=user_id,
            empresa=cls._to_pascal_case(dto.empresa)[:100] if dto.empresa and dto.empresa.strip() else None,
            cargo=cls._to_pascal_case(dto.cargo)[:100] if dto.cargo and dto.cargo.strip() else None,
            descricao=dto.descricao,
            data_inicio=dto.data_inicio,
            data_fim=dto.data_fim,
            atual=cls._parse_bool(dto.atual, default=False),
            criado_em=dto.data_criacao or now,
            atualizado_em=dto.data_atualizacao or now,
        )

    @classmethod
    def create_language_from_legacy(
        cls,
        dto: LegacyLanguageDTO,
        id_mapper: IdMappingPort
    ) -> LanguageEntity | None:
        user_id = id_mapper.get_mapping("student_to_user", dto.aluno_id)
        if not user_id:
            user_id = id_mapper.get_mapping("user", dto.aluno_id)
        if not user_id:
            return None

        lang_id = UUIDFactory.create_deterministic("language", dto.id)
        now = datetime.now()

        return LanguageEntity(
            id=lang_id,
            user_id=user_id,
            idioma=cls._to_pascal_case(dto.idioma)[:100] if dto.idioma and dto.idioma.strip() else "Não informado",
            nivel=dto.fluencia[:50] if dto.fluencia else "Básico",
            criado_em=dto.data_criacao or now,
            atualizado_em=dto.data_atualizacao or now,
        )

    @classmethod
    def create_qualification_from_legacy(
        cls,
        dto: LegacyQualificationDTO,
        id_mapper: IdMappingPort
    ) -> QualificationEntity | None:
        user_id = id_mapper.get_mapping("student_to_user", dto.aluno_id)
        if not user_id:
            user_id = id_mapper.get_mapping("user", dto.aluno_id)
        if not user_id:
            return None

        qual_id = UUIDFactory.create_deterministic("qualification", dto.id)
        now = datetime.now()
        course = cls._to_pascal_case(dto.curso)[:100] if dto.curso and dto.curso.strip() else "Qualificação Profissional"

        return QualificationEntity(
            id=qual_id,
            user_id=user_id,
            titulo=course,
            curso=course,
            # Nunca inventar "Senac": o backend usa instituições com "senac" no prazo de acesso de
            # 2 anos e reserva esses cursos à sincronização com o SIG.
            instituicao=cls._to_pascal_case(dto.instituicao)[:100] if dto.instituicao and dto.instituicao.strip() else "Não Informada",
            descricao=dto.descricao,
            data_inicio=dto.data_inicio,
            data_fim=dto.data_fim,
            em_andamento=cls._parse_bool(dto.atual, default=False),
            criado_em=dto.data_criacao or now,
            atualizado_em=dto.data_atualizacao or now,
            categoria=cls._qualification_category(dto.instituicao),
        )

    @classmethod
    def create_application_from_legacy(
        cls,
        dto: LegacyInscricaoDTO,
        id_mapper: IdMappingPort
    ) -> ApplicationEntity | None:
        job_id = id_mapper.get_mapping("job", dto.vaga_id)
        student_id = id_mapper.get_mapping("student", dto.aluno_id)

        if not job_id or not student_id:
            return None

        app_id = UUIDFactory.create_deterministic("application", dto.id)
        now = datetime.now()

        return ApplicationEntity(
            id=app_id,
            job_id=job_id,
            student_id=student_id,
            applied_at=dto.data_inscricao or now,
            status=ApplicationStatus.from_legacy(dto.status),
            status_changed_at=dto.data_atualizacao or dto.data_inscricao or now,
        )

    @classmethod
    def create_notification_from_legacy(
        cls,
        dto: LegacyNotificationDTO,
        id_mapper: IdMappingPort
    ) -> NotificationEntity | None:
        user_id = id_mapper.get_mapping("user", dto.usuario_id)
        if not user_id:
            return None

        notif_id = UUIDFactory.create_deterministic("notification", dto.id)
        now = datetime.now()

        return NotificationEntity(
            id=notif_id,
            user_id=user_id,
            title=dto.titulo[:100] if dto.titulo else "Notificação do Sistema",
            content=dto.conteudo[:500] if dto.conteudo else "Sem conteúdo adicional",
            # O legado nunca marcava notificação como lida (100% isRead = false). Migradas como
            # lidas, igual ao "marcar todas como lidas" do backend (is_read = 1, status READ),
            # para não encher o sino de histórico antigo. FAILED mantém o status original.
            is_read=True,
            type=dto.tipo[:50] if dto.tipo else "GENERAL",
            status="FAILED" if (dto.status or "").strip().upper() == "FAILED" else "READ",
            created_at=dto.data_criacao or now,
            updated_at=dto.updated_at or now,
        )

    @classmethod
    def create_log_from_admin(
        cls,
        dto: LegacyLogAdminDTO,
        id_mapper: IdMappingPort
    ) -> LogEntity:
        log_id = UUIDFactory.create_deterministic("log_admin", dto.id)
        user_id = id_mapper.get_mapping("user", f"admin_{dto.admin_id}")
        user_id_str = str(user_id) if user_id else ""

        now = datetime.now()
        created_at = dto.data_criacao or now

        description = cls._log_text(dto.descricao, "Ação administrativa legada", 255)
        is_error = cls._log_is_error(dto.tipo_acao, description)
        return LogEntity(
            id=log_id,
            type_name="LOG_ERRO" if is_error else "LOG_ATIVIDATE",
            user_id=user_id_str[:255] or None,
            user_name=dto.nome_de_usuario[:150] if dto.nome_de_usuario else None,
            type_action=cls._normalize_log_action(dto.tipo_acao),
            description=description,
            reason=cls._log_text(dto.user_agent, "Falha registrada na trilha administrativa", 255) if is_error else None,
            message=cls._log_text(dto.user_agent, description, 500),
            ip_address=dto.ipv4[:45] if dto.ipv4 else None,
            created_at=created_at,
            updated_at=created_at,
        )

    @classmethod
    def create_log_from_job(
        cls,
        dto: LegacyLogJobDTO,
        id_mapper: IdMappingPort
    ) -> LogEntity:
        log_id = UUIDFactory.create_deterministic("log_job", dto.id)
        user_id = id_mapper.get_mapping("user", dto.usuario_id)
        user_id_str = str(user_id) if user_id else ""

        now = datetime.now()
        created_at = dto.data_criacao or now

        description = cls._log_text(dto.acao, f"Ação na vaga legada {dto.job_id}", 255)
        is_error = cls._log_is_error(dto.acao, dto.motivo)
        return LogEntity(
            id=log_id,
            type_name="LOG_ERRO" if is_error else "LOG_ATIVIDATE",
            user_id=user_id_str[:255] if user_id_str else None,
            user_name=dto.tipo_usuario[:150] if dto.tipo_usuario else None,
            type_action=cls._normalize_log_action(dto.acao),
            description=description,
            reason=cls._log_text(dto.motivo, "Falha registrada na operação da vaga", 255) if is_error else (dto.motivo[:255] if dto.motivo else None),
            message=cls._log_text(dto.motivo, description, 500),
            ip_address=None,
            created_at=created_at,
            updated_at=created_at,
        )

    @classmethod
    def create_log_from_user(
        cls,
        dto: LegacyLogUserDTO,
        id_mapper: IdMappingPort
    ) -> LogEntity:
        log_id = UUIDFactory.create_deterministic("log_user", dto.id)
        user_id = id_mapper.get_mapping("user", dto.usuario_id)
        user_id_str = str(user_id) if user_id else ""

        now = datetime.utcnow()
        created_at = dto.data_criacao or now

        description = cls._log_text(dto.descricao, "Ação de usuário legada", 255)
        is_error = cls._log_is_error(dto.tipo_acao, description)
        return LogEntity(
            id=log_id,
            type_name="LOG_ERRO" if is_error else "LOG_ATIVIDATE",
            user_id=user_id_str[:255] or None,
            user_name=dto.email[:150] if dto.email else None,
            type_action=cls._normalize_log_action(dto.tipo_acao),
            description=description,
            reason=cls._log_text(dto.user_agent, "Falha registrada na trilha do usuário", 255) if is_error else None,
            message=cls._log_text(dto.user_agent, description, 500),
            ip_address=dto.ipv4[:45] if dto.ipv4 else None,
            created_at=created_at,
            updated_at=created_at,
        )
