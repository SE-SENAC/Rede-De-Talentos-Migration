"""
Mapeamento da escolaridade do legado (texto livre) para os valores do enum de escolaridade
do backend, compartilhado por aluno (Students.Escolaridade) e vaga (Vaga.EscolaridadeMinima).

Valores encontrados no legado: "Ensino Fundamental|Médio Completo/Cursando/Incompleto",
"Técnico de Nível Médio Completo/Incompleto", "Graduação Completo/Cursando/Incompleto",
"Especialização Completo/Cursando", "Especialização Técnica Cursando",
"Mestrado Cursando", "Doutorado Completo/Cursando".

Regras:
- "Cursando" equivale a "Incompleto" nos níveis que têm variante incompleta
  (fundamental, médio, técnico e superior).
- Nos níveis sem variante incompleta (especialização/pós, mestrado e doutorado), quem está
  cursando fica com o nível anterior já concluído.
- "Especialização Técnica" é pós-técnico, então conta como técnico completo.
"""
from typing import Any

from src.domain.legacy_parsing import normalize_legacy_text

CANONICAL_VALUES = {
    "FUNDAMENTAL_INCOMPLETO",
    "FUNDAMENTAL_COMPLETO",
    "MEDIO_INCOMPLETO",
    "MEDIO_COMPLETO",
    "TECNICO_INCOMPLETO",
    "TECNICO_COMPLETO",
    "SUPERIOR_INCOMPLETO",
    "SUPERIOR_COMPLETO",
    "POS_GRADUACAO",
    "MESTRADO",
    "DOUTORADO",
    "NAO_INFORMADO",
}

_ENGLISH_ALIASES = {
    "INCOMPLETE_BASIC_EDUCATION": "FUNDAMENTAL_INCOMPLETO",
    "COMPLETE_BASIC_EDUCATION": "FUNDAMENTAL_COMPLETO",
    "INCOMPLETE_HIGH_SCHOOL": "MEDIO_INCOMPLETO",
    "COMPLETE_HIGH_SCHOOL": "MEDIO_COMPLETO",
    "INCOMPLETE_TECHNICAL_EDUCATION": "TECNICO_INCOMPLETO",
    "COMPLETE_TECHNICAL_EDUCATION": "TECNICO_COMPLETO",
    "INCOMPLETE_HIGHER_EDUCATION": "SUPERIOR_INCOMPLETO",
    "COMPLETE_HIGHER_EDUCATION": "SUPERIOR_COMPLETO",
    "POSTGRADUATE_DEGREE": "POS_GRADUACAO",
    "MASTER_DEGREE": "MESTRADO",
    "DOCTORATE_DEGREE": "DOUTORADO",
    "UNKNOWN": "NAO_INFORMADO",
}

_IN_PROGRESS_WORDS = {"CURSANDO", "INCOMPLETO", "INCOMPLETA", "ANDAMENTO", "TRANCADO", "TRANCADA"}


def parse_legacy_education(value: Any) -> str:
    text = normalize_legacy_text(value)
    if not text:
        return "NAO_INFORMADO"

    code = text.replace(" ", "_")
    if code in CANONICAL_VALUES:
        return code
    if code in _ENGLISH_ALIASES:
        return _ENGLISH_ALIASES[code]

    words = set(text.split())
    in_progress = bool(words & _IN_PROGRESS_WORDS)

    def has(*terms: str) -> bool:
        return any((term in words) if " " not in term else (term in text) for term in terms)

    if has("DOUTORADO"):
        return "MESTRADO" if in_progress else "DOUTORADO"
    if has("MESTRADO"):
        return "SUPERIOR_COMPLETO" if in_progress else "MESTRADO"
    if has("ESPECIALIZACAO") and has("TECNICA", "TECNICO"):
        return "TECNICO_COMPLETO"
    if has("ESPECIALIZACAO", "POS GRADUACAO", "POS", "MBA"):
        return "SUPERIOR_COMPLETO" if in_progress else "POS_GRADUACAO"
    if has("TECNICO", "TECNICA"):
        return "TECNICO_INCOMPLETO" if in_progress else "TECNICO_COMPLETO"
    if has("GRADUACAO", "SUPERIOR", "BACHARELADO", "LICENCIATURA", "TECNOLOGO"):
        return "SUPERIOR_INCOMPLETO" if in_progress else "SUPERIOR_COMPLETO"
    if has("MEDIO", "2 GRAU", "SEGUNDO GRAU"):
        return "MEDIO_INCOMPLETO" if in_progress else "MEDIO_COMPLETO"
    if has("FUNDAMENTAL", "1 GRAU", "PRIMEIRO GRAU"):
        return "FUNDAMENTAL_INCOMPLETO" if in_progress else "FUNDAMENTAL_COMPLETO"
    return "NAO_INFORMADO"
