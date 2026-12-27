import pytest

from t2sql.safety import UnsafeSQLError, validate_sql


@pytest.mark.parametrize("sql", [
    "SELECT * FROM matches",
    "select count(*) from goals;",
    "WITH t AS (SELECT 1 AS x) SELECT x FROM t",
    "SELECT * FROM teams WHERE team_name = 'update'",   # palavra proibida dentro de string
    "SELECT 1 -- DROP TABLE matches",                   # dentro de comentário
])
def test_allows_safe_queries(sql):
    assert validate_sql(sql)


@pytest.mark.parametrize("sql", [
    "",
    "DROP TABLE matches",
    "DELETE FROM matches",
    "SELECT 1; DROP TABLE matches",
    "UPDATE teams SET team_name = 'x'",
    "PRAGMA table_info(matches)",
    "ATTACH DATABASE 'x.db' AS x",
    "SELECT * FROM matches; SELECT * FROM goals",
    "INSERT INTO teams VALUES (1)",
])
def test_blocks_unsafe_queries(sql):
    with pytest.raises(UnsafeSQLError):
        validate_sql(sql)
