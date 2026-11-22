"""Generic SQL query execution tool with dependency injection."""

from typing import Any, Dict, List, Optional, Tuple, Type, cast
import re
import uuid
from vanna.core.tool import Tool, ToolContext, ToolResult
from vanna.components import (
    UiComponent,
    DataFrameComponent,
    NotificationComponent,
    ComponentType,
    SimpleTextComponent,
)
from vanna.capabilities.sql_runner import SqlRunner, RunSqlToolArgs
from vanna.capabilities.file_system import FileSystem
from vanna.integrations.local import LocalFileSystem
from vanna.core.permissions import check_sql_allowed

# ─── RAG layer ────────────────────────────────────────────────────────────────
from vanna.core.rag import session as rag_session
from vanna.core.rag.indexer import index_qsql_pair
# ──────────────────────────────────────────────────────────────────────────────


# =============================================================================
# Helpers for EXPLAIN-based pre-validation (Step "Retry + EXPLAIN")
# =============================================================================

def _strip_sql_comments(sql: str) -> str:
    """Remove /* ... */ and -- comments to find the leading keyword reliably."""
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    sql = re.sub(r"--[^\n]*", " ", sql)
    return sql.strip()


def _is_select(sql: str) -> bool:
    """Check whether the (cleaned) SQL is a SELECT or WITH ... SELECT."""
    cleaned = _strip_sql_comments(sql).upper().lstrip()
    return cleaned.startswith("SELECT") or cleaned.startswith("WITH")


def _categorize_pg_error(err: str) -> str:
    """
    Best-effort categorization of a Postgres error message into a
    short human hint the LLM can act on.
    """
    err_lower = err.lower()
    if "does not exist" in err_lower and "relation" in err_lower:
        return "TABLE_NOT_FOUND"
    if "does not exist" in err_lower and "column" in err_lower:
        return "COLUMN_NOT_FOUND"
    if "syntax error" in err_lower:
        return "SYNTAX_ERROR"
    if "ambiguous" in err_lower:
        return "AMBIGUOUS_REFERENCE"
    if "type" in err_lower and ("cast" in err_lower or "mismatch" in err_lower):
        return "TYPE_MISMATCH"
    if "group by" in err_lower:
        return "GROUP_BY_ISSUE"
    return "OTHER"


def _build_correction_hint(failed_sql: str, error_msg: str) -> str:
    """
    Construct a structured, actionable error message the LLM can use
    to correct its SQL on the next retry.
    """
    category = _categorize_pg_error(error_msg)
    known_tables = rag_session.get_known_tables()
    tables_line = ", ".join(known_tables) if known_tables else "(unknown)"

    hint_by_category = {
        "TABLE_NOT_FOUND":
            "A table you referenced does not exist. "
            "Check spelling and case. Table names are case-sensitive in this database.",
        "COLUMN_NOT_FOUND":
            "A column you referenced does not exist on the table you used. "
            "Use only columns listed in the schema you were given.",
        "SYNTAX_ERROR":
            "There is a SQL syntax problem (parentheses, commas, quotes, or a misplaced keyword).",
        "AMBIGUOUS_REFERENCE":
            "A column name appears in multiple tables. Qualify it with the table alias (e.g. c.customer_id).",
        "TYPE_MISMATCH":
            "A type or cast is wrong. Use CAST(... AS ...) or pick a compatible operator.",
        "GROUP_BY_ISSUE":
            "Every non-aggregated column in the SELECT must appear in GROUP BY.",
        "OTHER":
            "Re-read the schema carefully and check the failing SQL line by line.",
    }
    hint = hint_by_category.get(category, hint_by_category["OTHER"])

    return (
        f"SQL VALIDATION FAILED.\n"
        f"Error category: {category}\n"
        f"Postgres error: {error_msg.strip()}\n\n"
        f"Failed SQL:\n{failed_sql}\n\n"
        f"Hint: {hint}\n"
        f"Available tables in this database: {tables_line}\n\n"
        f"INSTRUCTIONS: produce a CORRECTED SQL query using ONLY the tables above "
        f"and the columns visible in the schema. Do not repeat the same mistake."
    )


# =============================================================================
# RunSqlTool
# =============================================================================

class RunSqlTool(Tool[RunSqlToolArgs]):
    """Tool that executes SQL queries using an injected SqlRunner implementation."""

    def __init__(
        self,
        sql_runner: SqlRunner,
        file_system: Optional[FileSystem] = None,
        custom_tool_name: Optional[str] = None,
        custom_tool_description: Optional[str] = None,
    ):
        self.sql_runner = sql_runner
        self.file_system = file_system or LocalFileSystem()
        self._custom_name = custom_tool_name
        self._custom_description = custom_tool_description

    @property
    def name(self) -> str:
        return self._custom_name if self._custom_name else "run_sql"

    @property
    def description(self) -> str:
        return (
            self._custom_description
            if self._custom_description
            else "Execute SQL queries against the configured database"
        )

    def get_args_schema(self) -> Type[RunSqlToolArgs]:
        return RunSqlToolArgs

    async def _validate_with_explain(
        self,
        sql: str,
        context: ToolContext,
    ) -> Tuple[bool, Optional[str]]:
        """
        Run an EXPLAIN against the SQL to validate syntax + references
        without touching any data. Returns (ok, error_message).
        """
        explain_sql = "EXPLAIN " + sql.strip().rstrip(";")
        try:
            # Reuse the injected SqlRunner — it knows how to talk to Postgres.
            explain_args = RunSqlToolArgs(sql=explain_sql)
            await self.sql_runner.run_sql(explain_args, context)
            return True, None
        except Exception as e:
            return False, str(e)

    async def execute(self, context: ToolContext, args: RunSqlToolArgs) -> ToolResult:
        """Execute a SQL query using the injected SqlRunner."""
        try:
            # ── Step 1d: Permission guard ────────────────────────────────────
            user = getattr(context, "user", None)
            groups = getattr(user, "group_memberships", None) or []
            role = "admin" if "admin" in groups else "user"

            check = check_sql_allowed(args.sql, role=role)
            if not check.allowed:
                return ToolResult(
                    success=False,
                    result_for_llm=check.reason,
                    ui_component=UiComponent(
                        rich_component=NotificationComponent(
                            type=ComponentType.NOTIFICATION,
                            level="error",
                            message=check.reason,
                        ),
                        simple_component=SimpleTextComponent(text=check.reason),
                    ),
                    error=check.reason,
                    metadata={
                        "error_type": "permission_denied",
                        "blocked_keyword": check.blocked_keyword,
                        "attempted_sql": args.sql,
                        "user_role": role,
                    },
                )

            # ── Step "Retry + EXPLAIN": pre-validate SELECT statements ───────
            # Only SELECT is validated with EXPLAIN. Mutations (INSERT/UPDATE/
            # DELETE — admin-only thanks to Step 1d) go straight through.
            if _is_select(args.sql):
                ok, err = await self._validate_with_explain(args.sql, context)
                if not ok:
                    hint = _build_correction_hint(args.sql, err or "Unknown error")
                    print(f"[Retry] EXPLAIN failed — feeding hint back to LLM. Category={_categorize_pg_error(err or '')}")
                    return ToolResult(
                        success=False,
                        # result_for_llm is what the LLM actually sees as
                        # tool output — this is what triggers self-correction.
                        result_for_llm=hint,
                        ui_component=UiComponent(
                            rich_component=NotificationComponent(
                                type=ComponentType.NOTIFICATION,
                                level="warning",
                                message="SQL validation failed — retrying with correction...",
                            ),
                            simple_component=SimpleTextComponent(text="Validating SQL..."),
                        ),
                        error=err,
                        metadata={
                            "error_type": "sql_validation_failed",
                            "error_category": _categorize_pg_error(err or ""),
                            "failed_sql": args.sql,
                        },
                    )

            # ── Real execution ───────────────────────────────────────────────
            df = await self.sql_runner.run_sql(args, context)
            query_type = args.sql.strip().upper().split()[0]

            if query_type == "SELECT":
                if df.empty:
                    result = "Query executed successfully. No rows returned."
                    ui_component = UiComponent(
                        rich_component=DataFrameComponent(
                            rows=[],
                            columns=[],
                            title="Query Results",
                            description="No rows returned",
                        ),
                        simple_component=SimpleTextComponent(text=result),
                    )
                    metadata = {
                        "row_count": 0,
                        "columns": [],
                        "query_type": query_type,
                        "results": [],
                    }
                else:
                    results_data = df.to_dict("records")
                    columns = df.columns.tolist()
                    row_count = len(df)

                    file_id = str(uuid.uuid4())[:8]
                    filename = f"query_results_{file_id}.csv"
                    csv_content = df.to_csv(index=False)
                    await self.file_system.write_file(
                        filename, csv_content, context, overwrite=True
                    )

                    results_preview = csv_content
                    if len(results_preview) > 1000:
                        results_preview = (
                            results_preview[:1000]
                            + "\n(Results truncated to 1000 characters. FOR LARGE RESULTS YOU DO NOT NEED TO SUMMARIZE THESE RESULTS OR PROVIDE OBSERVATIONS. THE NEXT STEP SHOULD BE A VISUALIZE_DATA CALL)"
                        )

                    result = f"{results_preview}\n\nResults saved to file: {filename}\n\n**IMPORTANT: FOR VISUALIZE_DATA USE FILENAME: {filename}**"

                    dataframe_component = DataFrameComponent.from_records(
                        records=cast(List[Dict[str, Any]], results_data),
                        title="Query Results",
                        description=f"SQL query returned {row_count} rows with {len(columns)} columns",
                    )

                    ui_component = UiComponent(
                        rich_component=dataframe_component,
                        simple_component=SimpleTextComponent(text=result),
                    )

                    metadata = {
                        "row_count": row_count,
                        "columns": columns,
                        "query_type": query_type,
                        "results": results_data,
                        "output_file": filename,
                    }

                    user_id = getattr(user, "id", None) or "anonymous"
                    question = rag_session.get_last_question(user_id)

                    # Step 2e: Auto-save Q→SQL pair
                    try:
                        store = rag_session.get_store()
                        if store is not None and question:
                            doc_id = index_qsql_pair(
                                question=question,
                                sql=args.sql,
                                store=store,
                            )
                            metadata["rag_saved"] = True
                            metadata["rag_doc_id"] = doc_id
                            print(f"[RAG] Saved Q→SQL example ({doc_id}) for user '{user_id}': {question[:60]}")
                    except Exception as rag_err:
                        print(f"[RAG] Auto-save skipped: {rag_err}")
                        metadata["rag_saved"] = False

                    # Step 3b: Capture last result for /api/last-result
                    try:
                        rag_session.set_last_result(
                            user_id=user_id,
                            question=question or "",
                            sql=args.sql,
                            columns=columns,
                            rows=results_data[:5000],
                        )
                        print(f"[Results] Captured {min(row_count, 5000)} rows for user '{user_id}'")
                    except Exception as cap_err:
                        print(f"[Results] Capture skipped: {cap_err}")

            else:
                rows_affected = len(df) if not df.empty else 0
                result = (
                    f"Query executed successfully. {rows_affected} row(s) affected."
                )

                metadata = {"rows_affected": rows_affected, "query_type": query_type}
                ui_component = UiComponent(
                    rich_component=NotificationComponent(
                        type=ComponentType.NOTIFICATION, level="success", message=result
                    ),
                    simple_component=SimpleTextComponent(text=result),
                )

            return ToolResult(
                success=True,
                result_for_llm=result,
                ui_component=ui_component,
                metadata=metadata,
            )

        except Exception as e:
            # Real execution failed (network, permissions at DB level, etc.)
            # Build a similar hint so the LLM can still retry.
            hint = _build_correction_hint(args.sql, str(e))
            print(f"[Retry] Execution failed — feeding hint back to LLM. {str(e)[:120]}")
            return ToolResult(
                success=False,
                result_for_llm=hint,
                ui_component=UiComponent(
                    rich_component=NotificationComponent(
                        type=ComponentType.NOTIFICATION,
                        level="error",
                        message=f"Query failed: {str(e)[:120]}",
                    ),
                    simple_component=SimpleTextComponent(text=f"Query failed: {str(e)[:120]}"),
                ),
                error=str(e),
                metadata={"error_type": "sql_error", "failed_sql": args.sql},
            )