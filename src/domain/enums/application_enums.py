from enum import Enum

from src.domain.legacy_parsing import normalize_legacy_code


class ApplicationStatus(str, Enum):
    APPLIED = "APPLIED"
    IN_REVIEW = "IN_REVIEW"
    INTERVIEW = "INTERVIEW"
    HIRED = "HIRED"
    REJECTED = "REJECTED"
    ON_HOLD = "ON_HOLD"
    # Desistente: ainda não existe no backend (enum EnumStatus e CHECK de applications.status).
    WITHDRAWN = "WITHDRAWN"

    @classmethod
    def from_legacy(cls, status: any) -> "ApplicationStatus":
        """
        Legado (Inscricao.Status):
          inscrito -> APPLIED | aprovado_para_entrevista -> INTERVIEW | contratado -> HIRED
          reprovado -> REJECTED | desistente -> WITHDRAWN
        IN_REVIEW e ON_HOLD não têm equivalente no legado (decisão de 2026-12-07).
        """
        cleaned = normalize_legacy_code(status)
        if not cleaned:
            return cls.APPLIED
        exact = _APPLICATION_STATUS_LEGACY_MAP.get(cleaned)
        if exact:
            return exact
        # Variações não vistas no legado: a ordem importa ("aprovado_para_entrevista" é entrevista).
        if "ENTREVISTA" in cleaned or "INTERVIEW" in cleaned:
            return cls.INTERVIEW
        if "DESIST" in cleaned:
            return cls.WITHDRAWN
        if "CONTRATAD" in cleaned:
            return cls.HIRED
        if "REPROVAD" in cleaned or "REJEIT" in cleaned or "RECUSAD" in cleaned:
            return cls.REJECTED
        if "APROVAD" in cleaned:
            return cls.HIRED
        return cls.APPLIED


_APPLICATION_STATUS_LEGACY_MAP = {
    **dict.fromkeys(("INSCRITO", "INSCRITA", "APPLIED"), ApplicationStatus.APPLIED),
    **dict.fromkeys(("APROVADO_PARA_ENTREVISTA", "ENTREVISTA", "INTERVIEW"), ApplicationStatus.INTERVIEW),
    **dict.fromkeys(("CONTRATADO", "CONTRATADA", "APROVADO", "APROVADA", "HIRED"), ApplicationStatus.HIRED),
    **dict.fromkeys(("REPROVADO", "REPROVADA", "NAO_SELECIONADO", "REJECTED"), ApplicationStatus.REJECTED),
    **dict.fromkeys(("DESISTENTE", "DESISTIU", "DESISTENCIA", "WITHDRAWN"), ApplicationStatus.WITHDRAWN),
}
