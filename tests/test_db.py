import sqlite3

import pytest

from t2sql import db
from t2sql.safety import UnsafeSQLError


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "t.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE teams (id INTEGER, name TEXT)")
        conn.executemany("INSERT INTO teams VALUES (?, ?)", [(i, f"time{i}") for i in range(120)])
    return str(path)


def test_list_and_describe(db_path):
    conn = db.connect_readonly(db_path)
    assert db.list_tables(conn) == [{"table": "teams", "rows": 120}]
    info = db.describe_table(conn, "teams")
    assert [c["name"] for c in info["columns"]] == ["id", "name"]
    assert len(info["sample_rows"]) == 3


def test_describe_unknown_table_is_rejected(db_path):
    conn = db.connect_readonly(db_path)
    with pytest.raises(ValueError):
        db.describe_table(conn, 'teams"; DROP TABLE teams; --')


def test_run_query_truncates_rows(db_path):
    conn = db.connect_readonly(db_path)
    result = db.run_query(conn, "SELECT * FROM teams", max_rows=50)
    assert len(result["rows"]) == 50 and result["truncated"] is True


def test_run_query_rejects_writes(db_path):
    conn = db.connect_readonly(db_path)
    with pytest.raises(UnsafeSQLError):
        db.run_query(conn, "DELETE FROM teams")


def test_database_is_really_read_only(db_path):
    conn = db.connect_readonly(db_path)
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("INSERT INTO teams VALUES (999, 'x')")  # segunda camada, sem passar pelo validador


def test_timeout_interrupts_slow_query(db_path):
    conn = db.connect_readonly(db_path)
    slow = (
        "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c WHERE x < 500000000) "
        "SELECT COUNT(*) FROM c"
    )
    with pytest.raises(TimeoutError):
        db.run_query(conn, slow, timeout_s=0.3)
