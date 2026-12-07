import re
from enum import Enum

from src.domain.enums.education_parser import parse_legacy_education
from src.domain.legacy_parsing import normalize_legacy_text


class StudentTypePCD(str, Enum):
    VISUAL = "VISUAL"
    AUDITVE = "AUDITVE"
    PHYSICAL = "PHYSICAL"
    INTELLECTUAL = "INTELLECTUAL"
    MENTAL = "MENTAL"
    MULTIPLE = "MULTIPLE"
    DEAFNESS = "DEAFNESS"
    AUTISM_ESPECTRUM_DISORDER = "AUTISM_ESPECTRUM_DISORDER"
    NON = "NON"
    OTHER = "OTHER"

    @classmethod
    def _classify(cls, text: str) -> "StudentTypePCD":
        """Classifica um único tipo de deficiência já normalizado."""
        words = set(text.split())

        def has(*terms: str) -> bool:
            return any((term in words) if " " not in term else (term in text) for term in terms)

        if not text:
            return cls.NON
        if has("AUTISMO", "AUTISTA", "TEA", "ESPECTRO AUTISTA", "AUTISM", "AUTISM_ESPECTRUM_DISORDER"):
            return cls.AUTISM_ESPECTRUM_DISORDER
        if has("MULTIPLA", "MULTIPLAS", "MULTIPLE"):
            return cls.MULTIPLE
        if has("VISUAL", "VISAO", "CEGUEIRA", "CEGO", "CEGA", "MONOCULAR"):
            return cls.VISUAL
        if has("SURDEZ", "SURDO", "SURDA", "DEAFNESS", "DEAF"):
            return cls.DEAFNESS
        if has("AUDITIVA", "AUDITIVO", "AUDICAO", "AUDITVE"):
            return cls.AUDITVE
        if has("MOTORA", "MOTOR", "FISICA", "FISICO", "LOCOMOCAO", "CADEIRANTE", "PHYSICAL"):
            return cls.PHYSICAL
        if has("INTELECTUAL", "INTELLECTUAL", "COGNITIVA"):
            return cls.INTELLECTUAL
        if has("MENTAL", "PSICOSSOCIAL"):
            return cls.MENTAL
        if has("NAO", "NENHUMA", "NENHUM", "NON"):
            return cls.NON
        return cls.OTHER

    @classmethod
    def from_legacy(cls, val: any) -> "StudentTypePCD":
        """
        Legado guarda texto livre e às vezes mais de um tipo separado por vírgula
        (ex.: "Motora, Intelectual" -> MULTIPLE; "Visão monocular, Visual" -> VISUAL).
        """
        if val is None or not str(val).strip():
            return cls.NON
        parts = [normalize_legacy_text(part) for part in re.split(r"[,;/]", str(val))]
        types = {cls._classify(part) for part in parts if part}
        specific = types - {cls.NON, cls.OTHER}
        if len(specific) > 1:
            return cls.MULTIPLE
        if specific:
            return specific.pop()
        if cls.OTHER in types:
            return cls.OTHER
        return cls.NON


class StudentEducation(str, Enum):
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
    DOCTORATE_DEGREE = "DOUTORADO"
    UNKNOWN = "NAO_INFORMADO"

    @classmethod
    def from_legacy(cls, education: any) -> "StudentEducation":
        return cls(parse_legacy_education(education))
