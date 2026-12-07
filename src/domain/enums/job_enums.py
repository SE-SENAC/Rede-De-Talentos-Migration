from enum import Enum

from src.domain.enums.education_parser import parse_legacy_education
from src.domain.legacy_parsing import normalize_legacy_code


class JobWorkMode(str, Enum):
    PRESENTIAL = "PRESENTIAL"
    REMOTE = "REMOTE"
    HYBRID = "HYBRID"

    @classmethod
    def from_legacy(cls, mode: any) -> "JobWorkMode":
        if not mode:
            return cls.PRESENTIAL
        cleaned = str(mode).strip().upper()
        if "REMOTO" in cleaned or "REMOTE" in cleaned or "HOME" in cleaned:
            return cls.REMOTE
        if "HIBRIDO" in cleaned or "HÍBRIDO" in cleaned or "HYBRID" in cleaned:
            return cls.HYBRID
        return cls.PRESENTIAL


class JobType(str, Enum):
    CLT = "CLT"
    APPRENTICE = "APPRENTICE"
    INTERNSHIP = "INTERNSHIP"
    PJ = "PJ"
    TEMPORARY = "TEMPORARY"
    VOLUNTEER = "VOLUNTEER"

    @classmethod
    def from_legacy(cls, job_type: any) -> "JobType":
        if not job_type:
            return cls.CLT
        cleaned = str(job_type).strip().upper()
        if "ESTAGIO" in cleaned or "ESTÁGIO" in cleaned or "INTERN" in cleaned:
            return cls.INTERNSHIP
        if "APRENDIZ" in cleaned or "APPRENTICE" in cleaned:
            return cls.APPRENTICE
        if "PJ" in cleaned or "PESSOA JURIDICA" in cleaned:
            return cls.PJ
        if "TEMPORARIO" in cleaned or "TEMPORÁRIO" in cleaned or "TEMPORARY" in cleaned:
            return cls.TEMPORARY
        if "VOLUNT" in cleaned:
            return cls.VOLUNTEER
        return cls.CLT


class JobStatus(str, Enum):
    UNDER_REVIEW = "UNDER_REVIEW"
    OPEN = "OPEN"
    FILLED = "FILLED"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"
    REPROVED = "REPROVED"

    @classmethod
    def from_legacy(cls, status: any) -> "JobStatus":
        """
        Legado: aprovada | finalizada | reprovada. Status vazio é tratado como aberto
        (comportamento histórico); status desconhecido vai para análise, para nunca
        publicar por engano uma vaga cujo status não foi reconhecido.
        """
        if status is None or not str(status).strip():
            return cls.OPEN
        return _JOB_STATUS_LEGACY_MAP.get(normalize_legacy_code(status), cls.UNDER_REVIEW)


_JOB_STATUS_LEGACY_MAP = {
    **dict.fromkeys(
        ("ABERTA", "ABERTO", "OPEN", "ATIVA", "ATIVO", "APROVADA", "APROVADO", "APPROVED", "PUBLICADA", "1"),
        JobStatus.OPEN,
    ),
    **dict.fromkeys(
        ("ENCERRADA", "ENCERRADO", "FECHADA", "FECHADO", "FINALIZADA", "FINALIZADO", "EXPIRADA", "EXPIRADO",
         "VENCIDA", "VENCIDO", "CLOSED", "0"),
        JobStatus.CLOSED,
    ),
    **dict.fromkeys(("PREENCHIDA", "PREENCHIDO", "FILLED"), JobStatus.FILLED),
    **dict.fromkeys(("CANCELADA", "CANCELADO", "CANCELLED"), JobStatus.CANCELLED),
    **dict.fromkeys(
        ("REPROVADA", "REPROVADO", "REJEITADA", "REJEITADO", "RECUSADA", "RECUSADO", "REPROVED", "REJECTED"),
        JobStatus.REPROVED,
    ),
    **dict.fromkeys(
        ("ANALISE", "EM_ANALISE", "UNDER_REVIEW", "IN_REVIEW", "PENDING", "PENDENTE", "PENDING_APPROVAL",
         "PENDING_REVIEW", "PENDENTE_APROVACAO", "AGUARDANDO_APROVACAO", "EM_ANALISE_APROVACAO"),
        JobStatus.UNDER_REVIEW,
    ),
}


class JobEducation(str, Enum):
    FUNDAMENTAL_INCOMPLETO = "FUNDAMENTAL_INCOMPLETO"
    FUNDAMENTAL_COMPLETO = "FUNDAMENTAL_COMPLETO"
    MEDIO_INCOMPLETO = "MEDIO_INCOMPLETO"
    MEDIO_COMPLETO = "MEDIO_COMPLETO"
    TECNICO_INCOMPLETO = "TECNICO_INCOMPLETO"
    TECNICO_COMPLETO = "TECNICO_COMPLETO"
    SUPERIOR_INCOMPLETO = "SUPERIOR_INCOMPLETO"
    SUPERIOR_COMPLETO = "SUPERIOR_COMPLETO"
    POS_GRADUACAO = "POS_GRADUACAO"
    MESTRADO = "MESTRADO"
    DOUTORADO = "DOUTORADO"
    NAO_INFORMADO = "NAO_INFORMADO"

    # Aliases em inglês para retrocompatibilidade
    INCOMPLETE_BASIC_EDUCATION = "FUNDAMENTAL_INCOMPLETO"
    COMPLETE_BASIC_EDUCATION = "FUNDAMENTAL_COMPLETO"
    INCOMPLETE_HIGH_SCHOOL = "MEDIO_INCOMPLETO"
    COMPLETE_HIGH_SCHOOL = "MEDIO_COMPLETO"
    INCOMPLETE_TECHNICAL_EDUCATION = "TECNICO_INCOMPLETO"
    COMPLETE_TECHNICAL_EDUCATION = "TECNICO_COMPLETO"
    INCOMPLETE_HIGHER_EDUCATION = "SUPERIOR_INCOMPLETO"
    COMPLETE_HIGHER_EDUCATION = "SUPERIOR_COMPLETO"
    POSTGRADUATE_DEGREE = "POS_GRADUACAO"
    MASTER_DEGREE = "MESTRADO"
    DOUTORADO_DEGREE = "DOUTORADO"
    DOCTORATE_DEGREE = "DOUTORADO"
    UNKNOWN = "NAO_INFORMADO"

    @classmethod
    def from_legacy(cls, education: any) -> "JobEducation":
        return cls(parse_legacy_education(education))
