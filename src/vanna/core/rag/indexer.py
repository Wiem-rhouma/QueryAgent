"""
QueryAgent — Schema/documentation/Q→SQL indexer.

Bridges Postgres + free text into the vector store.

Public functions:
  - index_schema(db_config, store)      — walks information_schema, indexes tables + FKs
  - index_documentation(text, store)    — stores admin-provided business rules
  - index_qsql_pair(question, sql, store) — saves a successful Q→SQL pair
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Optional

import asyncpg

from vanna.core.rag.store import VectorStore
from vanna.core.rag import session as rag_session


# ---------------------------------------------------------------------------
# Stable ID generators
# ---------------------------------------------------------------------------

def _table_id(table_name: str) -> str:
    return f"schema_table_{table_name.lower()}"


def _fk_id(from_table: str, from_col: str, to_table: str, to_col: str) -> str:
    return f"schema_fk_{from_table.lower()}_{from_col.lower()}__{to_table.lower()}_{to_col.lower()}"


def _qsql_id(question: str, sql: str) -> str:
    digest = hashlib.sha1(f"{question}||{sql}".encode("utf-8")).hexdigest()[:16]
    return f"qsql_{digest}"


def _doc_id(text: str) -> str:
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]
    return f"doc_{digest}"


# ---------------------------------------------------------------------------
# Auto-generated table purpose
# ---------------------------------------------------------------------------

def _humanize_table_name(name: str) -> str:
    s = name.replace("_", " ")
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s)
    return s.strip().capitalize()


def _infer_purpose(table_name: str, columns: List[Dict[str, Any]]) -> str:
    human = _humanize_table_name(table_name)
    col_names = [c["column_name"].lower() for c in columns]
    n_cols = len(columns)

    if any(c in col_names for c in ("email", "username", "password")):
        return f"{human} — likely stores user/account information ({n_cols} columns)."
    if any(c.endswith("_id") for c in col_names) and n_cols <= 4:
        return f"{human} — likely a junction/link table connecting other entities ({n_cols} columns)."
    if any(c in col_names for c in ("created_at", "updated_at", "create_date")):
        return f"{human} — entity table with audit timestamps ({n_cols} columns)."
    return f"{human} — table with {n_cols} columns."


# ---------------------------------------------------------------------------
# Postgres → table document
# ---------------------------------------------------------------------------

async def _fetch_tables(conn: asyncpg.Connection) -> List[str]:
    rows = await conn.fetch("""
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
        ORDER BY table_name
    """)
    return [r["table_name"] for r in rows]


async def _fetch_columns(conn: asyncpg.Connection, table_name: str) -> List[Dict[str, Any]]:
    rows = await conn.fetch("""
        SELECT column_name, data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = $1
        ORDER BY ordinal_position
    """, table_name)
    return [dict(r) for r in rows]


async def _fetch_primary_keys(conn: asyncpg.Connection, table_name: str) -> List[str]:
    rows = await conn.fetch("""
        SELECT a.attname AS column_name
        FROM pg_index i
        JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
        WHERE i.indrelid = $1::regclass AND i.indisprimary
    """, f"public.{table_name}")
    return [r["column_name"] for r in rows]


async def _fetch_foreign_keys(conn: asyncpg.Connection) -> List[Dict[str, str]]:
    rows = await conn.fetch("""
        SELECT
            tc.table_name AS from_table,
            kcu.column_name AS from_column,
            ccu.table_name AS to_table,
            ccu.column_name AS to_column
        FROM information_schema.table_constraints AS tc
        JOIN information_schema.key_column_usage AS kcu
            ON tc.constraint_name = kcu.constraint_name
        JOIN information_schema.constraint_column_usage AS ccu
            ON ccu.constraint_name = tc.constraint_name
        WHERE tc.constraint_type = 'FOREIGN KEY'
          AND tc.table_schema = 'public'
    """)
    return [dict(r) for r in rows]


def _build_table_document(
    table_name: str,
    columns: List[Dict[str, Any]],
    primary_keys: List[str],
) -> str:
    purpose = _infer_purpose(table_name, columns)
    pk_set = set(primary_keys)

    pretty_cols = []
    for c in columns:
        flags = []
        if c["column_name"] in pk_set:
            flags.append("PK")
        if c["is_nullable"] == "NO":
            flags.append("NOT NULL")
        flag_str = f" [{', '.join(flags)}]" if flags else ""
        pretty_cols.append(f"  - {c['column_name']} ({c['data_type']}){flag_str}")

    ddl_cols = []
    for c in columns:
        nullable = "" if c["is_nullable"] == "YES" else " NOT NULL"
        ddl_cols.append(f"    {c['column_name']} {c['data_type']}{nullable}")
    if primary_keys:
        ddl_cols.append(f"    PRIMARY KEY ({', '.join(primary_keys)})")
    ddl = f"CREATE TABLE {table_name} (\n" + ",\n".join(ddl_cols) + "\n);"

    return (
        f"Table: {table_name}\n"
        f"Purpose: {purpose}\n"
        f"Columns:\n" + "\n".join(pretty_cols) + "\n\n"
        f"DDL:\n{ddl}"
    )


def _build_fk_document(fk: Dict[str, str]) -> str:
    return (
        f"Relationship: {fk['from_table']}.{fk['from_column']} references "
        f"{fk['to_table']}.{fk['to_column']}. "
        f"Each row in {fk['from_table']} belongs to one row in {fk['to_table']}."
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def index_schema(
    db_config: Dict[str, Any],
    store: VectorStore,
) -> Dict[str, int]:
    """
    Index the full public schema of `db_config` into `store`.

    Also publishes the table list into rag_session so RunSqlTool can
    use it when building SQL-error correction hints.
    """
    conn = await asyncpg.connect(
        host=db_config["host"],
        port=db_config["port"],
        database=db_config["database"],
        user=db_config["user"],
        password=db_config["password"],
    )

    try:
        table_names = await _fetch_tables(conn)
        fks = await _fetch_foreign_keys(conn)

        items: List[Dict[str, Any]] = []

        for table_name in table_names:
            columns = await _fetch_columns(conn, table_name)
            primary_keys = await _fetch_primary_keys(conn, table_name)
            content = _build_table_document(table_name, columns, primary_keys)

            items.append({
                "doc_id": _table_id(table_name),
                "content": content,
                "doc_type": "schema",
                "metadata": {
                    "subtype": "table",
                    "table_name": table_name,
                    "column_count": len(columns),
                },
            })

        for fk in fks:
            items.append({
                "doc_id": _fk_id(
                    fk["from_table"], fk["from_column"],
                    fk["to_table"], fk["to_column"],
                ),
                "content": _build_fk_document(fk),
                "doc_type": "schema",
                "metadata": {
                    "subtype": "foreign_key",
                    "from_table": fk["from_table"],
                    "to_table": fk["to_table"],
                },
            })

        store.add_batch(items)

        # Publish table list into session for the SQL retry hint
        rag_session.set_known_tables(table_names)

        return {
            "tables_indexed": len(table_names),
            "fks_indexed": len(fks),
        }

    finally:
        await conn.close()


def index_documentation(text: str, store: VectorStore) -> str:
    if not text or not text.strip():
        raise ValueError("Documentation text cannot be empty.")

    return store.add(
        content=text.strip(),
        doc_type="documentation",
        doc_id=_doc_id(text.strip()),
    )


def index_qsql_pair(question: str, sql: str, store: VectorStore) -> str:
    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")
    if not sql or not sql.strip():
        raise ValueError("SQL cannot be empty.")

    content = (
        f"Example question: {question.strip()}\n"
        f"SQL:\n{sql.strip()}"
    )

    return store.add(
        content=content,
        doc_type="qsql",
        doc_id=_qsql_id(question.strip(), sql.strip()),
        metadata={
            "question_preview": question.strip()[:200],
        },
    )