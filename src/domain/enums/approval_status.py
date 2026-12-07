from enum import Enum

from src.domain.legacy_parsing import normalize_legacy_code


class ApprovalStatus(str, Enum):
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED = "APPROVED"
    REPROVED = "REPROVED"

    @classmethod
    def from_legacy(cls, status: any) -> "ApprovalStatus":
        """Legado (Empresa.StatusAprovacao): aprovada | reprovada."""
        if status is None:
            return cls.UNDER_REVIEW
        cleaned = normalize_legacy_code(status)
        if cleaned in ("APPROVED", "APROVADO", "APROVADA", "ATIVA", "ATIVO", "1", "TRUE"):
            return cls.APPROVED
        if cleaned in ("REPROVED", "REPROVADO", "REPROVADA", "REJEITADO", "REJEITADA",
                       "RECUSADO", "RECUSADA", "REJECTED", "2"):
            return cls.REPROVED
        return cls.UNDER_REVIEW
