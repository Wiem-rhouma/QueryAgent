# QueryAgent: Text-to-SQL assistant

QueryAgent lets a user ask questions about a PostgreSQL database in plain language. It turns each question into SQL, runs it, and returns a table, a chart and a short summary.

Built as a PFA (end-of-year project) at FS Sfax by **[Your name]** and **[Binome name]**.

> **Credit:** this project is built on top of [Vanna 2.0](https://github.com/vanna-ai/vanna) (MIT license). The Vanna code and its license are kept in this repository. The parts listed under "What we built" are our own work.

## What we built

On top of Vanna's agent framework, we added:

- **Authentication**: login page and JWT tokens with two roles, `admin` and `user` (`auth.py`, `login.html`).
- **Dynamic database connection**: an admin can connect any PostgreSQL database from the interface (`/api/db/connect`). The configuration is saved and reloaded at startup.
- **Our own RAG layer**: the schema (tables, columns, foreign keys) is indexed into a vector store, and only the relevant context is retrieved for each question and injected into the system prompt.
- **Training endpoint**: an admin can add question→SQL examples or documentation to the knowledge base (`/api/vanna/train`).
- **Custom LLM service** using the Groq API (`openia_llm.py`).
- **Role-aware system prompt** with strict rules to limit retries and hallucinated table names.
- **Result endpoint** for the chart panel (`/api/last-result`).

## Architecture

```
User → login.html (JWT) → FastAPI (main.py)
                              ├─ Agent (Vanna) + Groq LLM
                              ├─ RAG: schema indexing + retrieval
                              └─ PostgreSQL (SQL execution)
```

## Getting started

**Requirements:** Python 3.10+, PostgreSQL, a Groq API key.

```bash
git clone https://github.com/loujeinmbarek/PFA_queryAgent.git
cd PFA_queryAgent
python -m venv .venv && source .venv/bin/activate
pip install -e .
cp .env.example .env        # then fill in your own values
uvicorn main:app --reload
```

Then open the app in your browser, log in as an admin, and connect your database.

The demo database used during development is [Pagila](https://github.com/devrimgunduz/pagila), a PostgreSQL sample database.

## Configuration

All secrets are read from `.env` (never committed). See `.env.example`:

```
GROQ_API_KEY=your_key_here
JWT_SECRET=change_me
```

## Example questions (Pagila)

- "Top 10 customers by total payments"
- "Monthly rental revenue for 2005"

## Status and limitations

- [Add what works well, e.g. accuracy on your test questions.]
- [Add known limits, e.g. PostgreSQL only, English questions.]

## License

MIT. See [LICENSE](LICENSE). Vanna is © its original authors.
