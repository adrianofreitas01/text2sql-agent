"""Interface de linha de comando."""
import argparse
import os
import sys

from dotenv import load_dotenv

from t2sql.db import connect_readonly


def build_agent(conn):
    """Escolhe o provedor de IA pelo arquivo .env (LLM_PROVIDER=anthropic ou openai)."""
    provider = os.getenv("LLM_PROVIDER", "anthropic").lower()

    if provider == "anthropic":
        if not os.getenv("ANTHROPIC_API_KEY"):
            sys.exit("Defina ANTHROPIC_API_KEY no arquivo .env (veja .env.example).")
        from t2sql.agent import Text2SQLAgent
        return Text2SQLAgent(conn)

    if provider == "openai":  # qualquer API compatível: Gemini, Groq, OpenRouter, Ollama...
        missing = [v for v in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL") if not os.getenv(v)]
        if missing:
            sys.exit(f"Defina no arquivo .env: {', '.join(missing)} (veja .env.example).")
        from t2sql.agent_openai import OpenAICompatAgent
        return OpenAICompatAgent(
            conn,
            model=os.environ["LLM_MODEL"],
            base_url=os.environ["LLM_BASE_URL"],
            api_key=os.environ["LLM_API_KEY"],
        )

    sys.exit(f"LLM_PROVIDER inválido: {provider!r}. Use 'anthropic' ou 'openai'.")


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Faça perguntas em português sobre um banco SQLite.")
    parser.add_argument("question", nargs="?", help="Pergunta única. Sem ela, abre um chat interativo.")
    parser.add_argument("--db", default="data/worldcup.db", help="Caminho do banco SQLite.")
    parser.add_argument("--hide-sql", action="store_true", help="Não mostrar o SQL executado.")
    args = parser.parse_args()

    agent = build_agent(connect_readonly(args.db))

    def respond(question: str) -> None:
        try:
            result = agent.ask(question)
        except Exception as exc:
            if type(exc).__name__ != "RateLimitError":
                raise
            print(
                "\nO limite gratuito do provedor foi atingido (erro 429). "
                "Espere alguns minutos e tente de novo. Se persistir, o limite diário "
                "acabou: tente amanhã ou veja os limites no painel do seu provedor.\n"
            )
            return
        if not args.hide_sql:
            for q in result.queries:
                print(f"\n[SQL] {q}")
        print(f"\n{result.answer}\n")

    if args.question:
        respond(args.question)
        return

    print("Chat com o banco. Digite 'sair' para encerrar.\n")
    while True:
        try:
            question = input("Pergunta> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower() in {"sair", "exit", "quit"}:
            break
        if question:
            respond(question)


if __name__ == "__main__":
    main()
