"""
Utilitários de leitura de valores do banco legado.

O legado grava enums e flags como texto livre (ex.: "NÃO", "Ensino Médio Cursando",
"aprovado_para_entrevista"). Estas funções normalizam esse texto antes de mapeá-lo.
"""
import re
import unicodedata
from typing import Any

_TRUE_VALUES = {"SIM", "S", "TRUE", "T", "1", "YES", "Y", "VERDADEIRO", "V"}
_FALSE_VALUES = {"NAO", "N", "FALSE", "F", "0", "NO", "FALSO", ""}


def normalize_legacy_text(value: Any) -> str:
    """Remove acentos, passa para maiúsculas e troca pontuação/underscore por um espaço."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", text.upper()).split())


def normalize_legacy_code(value: Any) -> str:
    """Como normalize_legacy_text, mas une as palavras com '_' (ex.: 'Em análise' -> 'EM_ANALISE')."""
    return normalize_legacy_text(value).replace(" ", "_")


def parse_legacy_bool(value: Any, default: bool | None = None) -> bool | None:
    """
    Converte flags do legado. Necessário porque colunas como Students.PCD e Vaga.PCD são
    texto ("SIM"/"NÃO"), e bool("NÃO") seria True.
    """
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = normalize_legacy_text(value)
    if text in _TRUE_VALUES:
        return True
    if text in _FALSE_VALUES:
        return False
    return default
