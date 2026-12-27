"""Acesso ao banco SQLite em modo somente leitura, com limite de linhas e de tempo."""
import sqlite3
import time
from pathlib import Path

from t2sql.safety import validate_sql


def connect_readonly(db_path: str) -> sqlite3.Connection:
    path = Path(db_path).resolve()
    if not path.exists():
        raise FileNotFoundError(
            f"Banco não encontrado: {path}. Rode `python scripts/build_worldcup_db.py` primeiro."
        )
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.execute("PRAGMA query_only = ON")
    return conn


def list_tables(conn: sqlite3.Connection) -> list[dict]:
    names = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )]
    return [
        {"table": n, "rows": conn.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0]}
        for n in names
    ]


def describe_table(conn: sqlite3.Connection, table: str, sample_rows: int = 3) -> dict:
    known = {t["table"] for t in list_tables(conn)}
    if table not in known:  # validar contra a lista evita injeção pelo nome da tabela
        raise ValueError(f"Tabela desconhecida: {table!r}. Tabelas: {sorted(known)}")
    cols = [{"name": r[1], "type": r[2]} for r in conn.execute(f'PRAGMA table_info("{table}")')]
    cur = conn.execute(f'SELECT * FROM "{table}" LIMIT {int(sample_rows)}')
    return {
        "table": table,
        "columns": cols,
        "sample_rows": [dict(zip([c[0] for c in cur.description], row)) for row in cur.fetchall()],
    }


def run_query(conn: sqlite3.Connection, sql: str, max_rows: int = 50, timeout_s: float = 5.0) -> dict:
    clean = validate_sql(sql)
    deadline = time.monotonic() + timeout_s
    # Se retornar um valor diferente de zero, o SQLite interrompe a consulta.
    conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
    try:
        cur = conn.execute(clean)
        columns = [c[0] for c in cur.description] if cur.description else []
        rows = cur.fetchmany(max_rows + 1)
    except sqlite3.OperationalError as exc:
        if "interrupted" in str(exc).lower():
            raise TimeoutError(f"Consulta excedeu {timeout_s}s e foi interrompida.") from exc
        raise
    finally:
        conn.set_progress_handler(None, 0)
    truncated = len(rows) > max_rows
    return {
        "sql": clean,
        "columns": columns,
        "rows": [list(r) for r in rows[:max_rows]],
        "truncated": truncated,
    }
