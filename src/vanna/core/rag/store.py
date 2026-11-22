"""
QueryAgent — Vector store wrapper.

Single responsibility: persist and retrieve embeddings.
Knows nothing about schemas, documentation, or SQL — those concerns
live in indexer.py and retriever.py.

Why this lives in its own file:
  - ChromaDB-specific code is isolated; swapping to Pinecone or pgvector
    later means rewriting only this file.
  - Easy to mock in tests (no real embeddings needed).
  - One place to enforce the "collection per database" rule.

Embeddings are generated locally via sentence-transformers — no network
calls, no API keys, no per-query cost. The model is downloaded once
to ~/.cache/huggingface/ and reused across runs.
"""

from __future__ import annotations

import os
import re
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional

import chromadb
from chromadb.config import Settings
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CHROMA_PATH = os.getenv("QUERYAGENT_CHROMA_PATH", ".chromadb")

EMBEDDING_MODEL = os.getenv(
    "QUERYAGENT_EMBED_MODEL",
    "sentence-transformers/all-MiniLM-L6-v2",
)

DocType = Literal["schema", "documentation", "qsql"]


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------

@dataclass
class RetrievedDoc:
    """One result from a similarity query."""
    id: str
    content: str
    doc_type: DocType
    metadata: Dict[str, Any]
    distance: float


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sanitize_collection_name(db_name: str) -> str:
    """
    ChromaDB collection names must be 3-63 chars, alphanumeric + _ + -.
    We prefix with 'qa_' so all QueryAgent collections are grouped.
    """
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", db_name).strip("_").lower()
    if not slug:
        slug = "default"
    name = f"qa_{slug}"
    return name[:63]


_embedding_fn_cache: Optional[SentenceTransformerEmbeddingFunction] = None


def _get_embedding_function() -> SentenceTransformerEmbeddingFunction:
    """Lazy-load + cache the sentence-transformers embedding function."""
    global _embedding_fn_cache
    if _embedding_fn_cache is None:
        _embedding_fn_cache = SentenceTransformerEmbeddingFunction(
            model_name=EMBEDDING_MODEL,
        )
    return _embedding_fn_cache


# ---------------------------------------------------------------------------
# Main class
# ---------------------------------------------------------------------------

class VectorStore:
    """
    Per-database vector store.

    One instance = one ChromaDB collection = one connected database.
    """

    def __init__(self, db_name: str):
        if not db_name or not db_name.strip():
            raise ValueError("VectorStore requires a non-empty db_name.")

        self.db_name = db_name
        self.collection_name = _sanitize_collection_name(db_name)

        self._client = chromadb.PersistentClient(
            path=CHROMA_PATH,
            settings=Settings(anonymized_telemetry=False),
        )

        self._embed_fn = _get_embedding_function()

        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self._embed_fn,
            metadata={"hnsw:space": "cosine"},
        )

    # ----- write -----------------------------------------------------------

    def add(
        self,
        content: str,
        doc_type: DocType,
        metadata: Optional[Dict[str, Any]] = None,
        doc_id: Optional[str] = None,
    ) -> str:
        """
        Add one document. Returns the document ID.
        Idempotent — same doc_id re-added overwrites the previous entry.
        """
        if not content or not content.strip():
            raise ValueError("Cannot add empty content to vector store.")

        doc_id = doc_id or f"{doc_type}_{uuid.uuid4().hex[:12]}"

        meta: Dict[str, Any] = {"doc_type": doc_type}
        if metadata:
            for k, v in metadata.items():
                meta[k] = v if isinstance(v, (str, int, float, bool)) else str(v)

        self._collection.upsert(
            ids=[doc_id],
            documents=[content],
            metadatas=[meta],
        )
        return doc_id

    def add_batch(self, items: List[Dict[str, Any]]) -> List[str]:
        """
        Bulk insert. Each item needs: content, doc_type.
        Optional: metadata, doc_id.
        """
        if not items:
            return []

        ids, docs, metas = [], [], []
        for item in items:
            content = item.get("content")
            doc_type = item.get("doc_type")
            if not content or not str(content).strip() or not doc_type:
                continue

            doc_id = item.get("doc_id") or f"{doc_type}_{uuid.uuid4().hex[:12]}"
            meta: Dict[str, Any] = {"doc_type": doc_type}
            for k, v in (item.get("metadata") or {}).items():
                meta[k] = v if isinstance(v, (str, int, float, bool)) else str(v)

            ids.append(doc_id)
            docs.append(content)
            metas.append(meta)

        if ids:
            self._collection.upsert(ids=ids, documents=docs, metadatas=metas)
        return ids

    # ----- read ------------------------------------------------------------

    def query(
        self,
        question: str,
        k: int = 5,
        doc_type: Optional[DocType] = None,
    ) -> List[RetrievedDoc]:
        """
        Return the top-K most similar documents to `question`.

        Parameters
        ----------
        question : str
            Natural-language question or any query text.
        k : int
            How many results to return.
        doc_type : str, optional
            If set, restrict to one type (e.g. 'qsql' for past examples only).
        """
        if not question or not question.strip():
            return []

        available = self.count(doc_type=doc_type)
        if available == 0:
            return []
        n = min(k, available)

        where = {"doc_type": doc_type} if doc_type else None

        results = self._collection.query(
            query_texts=[question],
            n_results=n,
            where=where,
        )

        ids = results.get("ids", [[]])[0]
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        dists = results.get("distances", [[]])[0]

        out: List[RetrievedDoc] = []
        for doc_id, content, meta, dist in zip(ids, docs, metas, dists):
            out.append(RetrievedDoc(
                id=doc_id,
                content=content,
                doc_type=(meta or {}).get("doc_type", "schema"),
                metadata=meta or {},
                distance=float(dist),
            ))
        return out

    def query_with_filter(
        self,
        question: str,
        k: int,
        where: Dict[str, Any],
    ) -> List[RetrievedDoc]:
        """
        Like query() but lets the caller pass a custom ChromaDB `where` clause.

        Used by the retriever to filter by subtype (table vs foreign_key)
        at the database level, which is necessary because doc_type alone
        isn't fine-grained enough for our retrieval needs.

        Parameters
        ----------
        question : str
            Natural-language question.
        k : int
            How many results to return.
        where : dict
            ChromaDB-style filter, e.g.
            {"$and": [{"doc_type": "schema"}, {"subtype": "table"}]}
        """
        if not question or not question.strip():
            return []

        # Count matching docs first so we don't ask for more than exist.
        try:
            matching = self._collection.get(where=where)
            available = len(matching.get("ids", []))
        except Exception:
            available = 0

        if available == 0:
            return []
        n = min(k, available)

        results = self._collection.query(
            query_texts=[question],
            n_results=n,
            where=where,
        )

        ids = results.get("ids", [[]])[0]
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        dists = results.get("distances", [[]])[0]

        out: List[RetrievedDoc] = []
        for doc_id, content, meta, dist in zip(ids, docs, metas, dists):
            out.append(RetrievedDoc(
                id=doc_id,
                content=content,
                doc_type=(meta or {}).get("doc_type", "schema"),
                metadata=meta or {},
                distance=float(dist),
            ))
        return out

    # ----- admin -----------------------------------------------------------

    def count(self, doc_type: Optional[DocType] = None) -> int:
        """How many documents in this collection."""
        if doc_type:
            res = self._collection.get(where={"doc_type": doc_type})
            return len(res.get("ids", []))
        return self._collection.count()

    def reset(self) -> None:
        """Wipe this collection clean."""
        self._client.delete_collection(self.collection_name)
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self._embed_fn,
            metadata={"hnsw:space": "cosine"},
        )

    def delete_by_id(self, doc_id: str) -> None:
        """Remove one document."""
        self._collection.delete(ids=[doc_id])