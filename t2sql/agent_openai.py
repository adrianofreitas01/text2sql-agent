"""Mesmo agente, para qualquer provedor com API compatível com OpenAI.

Serve para Google Gemini (camada gratuita), Groq, OpenRouter, Ollama (local) e outros:
muda só a base_url, a chave e o nome do modelo. O laço é o mesmo do agent.py.
"""
import json
import time

from t2sql.agent import SYSTEM_PROMPT, TOOLS, AgentResult, run_tool

# Mesmas ferramentas, no formato "function calling" da OpenAI.
OPENAI_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": t["name"],
            "description": t["description"],
            "parameters": t["input_schema"],
        },
    }
    for t in TOOLS
]


class OpenAICompatAgent:
    def __init__(self, conn, model: str, client=None, base_url: str | None = None,
                 api_key: str | None = None, max_steps: int = 8,
                 max_retries: int = 3, retry_wait_s: float = 20.0):
        if client is None:
            from openai import OpenAI  # import tardio: os testes rodam sem a biblioteca/chave
            client = OpenAI(base_url=base_url, api_key=api_key)
        self.conn = conn
        self.client = client
        self.model = model
        self.max_steps = max_steps
        self.max_retries = max_retries
        self.retry_wait_s = retry_wait_s
        self.messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]

    def _create(self):
        """Chama o modelo; se o limite gratuito (erro 429) estourar, espera e tenta de novo."""
        for attempt in range(self.max_retries + 1):
            try:
                return self.client.chat.completions.create(
                    model=self.model, messages=self.messages, tools=OPENAI_TOOLS
                )
            except Exception as exc:
                is_rate_limit = type(exc).__name__ == "RateLimitError"
                if not is_rate_limit or attempt == self.max_retries:
                    raise
                wait = self.retry_wait_s * (attempt + 1)
                print(f"[limite do provedor atingido, aguardando {wait:.0f}s e tentando de novo...]")
                time.sleep(wait)

    def reset(self) -> None:
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    def ask(self, question: str) -> AgentResult:
        self.messages.append({"role": "user", "content": question})
        queries: list[str] = []

        for step in range(1, self.max_steps + 1):
            response = self._create()
            message = response.choices[0].message
            # model_dump preserva campos extras que alguns provedores exigem na volta.
            self.messages.append(message.model_dump(exclude_none=True))

            if not message.tool_calls:
                return AgentResult(answer=(message.content or "").strip(), queries=queries, steps=step)

            for call in message.tool_calls:
                try:
                    args = json.loads(call.function.arguments or "{}")
                    content = run_tool(self.conn, call.function.name, args, queries)
                except Exception as exc:  # o erro volta para o modelo corrigir sozinho
                    content = f"Erro: {exc}"
                self.messages.append({"role": "tool", "tool_call_id": call.id, "content": content})

        return AgentResult(
            answer="Não consegui concluir dentro do limite de passos. Tente reformular a pergunta.",
            queries=queries,
            steps=self.max_steps,
        )
