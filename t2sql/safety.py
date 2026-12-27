"""Validação de SQL gerado pelo modelo.

Primeira camada de defesa (a segunda é abrir o banco em modo somente leitura).
Regras: um único comando, começando com SELECT ou WITH, sem palavras-chave de escrita.
"""
import re

FORBIDDEN_KEYWORDS = {
    "insert", "update", "delete", "drop", "alter", "create", "replace",
    "attach", "detach", "pragma", "vacuum", "reindex", "truncate",
    "grant", "revoke", "load_extension",
}

# Um único regex com alternância: o que aparecer primeiro vence, então um "--"
# dentro de uma string não é confundido com comentário (e vice-versa).
_MASK = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|--[^\n]*|/\*.*?\*/", re.S)


class UnsafeSQLError(ValueError):
    """O SQL foi recusado pela validação."""


def mask_literals_and_comments(sql: str) -> str:
    """Troca strings e comentários por espaços, para inspecionar só a estrutura do SQL."""
    return _MASK.sub(" ", sql)


def validate_sql(sql: str) -> str:
    """Retorna o SQL limpo (sem ';' final) ou levanta UnsafeSQLError."""
    if not sql or not sql.strip():
        raise UnsafeSQLError("SQL vazio.")

    masked = mask_literals_and_comments(sql).strip().rstrip(";").strip()

    if ";" in masked:
        raise UnsafeSQLError("Apenas um comando SQL por vez é permitido.")

    first_word = re.match(r"[a-zA-Z_]+", masked)
    if not first_word or first_word.group(0).lower() not in {"select", "with"}:
        raise UnsafeSQLError("Apenas consultas SELECT (ou WITH ... SELECT) são permitidas.")

    found = set(re.findall(r"[a-zA-Z_]+", masked.lower())) & FORBIDDEN_KEYWORDS
    if found:
        raise UnsafeSQLError(f"Palavras-chave não permitidas: {', '.join(sorted(found))}.")

    return sql.strip().rstrip(";").strip()
