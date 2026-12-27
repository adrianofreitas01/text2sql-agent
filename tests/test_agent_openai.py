"""Testa o agente compatível com OpenAI com um cliente falso (sem API, sem custo)."""
import json
import sqlite3
from types import SimpleNamespace as NS

import pytest

from t2sql import db
from t2sql.agent_openai import OpenAICompatAgent


class Msg:
    """Imita a mensagem do SDK da OpenAI (inclui model_dump)."""

    def __init__(self, content=None, tool_calls=None):
        self.content, self.tool_calls = content, tool_calls

    def model_dump(self, exclude_none=True):
        d = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            d["tool_calls"] = [
                {"id": c.id, "type": "function",
                 "function": {"name": c.function.name, "arguments": c.function.arguments}}
                for c in self.tool_calls
            ]
        return {k: v for k, v in d.items() if v is not None}


def call(id_, name, **args):
    return NS(id=id_, function=NS(name=name, arguments=json.dumps(args)))


class FakeClient:
    def __init__(self, scripted):
        self.scripted = list(scripted)
        self.chat = NS(completions=self)

    def create(self, **kwargs):
        return NS(choices=[NS(message=self.scripted.pop(0))])


@pytest.fixture
def conn(tmp_path):
    path = tmp_path / "t.db"
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE teams (id INTEGER, name TEXT)")
        c.executemany("INSERT INTO teams VALUES (?, ?)", [(1, "Brasil"), (2, "Argentina")])
    return db.connect_readonly(str(path))


def test_runs_tool_then_answers(conn):
    client = FakeClient([
        Msg(tool_calls=[call("a", "run_sql", query="SELECT COUNT(*) FROM teams")]),
        Msg(content="Há 2 times."),
    ])
    result = OpenAICompatAgent(conn, model="x", client=client).ask("Quantos times?")
    assert result.answer == "Há 2 times."
    assert result.queries == ["SELECT COUNT(*) FROM teams"]
    assert result.steps == 2


def test_unsafe_sql_is_blocked_and_error_goes_back_to_model(conn):
    client = FakeClient([
        Msg(tool_calls=[call("a", "run_sql", query="DROP TABLE teams")]),
        Msg(content="Não posso alterar o banco."),
    ])
    agent = OpenAICompatAgent(conn, model="x", client=client)
    result = agent.ask("Apague os times")
    tool_msg = [m for m in agent.messages if m["role"] == "tool"][0]
    assert tool_msg["content"].startswith("Erro:")
    assert result.queries == []
    assert conn.execute("SELECT COUNT(*) FROM teams").fetchone()[0] == 2


def test_max_steps_guard(conn):
    client = FakeClient([Msg(tool_calls=[call("x", "list_tables")])] * 3)
    result = OpenAICompatAgent(conn, model="x", client=client, max_steps=3).ask("?")
    assert "limite de passos" in result.answer


class RateLimitError(Exception):
    """Imita openai.RateLimitError (o código identifica pelo nome da classe)."""


class FlakyClient(FakeClient):
    def __init__(self, scripted, failures):
        super().__init__(scripted)
        self.failures = failures

    def create(self, **kwargs):
        if self.failures:
            self.failures -= 1
            raise RateLimitError("429")
        return super().create(**kwargs)


def test_retries_on_rate_limit_then_succeeds(conn):
    client = FlakyClient([Msg(content="ok")], failures=2)
    agent = OpenAICompatAgent(conn, model="x", client=client, retry_wait_s=0)
    assert agent.ask("?").answer == "ok"


def test_gives_up_after_max_retries(conn):
    client = FlakyClient([Msg(content="ok")], failures=10)
    agent = OpenAICompatAgent(conn, model="x", client=client, max_retries=2, retry_wait_s=0)
    with pytest.raises(RateLimitError):
        agent.ask("?")
