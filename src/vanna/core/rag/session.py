"""
QueryAgent — RAG session state.

Process-wide singletons for:
  - the current vector store
  - the latest user question per user
  - the latest SELECT result per user (powers the Chart.js panel)
  - the list of known tables (powers the SQL retry hint)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from vanna.core.rag.store import VectorStore


# ---------------------------------------------------------------------------
# Current vector store
# ---------------------------------------------------------------------------

_current_store: Optional[VectorStore] = None


def set_store(store: Optional[VectorStore]) -> None:
    global _current_store
    _current_store = store


def get_store() -> Optional[VectorStore]:
    return _current_store


# ---------------------------------------------------------------------------
# Per-user latest question
# ---------------------------------------------------------------------------

_last_question_per_user: Dict[str, str] = {}


def set_last_question(user_id: str, question: str) -> None:
    if question and question.strip():
        _last_question_per_user[user_id or "anonymous"] = question.strip()


def get_last_question(user_id: str) -> str:
    return _last_question_per_user.get(user_id or "anonymous", "")


# ---------------------------------------------------------------------------
# Per-user latest SELECT result
# ---------------------------------------------------------------------------

_last_result_per_user: Dict[str, Dict[str, Any]] = {}


def set_last_result(
    user_id: str,
    question: str,
    sql: str,
    columns: List[str],
    rows: List[Dict[str, Any]],
) -> None:
    _last_result_per_user[user_id or "anonymous"] = {
        "question": question,
        "sql": sql,
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
    }


def get_last_result(user_id: str) -> Optional[Dict[str, Any]]:
    return _last_result_per_user.get(user_id or "anonymous")


def clear_last_result(user_id: str) -> None:
    _last_result_per_user.pop(user_id or "anonymous", None)


# ---------------------------------------------------------------------------
# Known tables (used by RunSqlTool to build SQL-error hints)
# Populated by indexer.index_schema() right after schema indexing.
# ---------------------------------------------------------------------------

_known_tables: List[str] = []


def set_known_tables(tables: List[str]) -> None:
    """Called by indexer after schema indexing — provides a fast in-memory
    list of tables for the SQL retry hint, without re-querying ChromaDB."""
    global _known_tables
    _known_tables = sorted(set(tables))


def get_known_tables() -> List[str]:
    """Called by RunSqlTool when an EXPLAIN fails — list helps the LLM
    correct misspelled table names."""
    return list(_known_tables)