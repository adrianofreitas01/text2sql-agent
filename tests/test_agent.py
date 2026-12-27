"""Testa o laço do agente com um cliente falso (sem chamar a API nem gastar tokens)."""
import sqlite3
from types import SimpleNamespace as NS

import pytest

from t2sql import db
from t2sql.agent import Text2SQLAgent


def tool_use(id_, name, **inp):
    return NS(type="tool_use", id=id_, name=name, input=inp)


def text(t):
    return NS(type="text", text=t)


class FakeClient:
    def __init__(self, scripted):
        self.scripted = list(scripted)
        self.calls = []
        self.messages = self  # permite client.messages.create(...)

    def create(self, **kwargs):
        self.calls.append(kwargs)
        content, stop = self.scripted.pop(0)
        return NS(content=content, stop_reason=stop)


@pytest.fixture
def conn(tmp_path):
    path = tmp_path / "t.db"
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE teams (id INTEGER, name TEXT)")
        c.executemany("INSERT INTO teams VALUES (?, ?)", [(1, "Brasil"), (2, "Argentina")])
    return db.connect_readonly(str(path))


def test_agent_runs_tool_then_answers(conn):
    client = FakeClient([
        ([tool_use("1", "run_sql", query="SELECT COUNT(*) FROM teams")], "tool_use"),
        ([text("Há 2 times.")], "end_turn"),
    ])
    result = Text2SQLAgent(conn, client=client).ask("Quantos times?")
    assert result.answer == "Há 2 times."
    assert result.queries == ["SELECT COUNT(*) FROM teams"]
    assert result.steps == 2


def test_unsafe_sql_returns_error_to_model_and_loop_continues(conn):
    client = FakeClient([
        ([tool_use("1", "run_sql", query="DROP TABLE teams")], "tool_use"),
        ([text("Não posso alterar o banco.")], "end_turn"),
    ])
    agent = Text2SQLAgent(conn, client=client)
    result = agent.ask("Apague os times")
    tool_result = agent.messages[2]["content"][0]  # tool_result enviado ao modelo
    assert tool_result["is_error"] is True
    assert result.queries == []  # nada foi executado
    assert conn.execute("SELECT COUNT(*) FROM teams").fetchone()[0] == 2


def test_max_steps_guard(conn):
    looping = ([tool_use("x", "list_tables")], "tool_use")
    client = FakeClient([looping] * 3)
    result = Text2SQLAgent(conn, client=client, max_steps=3).ask("?")
    assert "limite de passos" in result.answer
