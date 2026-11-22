from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, Dict
import asyncpg
import json
import os

from vanna import Agent
from vanna.servers.fastapi.routes import register_chat_routes
from vanna.servers.base import ChatHandler
from vanna.tools import RunSqlTool
from vanna.core.registry import ToolRegistry
from vanna.core.user import UserResolver, User, RequestContext
from vanna.integrations.postgres import PostgresRunner
from vanna.integrations.local.agent_memory import DemoAgentMemory
from vanna.core.agent.config import AgentConfig
from vanna.core.system_prompt.base import SystemPromptBuilder

# ─── RAG layer ────────────────────────────────────────────────────────────────
from vanna.core.rag.store import VectorStore
from vanna.core.rag.indexer import index_schema, index_qsql_pair, index_documentation
from vanna.core.rag.retriever import retrieve_context
from vanna.core.rag import session as rag_session
# ──────────────────────────────────────────────────────────────────────────────

from openia_llm import OpeniaLlmService
from auth import auth_router, decode_token


# ── DB config file path ───────────────────────────────────────────────────────
DB_CONFIG_FILE = "db_config.json"


# ── In-memory state ───────────────────────────────────────────────────────────
_current_db = {
    "config": None,
}


# ── Pydantic model for training request ──────────────────────────────────────
class TrainRequest(BaseModel):
    type:     str
    question: Optional[str] = ""
    content:  str


# ── Pydantic model for DB connection request ──────────────────────────────────
class DBConnectRequest(BaseModel):
    host:     str
    port:     int = 5432
    database: str
    user:     str
    password: str


# ── Persist DB config to file ─────────────────────────────────────────────────
def save_db_config(config: dict):
    with open(DB_CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)


def load_db_config() -> Optional[dict]:
    try:
        if os.path.exists(DB_CONFIG_FILE):
            with open(DB_CONFIG_FILE, "r") as f:
                data = json.load(f)
                return data if data else None
    except Exception:
        pass
    return None


# ── Index a database into RAG ────────────────────────────────────────────────
async def index_database(config: dict) -> Dict[str, int]:
    """Build a VectorStore for the given database, index its schema, publish via rag_session."""
    store = VectorStore(db_name=config["database"])
    counts = await index_schema(config, store)
    rag_session.set_store(store)
    return {"store": store, **counts}


# ── Dynamic system prompt ─────────────────────────────────────────────────────
class DynamicSystemPromptBuilder(SystemPromptBuilder):
    async def build_system_prompt(self, user, tool_schemas) -> str:
        role    = "admin" if "admin" in (user.group_memberships or []) else "user"
        store   = rag_session.get_store()
        db_name = _current_db["config"]["database"] if _current_db.get("config") else "not connected"

        question = rag_session.get_last_question(user.id) if user else ""

        if store is None:
            context_section = "No database connected yet."
        elif not question:
            context_section = f"Database '{db_name}' is connected and indexed. Ask a question to get started."
        else:
            context_section = retrieve_context(question, store)

        return f"""You are QueryAgent, an AI data analyst.
USER: {user.id} | ROLE: {role} | DATABASE: {db_name}

{context_section}

STRICT RULES:
1. Use ONLY table/column names from the context above
2. After ANY successful query result — respond and STOP
3. Do NOT call run_sql again after a successful result
4. Do NOT repeat failed queries — fix once then stop
5. Maximum 2 attempts per question
6. If a table doesn't exist in the context, say so clearly
7. Always write clean SQL with proper aliases
8. Use DATE_TRUNC for date grouping (PostgreSQL syntax)"""


# ── JWT User resolver ─────────────────────────────────────────────────────────
class JWTUserResolver(UserResolver):
    async def resolve_user(self, request_context: RequestContext) -> User:
        token = None
        if hasattr(request_context, 'headers'):
            auth = request_context.headers.get("authorization", "")
            if auth.startswith("Bearer "):
                token = auth[7:]
        if token:
            try:
                payload  = decode_token(token)
                username = payload.get("sub", "anonymous")
                role     = payload.get("role", "user")
                return User(
                    id=username,
                    email=f"{username}@queryagent.local",
                    group_memberships=["admin"] if role == "admin" else ["user"]
                )
            except Exception:
                pass
        return User(id="anonymous", email="anonymous@queryagent.local", group_memberships=["user"])


# ── ChatHandler that captures the user question into rag_session ──────────────
class QueryAgentChatHandler(ChatHandler):
    async def handle_stream(self, request):
        user_id = "anonymous"
        try:
            headers = getattr(request.request_context, "headers", {}) or {}
            auth = headers.get("authorization", "")
            if auth.startswith("Bearer "):
                user_id = decode_token(auth[7:]).get("sub", "anonymous")
        except Exception:
            pass

        rag_session.set_last_question(user_id, request.message or "")

        async for chunk in super().handle_stream(request):
            yield chunk


# ── FastAPI app ───────────────────────────────────────────────────────────────
app = FastAPI(title="QueryAgent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)

# ── Vanna setup ───────────────────────────────────────────────────────────────
llm = OpeniaLlmService(
    api_key=os.getenv("GROQ_API_KEY", "GROQ_API_KEY")
)

sql_runner = PostgresRunner(
    host=os.getenv("DB_HOST", "localhost"), port=5432,
    database=os.getenv("DB_NAME", "pagila"),
    user=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD"),
)

tools = ToolRegistry()
tools.register_local_tool(RunSqlTool(sql_runner=sql_runner), access_groups=[])

agent = Agent(
    llm_service=llm,
    tool_registry=tools,
    user_resolver=JWTUserResolver(),
    agent_memory=DemoAgentMemory(),
    system_prompt_builder=DynamicSystemPromptBuilder(),
    config=AgentConfig(max_tool_iterations=5, stream_responses=True)
)

chat_handler = QueryAgentChatHandler(agent)


# ── /api/vanna/train — Admin "Train Agent" page endpoint ──────────────────────
@app.post("/api/vanna/train")
async def train(body: TrainRequest, request: Request):
    auth = request.headers.get("authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else None
    if not token:
        return JSONResponse(status_code=401, content={"detail": "Not authenticated"})
    try:
        payload = decode_token(token)
        if payload.get("role") != "admin":
            return JSONResponse(status_code=403, content={"detail": "Admin access required"})
    except HTTPException as e:
        return JSONResponse(status_code=e.status_code, content={"detail": e.detail})
    except Exception:
        return JSONResponse(status_code=401, content={"detail": "Invalid token"})

    store = rag_session.get_store()
    if store is None:
        return JSONResponse(
            status_code=400,
            content={"detail": "No database connected. Connect a database before training."},
        )

    train_type = (body.type or "").strip().lower()
    content    = (body.content or "").strip()

    if not content:
        return JSONResponse(status_code=400, content={"detail": "Content cannot be empty"})

    if train_type not in ("sql", "documentation"):
        return JSONResponse(
            status_code=400,
            content={"detail": f"Unknown training type: '{body.type}'. Use 'sql' or 'documentation'."},
        )

    try:
        if train_type == "sql":
            question = (body.question or "").strip()
            if not question:
                return JSONResponse(
                    status_code=400,
                    content={"detail": "Question is required for SQL examples"},
                )

            doc_id = index_qsql_pair(question=question, sql=content, store=store)
            print(f"[Train] Admin added Q→SQL example ({doc_id}): {question[:60]}")
            return {
                "success": True,
                "message": "SQL example added to the RAG knowledge base",
                "doc_id":  doc_id,
                "type":    "sql",
            }

        doc_id = index_documentation(content, store)
        print(f"[Train] Admin added documentation ({doc_id}): {content[:60]}")
        return {
            "success": True,
            "message": "Documentation added to the RAG knowledge base",
            "doc_id":  doc_id,
            "type":    "documentation",
        }

    except Exception as e:
        print(f"[Train] Failed: {e}")
        return JSONResponse(
            status_code=500,
            content={"detail": f"Failed to save training data: {str(e)}"},
        )


# ── Register Vanna's chat routes (chat_sse, chat_poll, chat_websocket) ────────
register_chat_routes(app, chat_handler)


# ── Startup: auto-connect if db_config.json has data ─────────────────────────
@app.on_event("startup")
async def startup():
    saved = load_db_config()
    if saved:
        print(f"[QueryAgent] Found saved DB config → connecting to '{saved['database']}'...")
        try:
            result = await index_database(saved)
            _current_db["config"] = saved
            print(f"[QueryAgent] ✅ Indexed {result['tables_indexed']} tables, {result['fks_indexed']} FKs into RAG")

            new_runner = PostgresRunner(
                host=saved["host"], port=saved["port"],
                database=saved["database"],
                user=saved["user"], password=saved["password"],
            )

            updated = False
            for tool in tools._tools.values():
                if hasattr(tool, 'sql_runner'):
                    tool.sql_runner = new_runner
                    updated = True
                    break
            if not updated:
                tools.register_local_tool(RunSqlTool(sql_runner=new_runner), access_groups=[])

            print(f"[QueryAgent] ✅ Auto-connected to '{saved['database']}'")
        except Exception as e:
            print(f"[QueryAgent] ❌ Auto-connect failed: {e}")


# ── /api/db/status ────────────────────────────────────────────────────────────
@app.get("/api/db/status")
async def db_status():
    if _current_db["config"]:
        cfg = _current_db["config"]
        return {
            "connected": True,
            "database":  cfg["database"],
            "host":      cfg["host"],
            "port":      cfg["port"],
        }
    return {"connected": False}


# ── /api/db/connect ───────────────────────────────────────────────────────────
@app.post("/api/db/connect")
async def connect_database(body: DBConnectRequest, request: Request):
    auth  = request.headers.get("authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else None
    if not token:
        return JSONResponse(status_code=401, content={"success": False, "message": "Not authenticated"})
    try:
        payload = decode_token(token)
        if payload.get("role") != "admin":
            return JSONResponse(status_code=403, content={"success": False, "message": "Admin only"})
    except HTTPException as e:
        return JSONResponse(status_code=e.status_code, content={"success": False, "message": e.detail})
    except Exception:
        return JSONResponse(status_code=401, content={"success": False, "message": "Invalid token"})

    config = {
        "host":     body.host,
        "port":     body.port,
        "database": body.database,
        "user":     body.user,
        "password": body.password,
    }

    try:
        result = await index_database(config)
        _current_db["config"] = config

        new_runner = PostgresRunner(
            host=body.host, port=body.port,
            database=body.database,
            user=body.user, password=body.password,
        )
        for tool in tools._tools.values():
            if hasattr(tool, 'sql_runner'):
                tool.sql_runner = new_runner
                break
        else:
            tools.register_local_tool(RunSqlTool(sql_runner=new_runner), access_groups=[])

        save_db_config(config)

        return {
            "success":        True,
            "message":        f"Connected to '{body.database}'. Indexed {result['tables_indexed']} tables and {result['fks_indexed']} foreign keys.",
            "database":       body.database,
            "tables_indexed": result["tables_indexed"],
            "fks_indexed":    result["fks_indexed"],
        }

    except asyncpg.InvalidPasswordError:
        return JSONResponse(status_code=400, content={"success": False, "message": "Wrong password"})
    except asyncpg.InvalidCatalogNameError:
        return JSONResponse(status_code=400, content={"success": False, "message": f"Database '{body.database}' not found"})
    except OSError:
        return JSONResponse(status_code=400, content={"success": False, "message": f"Cannot reach {body.host}:{body.port}"})
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


# ── /api/last-result — Returns last SELECT result for the chart panel ────────
@app.get("/api/last-result")
async def last_result(request: Request):
    auth = request.headers.get("authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else None
    user_id = "anonymous"
    if token:
        try:
            user_id = decode_token(token).get("sub", "anonymous")
        except Exception:
            pass

    result = rag_session.get_last_result(user_id)
    if result is None:
        return JSONResponse(
            status_code=404,
            content={"available": False, "message": "No query results yet. Ask a question first."},
        )

    return {
        "available": True,
        "question":  result["question"],
        "sql":       result["sql"],
        "columns":   result["columns"],
        "rows":      result["rows"],
        "row_count": result["row_count"],
    }