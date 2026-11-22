"""
QueryAgent — Retriever.

Turns a user question into a prompt-ready context string by querying
the vector store for the most relevant schema chunks, Q→SQL examples,
and business documentation.

Public API:
  - retrieve_context(question, store)        → formatted string
  - retrieve_raw(question, store)            → structured dict (for debugging/tests)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from vanna.core.rag.store import VectorStore, RetrievedDoc


# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------

DEFAULT_K_TABLES = 5        # guaranteed table-doc slots
DEFAULT_K_FKS = 5           # guaranteed FK-doc slots
DEFAULT_K_QSQL = 3          # few-shot examples
DEFAULT_K_DOCS = 2          # business rules

# Cosine distance cutoffs (MiniLM-tuned).
# Schema docs are short technical text — questions in natural language sit
# 0.7–0.9 away from them even for genuinely relevant tables. So we use a
# looser cutoff for schema.
# qsql + documentation are written in natural language — distances cluster
# tightly, so we keep the strict cutoff.
MAX_DISTANCE_SCHEMA = 0.95
MAX_DISTANCE_NL = 0.75   # qsql + documentation


# ---------------------------------------------------------------------------
# Data type
# ---------------------------------------------------------------------------

@dataclass
class RetrievalResult:
    """Structured output of a retrieval — easy to inspect or test against."""
    schema: List[RetrievedDoc] = field(default_factory=list)
    qsql: List[RetrievedDoc] = field(default_factory=list)
    docs: List[RetrievedDoc] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.schema) + len(self.qsql) + len(self.docs)

    @property
    def is_empty(self) -> bool:
        return self.total == 0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _filter_by_distance(docs: List[RetrievedDoc], cutoff: float) -> List[RetrievedDoc]:
    """Drop results that are too dissimilar to be useful."""
    return [d for d in docs if d.distance <= cutoff]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def retrieve_raw(
    question: str,
    store: VectorStore,
    k_tables: int = DEFAULT_K_TABLES,
    k_fks: int = DEFAULT_K_FKS,
    k_qsql: int = DEFAULT_K_QSQL,
    k_docs: int = DEFAULT_K_DOCS,
    max_distance_schema: float = MAX_DISTANCE_SCHEMA,
    max_distance_nl: float = MAX_DISTANCE_NL,
) -> RetrievalResult:
    """
    Run four filtered queries against the store and return them grouped.

    Two distance cutoffs are used: schema docs sit far from natural-language
    questions even when relevant, so we give them more rope (0.95).
    Q→SQL examples and documentation are themselves natural language and
    cluster tightly with good matches, so they get the strict 0.75 cutoff.
    """
    if not question or not question.strip():
        return RetrievalResult()

    table_hits = store.query_with_filter(
        question, k=k_tables,
        where={"$and": [{"doc_type": "schema"}, {"subtype": "table"}]},
    )

    fk_hits = store.query_with_filter(
        question, k=k_fks,
        where={"$and": [{"doc_type": "schema"}, {"subtype": "foreign_key"}]},
    )

    schema_hits = table_hits + fk_hits

    qsql_hits = store.query(question, k=k_qsql, doc_type="qsql")
    doc_hits = store.query(question, k=k_docs, doc_type="documentation")

    return RetrievalResult(
        schema=_filter_by_distance(schema_hits, max_distance_schema),
        qsql=_filter_by_distance(qsql_hits, max_distance_nl),
        docs=_filter_by_distance(doc_hits, max_distance_nl),
    )


def format_context(result: RetrievalResult) -> str:
    """
    Render a RetrievalResult as a string suitable for injection into a system prompt.

    Sections appear in priority order: examples → business rules → schema.
    Empty sections are omitted entirely.
    """
    if result.is_empty:
        return "No relevant context found in the knowledge base."

    parts: List[str] = []

    if result.qsql:
        parts.append("=== RELEVANT EXAMPLES (from past successful queries) ===\n")
        for i, doc in enumerate(result.qsql, 1):
            parts.append(f"-- Example {i} --\n{doc.content}\n")

    if result.docs:
        parts.append("\n=== BUSINESS DEFINITIONS ===\n")
        for doc in result.docs:
            parts.append(f"- {doc.content}")
        parts.append("")

    if result.schema:
        tables = [d for d in result.schema if d.metadata.get("subtype") == "table"]
        fks = [d for d in result.schema if d.metadata.get("subtype") == "foreign_key"]
        other = [d for d in result.schema if d not in tables and d not in fks]

        parts.append("\n=== RELEVANT SCHEMA ===\n")

        for table in tables:
            parts.append(table.content)
            parts.append("")

        if fks:
            parts.append("Relationships between these tables:")
            for fk in fks:
                parts.append(f"  - {fk.content}")
            parts.append("")

        for o in other:
            parts.append(o.content)

    return "\n".join(parts).rstrip()


def retrieve_context(
    question: str,
    store: VectorStore,
    k_tables: int = DEFAULT_K_TABLES,
    k_fks: int = DEFAULT_K_FKS,
    k_qsql: int = DEFAULT_K_QSQL,
    k_docs: int = DEFAULT_K_DOCS,
    max_distance_schema: float = MAX_DISTANCE_SCHEMA,
    max_distance_nl: float = MAX_DISTANCE_NL,
) -> str:
    """
    One-call convenience: retrieve + format.

    This is what `DynamicSystemPromptBuilder` will call in Step 2d.
    """
    result = retrieve_raw(
        question=question,
        store=store,
        k_tables=k_tables,
        k_fks=k_fks,
        k_qsql=k_qsql,
        k_docs=k_docs,
        max_distance_schema=max_distance_schema,
        max_distance_nl=max_distance_nl,
    )
    return format_context(result)