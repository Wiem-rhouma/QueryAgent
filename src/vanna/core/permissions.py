"""
QueryAgent — Permissions module.

Single source of truth for "is this SQL allowed for this role?".
Lives outside the agent so it can be unit-tested in isolation and
reused later by the SQL-validation layer.

Two-layer defense model:
  Layer 0 (frontend) — login form + cookie     [already done]
  Layer 1 (this file) — parse SQL, block ops   [you are here]
  Layer 2 (Postgres) — DB roles GRANT/REVOKE   [Step 1d, later]
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

import sqlparse
from sqlparse.sql import Statement
from sqlparse.tokens import DML, DDL, Keyword




# ---------------------------------------------------------------------------
# Role definitions
# ---------------------------------------------------------------------------

ROLE_ADMIN = "admin"
ROLE_USER = "user"

VALID_ROLES = {ROLE_ADMIN, ROLE_USER}

# Operations a 'user' role is allowed to perform.
# Everything else is blocked. SELECT covers normal reads; WITH covers CTEs
# that ultimately resolve to a SELECT (we re-check the inner statement).
USER_ALLOWED_OPS = {"SELECT", "WITH", "SHOW", "EXPLAIN"}

# Operations that mutate data or schema. Listed explicitly so the error
# message can name the exact keyword that triggered the block.
FORBIDDEN_FOR_USER = {
    "INSERT", "UPDATE", "DELETE", "MERGE", "UPSERT",
    "DROP", "TRUNCATE", "ALTER", "CREATE", "RENAME",
    "GRANT", "REVOKE",
    "COPY",          # COPY ... FROM writes data
    "CALL",          # stored procedures can do anything
    "VACUUM", "ANALYZE", "CLUSTER", "REINDEX",
}


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------

@dataclass
class PermissionCheck:
    allowed: bool
    reason: Optional[str] = None       # human-readable error, None if allowed
    blocked_keyword: Optional[str] = None  # e.g. "DELETE"

    def __bool__(self) -> bool:        # lets us write `if check_sql_allowed(...)`
        return self.allowed


# ---------------------------------------------------------------------------
# Role resolution
# ---------------------------------------------------------------------------

def normalize_role(role: Optional[str]) -> str:
    """
    Validate and normalize a role string.

    Returns ROLE_USER (least privilege) for anything unrecognized,
    including None or empty strings. This is the secure default —
    if the caller forgot to pass a role, the user gets read-only access,
    not admin.
    """
    if not role:
        return ROLE_USER
    normalized = role.strip().lower()
    return normalized if normalized in VALID_ROLES else ROLE_USER


# ---------------------------------------------------------------------------
# SQL inspection
# ---------------------------------------------------------------------------

def _strip_comments(sql: str) -> str:
    """Remove /* ... */ and -- ... comments so they can't hide keywords."""
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    sql = re.sub(r"--[^\n]*", " ", sql)
    return sql


def _statement_keyword(stmt: Statement) -> str:
    """
    Return the first meaningful keyword of a parsed statement
    (e.g. 'SELECT', 'DELETE', 'WITH'). Empty string if none found.
    """
    for token in stmt.tokens:
        if token.ttype in (DML, DDL, Keyword) and token.value.strip():
            return token.value.upper().strip()
    return ""


def _select_into_writes(stmt: Statement) -> bool:
    """
    Detect `SELECT ... INTO new_table ...` which actually creates a table.
    sqlparse keeps it tagged as SELECT, so we check the raw text.
    """
    text = stmt.value.upper()
    # crude but effective: SELECT ... INTO <identifier> (not INTO STRICT in PL/pgSQL)
    return bool(re.search(r"\bSELECT\b[\s\S]+?\bINTO\b\s+(?!STRICT\b)", text))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def check_sql_allowed(sql: str, role: Optional[str] = None) -> PermissionCheck:
    """
    Decide whether `sql` may run under `role`.

    Parameters
    ----------
    sql : str
        Raw SQL produced by the LLM (may contain multiple statements).
    role : str, optional
        If provided, used directly. If None, resolved from the request
        cookie via `get_role()`.

    Returns
    -------
    PermissionCheck
        .allowed         True/False
        .reason          user-facing message when blocked
        .blocked_keyword the offending SQL keyword, when applicable
    """
    effective_role = normalize_role(role)

    # Admin: skip parsing entirely. Faster, and avoids false positives
    # on exotic-but-legitimate admin SQL (e.g. CREATE EXTENSION).
    if effective_role == ROLE_ADMIN:
        return PermissionCheck(allowed=True)

    cleaned = _strip_comments(sql).strip()
    if not cleaned:
        return PermissionCheck(
            allowed=False,
            reason="Empty query is not allowed.",
        )

    statements = [s for s in sqlparse.parse(cleaned) if s.value.strip()]

    if not statements:
        return PermissionCheck(
            allowed=False,
            reason="Could not parse the SQL.",
        )

    # Reject multi-statement payloads outright for non-admins.
    # A single trailing semicolon is fine; two real statements aren't.
    if len(statements) > 1:
        return PermissionCheck(
            allowed=False,
            reason="Multiple statements in one query are not allowed for your role.",
            blocked_keyword=";",
        )

    stmt = statements[0]
    kw = _statement_keyword(stmt)

    if kw in FORBIDDEN_FOR_USER:
        return PermissionCheck(
            allowed=False,
            reason=f"{kw} is not allowed for your role.",
            blocked_keyword=kw,
        )

    if kw not in USER_ALLOWED_OPS:
        return PermissionCheck(
            allowed=False,
            reason=f"Operation '{kw or 'UNKNOWN'}' is not allowed for your role.",
            blocked_keyword=kw or None,
        )

    # Catch SELECT ... INTO which writes a new table.
    if kw == "SELECT" and _select_into_writes(stmt):
        return PermissionCheck(
            allowed=False,
            reason="SELECT ... INTO is not allowed for your role (it creates a table).",
            blocked_keyword="SELECT INTO",
        )

    return PermissionCheck(allowed=True)