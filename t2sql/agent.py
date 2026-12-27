"""Agente text-to-SQL: laço de tool use com a API da Anthropic.

O modelo decide quais ferramentas chamar (listar tabelas, descrever tabela, executar SQL),
o Python executa com validação e devolve o resultado, até o modelo responder em texto.
"""
import json
import os
from dataclasses import dataclass, field

from t2sql import db

DEFAULT_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")

SYSTEM_PROMPT = """Você é um assistente de análise de dados. Responda perguntas em português \
consultando um banco SQLite por meio das ferramentas disponíveis.

Regras:
- Comece explorando o esquema (list_tables e describe_table) antes de escrever SQL.
- Use apenas consultas SELECT. Nunca tente alterar o banco.
- Baseie toda resposta nos resultados retornados pelas ferramentas. Nunca invente números.
- Se a pergunta não puder ser respondida com os dados disponíveis, diga isso claramente.
- Seja eficiente: use o menor número possível de chamadas. Combine consultas quando der.
- Se uma consulta der erro, leia a mensagem, corrija e tente de novo.
- Fique atento a colunas que separam categorias (por exemplo, masculino e feminino) e filtre quando a pergunta exigir.
- Na resposta final, seja direto, cite os números e explique em uma frase como chegou neles.
"""

TOOLS = [
    {
        "name": "list_tables",
        "description": "Lista as tabelas do banco e a quantidade de linhas de cada uma.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "describe_table",
        "description": "Mostra colunas, tipos e 3 linhas de exemplo de uma tabela.",
        "input_schema": {
            "type": "object",
            "properties": {"table": {"type": "string", "description": "Nome da tabela"}},
            "required": ["table"],
        },
    },
    {
        "name": "run_sql",
        "description": (
            "Executa uma consulta SELECT (SQLite) e retorna colunas e linhas. "
            "O resultado é limitado a 50 linhas."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Consulta SQL (SELECT ou WITH)"}},
            "required": ["query"],
        },
    },
]


def run_tool(conn, name: str, tool_input: dict, queries: list[str]) -> str:
    """Executa uma ferramenta pedida pelo modelo e devolve o resultado como JSON.

    Compartilhada por todos os provedores de IA (Anthropic, OpenAI-compatível etc.).
    """
    if name == "list_tables":
        return json.dumps(db.list_tables(conn), ensure_ascii=False)
    if name == "describe_table":
        return json.dumps(db.describe_table(conn, tool_input["table"]), ensure_ascii=False, default=str)
    if name == "run_sql":
        result = db.run_query(conn, tool_input["query"])
        queries.append(result["sql"])
        return json.dumps(result, ensure_ascii=False, default=str)
    raise ValueError(f"Ferramenta desconhecida: {name}")


@dataclass
class AgentResult:
    answer: str
    queries: list[str] = field(default_factory=list)
    steps: int = 0


class Text2SQLAgent:
    def __init__(self, conn, client=None, model: str = DEFAULT_MODEL, max_steps: int = 8):
        if client is None:
            import anthropic  # import tardio: os testes rodam sem a biblioteca/chave
            client = anthropic.Anthropic()  # lê ANTHROPIC_API_KEY do ambiente
        self.conn = conn
        self.client = client
        self.model = model
        self.max_steps = max_steps
        self.messages: list[dict] = []

    def reset(self) -> None:
        self.messages = []

    def _execute_tool(self, name: str, tool_input: dict, queries: list[str]) -> str:
        return run_tool(self.conn, name, tool_input, queries)

    def ask(self, question: str) -> AgentResult:
        self.messages.append({"role": "user", "content": question})
        queries: list[str] = []

        for step in range(1, self.max_steps + 1):
            response = self.client.messages.create(
                model=self.model,
                max_tokens=1500,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=self.messages,
            )
            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason != "tool_use":
                text = "".join(b.text for b in response.content if b.type == "text").strip()
                return AgentResult(answer=text, queries=queries, steps=step)

            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                try:
                    content, is_error = self._execute_tool(block.name, block.input, queries), False
                except Exception as exc:  # o erro volta para o modelo corrigir sozinho
                    content, is_error = f"Erro: {exc}", True
                tool_results.append(
                    {"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": is_error}
                )
            self.messages.append({"role": "user", "content": tool_results})

        return AgentResult(
            answer="Não consegui concluir dentro do limite de passos. Tente reformular a pergunta.",
            queries=queries,
            steps=self.max_steps,
        )
