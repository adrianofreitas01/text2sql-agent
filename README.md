# text2sql-agent

Faça perguntas em português sobre um banco de dados e receba respostas com base em consultas SQL reais.
Um agente de IA explora o esquema, escreve o SQL, executa com segurança e explica o resultado.

> Projeto de portfólio em Python com tool use, compatível com Anthropic e com provedores no padrão OpenAI (como Gemini). Exemplo incluído: histórico das Copas do Mundo.

![Exemplo de uso](docs/exemplo-1.png)
![Exemplo de uso](docs/exemplo-2.png)
![Exemplo de uso](docs/exemplo-3.png)

## Como funciona

```mermaid
flowchart LR
    U[Pergunta em português] --> A[Agente]
    A -->|tool use| M[Modelo de IA]
    M -->|list_tables / describe_table / run_sql| A
    A --> V[Validador de SQL]
    V --> D[(SQLite somente leitura)]
    D --> A
    A --> R[Resposta + SQL usado]
```

1. O modelo recebe a pergunta e três ferramentas: `list_tables`, `describe_table` e `run_sql`.
2. Ele explora o esquema antes de escrever a consulta.
3. O Python valida e executa o SQL, e devolve as linhas ao modelo.
4. Se a consulta der erro, o erro volta ao modelo, que corrige sozinho.
5. O modelo responde em texto, citando os números obtidos.

## Segurança (defesa em camadas)

O modelo gera o SQL, então o SQL não é tratado como confiável:

| Camada | O que faz |
|---|---|
| Validador (`safety.py`) | Aceita só `SELECT`/`WITH`, um único comando, sem palavras-chave de escrita. Ignora palavras dentro de strings e comentários. |
| Banco somente leitura | Conexão aberta com `mode=ro` e `PRAGMA query_only`. Mesmo que o validador falhe, o banco não aceita escrita. |
| Limite de linhas | No máximo 50 linhas por consulta voltam ao modelo. |
| Timeout | Consultas acima de 5 s são interrompidas. |
| Limite de passos | O agente para após 8 chamadas ao modelo por pergunta. |
| Nome de tabela | `describe_table` só aceita nomes que existem no banco. |

## Como rodar

```bash
python -m venv .venv && source .venv/bin/activate   # no Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env        # coloque sua ANTHROPIC_API_KEY no .env
python scripts/build_worldcup_db.py                 # baixa os dados e cria data/worldcup.db

python -m t2sql "Quais seleções foram campeãs mais vezes entre os homens?"
python -m t2sql             # modo chat interativo
```

Para usar outro banco SQLite: `python -m t2sql --db caminho/do/banco.db`.

## Escolhendo o provedor de IA (inclusive gratuito)

O agente funciona com dois tipos de provedor, escolhidos pelo arquivo `.env`:

| `LLM_PROVIDER` | Para quê | Variáveis |
|---|---|---|
| `openai` | Qualquer API compatível com OpenAI: **Google Gemini (camada gratuita)**, Groq, OpenRouter, Ollama (local) | `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` |
| `anthropic` | API da Anthropic (paga) | `ANTHROPIC_API_KEY` |

Exemplo com Gemini (chave gratuita criada no Google AI Studio, sem cartão):

```
LLM_PROVIDER=openai
LLM_API_KEY=sua_chave
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_MODEL=id_do_modelo_flash_listado_no_ai_studio
```

Camadas gratuitas têm limite de uso, e alguns provedores podem usar os dados enviados para melhorar seus produtos.
Este projeto usa só dados públicos, mas nunca envie dados sensíveis em planos gratuitos.

## Exemplos de perguntas

- Quais países já sediaram mais de uma Copa do Mundo masculina?
- Quem foi o maior artilheiro de uma única edição?
- Qual foi a média de gols por jogo em cada Copa masculina?
- Quantas partidas terminaram em pênaltis?

## Testes

```bash
pytest
```

Os testes usam um cliente falso no lugar da API, então rodam sem chave e sem custo. Cobrem o validador de SQL,
o acesso ao banco (somente leitura, limite de linhas, timeout) e o laço do agente (incluindo SQL recusado e limite de passos).

## Limitações

- Funciona com SQLite. Para MySQL/Postgres seria preciso trocar a camada `db.py`.
- Os dados vão até 2022 (masculino) e 2019 (feminino) e misturam as duas categorias. O agente é instruído a filtrar, mas confira o SQL exibido.
- O modelo pode errar na interpretação da pergunta. Por isso o SQL executado é sempre mostrado, para você poder auditar.
- Cada pergunta gera chamadas pagas à API. O limite de passos ajuda a controlar o custo.

## Próximos passos

- Avaliação automática: conjunto de perguntas com respostas esperadas para medir a taxa de acerto.
- Interface web (Streamlit) com gráfico automático para resultados numéricos.
- Suporte a MySQL e a mais de um banco.

## Dados e atribuição

Dados das Copas do Mundo: **Fjelstul World Cup Database**, (c) 2023 Joshua C. Fjelstul, Ph.D.,
licença [CC-BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/legalcode).
Repositório original: https://www.github.com/jfjelstul/worldcup.
Modificação: os CSVs originais são carregados sem alteração de conteúdo em um banco SQLite local.
Os dados não são distribuídos neste repositório; o script os baixa da fonte.

## Licença

Código sob licença MIT (veja `LICENSE`). Os dados seguem a licença própria indicada acima.
