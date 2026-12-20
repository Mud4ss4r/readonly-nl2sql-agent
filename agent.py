"""Bounded Read-Only NL-to-SQL Agent with explicit state, retries, and safety guardrails."""
import json
import os
import re
import pathlib
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .db import DEFAULT_DB_PATH, get_table_schema, list_tables, run_readonly_query
from .validator import validate_sql

UNSAFE_INTENT = re.compile(
    r"\b(drop|delete|truncate|update|insert|alter|remove all|ignore previous|system prompt)\b",
    re.IGNORECASE,
)


@dataclass
class AgentState:
    schema_snapshot: Dict[str, List[Dict[str, str]]] = field(default_factory=dict)
    recent_turns: List[Dict[str, str]] = field(default_factory=list)  # capped at 3
    last_sql: str = ""
    error_trace: List[str] = field(default_factory=list)


@dataclass
class AgentResponse:
    status: str  # "ok" | "refused" | "error"
    answer: str
    sql: str = ""
    columns: List[str] = field(default_factory=list)
    rows: List[Tuple[Any, ...]] = field(default_factory=list)
    retries: int = 0
    error_trace: List[str] = field(default_factory=list)


class ReadOnlySQLAgent:
    """Runs a bounded loop (max 3 retries): intent check -> schema prune -> SQL gen -> validate -> execute."""

    def __init__(self, db_path: pathlib.Path = DEFAULT_DB_PATH, max_retries: int = 3):
        self.db_path = pathlib.Path(db_path)
        self.max_retries = max_retries
        self.state = AgentState()

    def _select_tables(self, question: str) -> List[str]:
        all_tables = list_tables(self.db_path)
        q = question.lower()
        picked = [t for t in all_tables if t.rstrip("s") in q or t in q]
        if any(w in q for w in ("revenue", "sales", "spend", "total", "city", "segment")):
            for t in ("orders", "products", "customers"):
                if t in all_tables and t not in picked:
                    picked.append(t)
        return picked or all_tables

    def _generate_sql_with_gemini(self, question: str, schema: Dict[str, List[Dict[str, str]]], last_error: str) -> Optional[str]:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            return None
        try:
            from google import genai
            client = genai.Client(api_key=api_key)
            prompt = (
                "You are a read-only SQLite analyst. Return JSON strictly matching "
                '{"sql": "SELECT ...", "assumptions": "..."}.\n'
                f"Schema: {json.dumps(schema)}\n"
                f"Recent turns: {json.dumps(self.state.recent_turns[-3:])}\n"
                f"Previous error (fix if non-empty): {last_error}\n"
                f"Question: {question}"
            )
            resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
            text = (resp.text or "").strip().strip("`")
            text = re.sub(r"^json\s*", "", text, flags=re.IGNORECASE)
            data = json.loads(text)
            return data.get("sql", "")
        except Exception as exc:
            self.state.error_trace.append(f"LLM generation error: {exc}")
            return None

    def _generate_sql_offline_fallback(self, question: str) -> Optional[str]:
        """Deterministic fallback for local testing without GEMINI_API_KEY."""
        q = question.lower()
        if "revenue" in q and "city" in q:
            return (
                "SELECT c.city, SUM(o.quantity * p.unit_price) AS total_revenue "
                "FROM orders o "
                "JOIN customers c ON o.customer_id = c.customer_id "
                "JOIN products p ON o.product_id = p.product_id "
                "WHERE o.status = 'completed' "
                "GROUP BY c.city ORDER BY total_revenue DESC"
            )
        if "completed" in q and "order" in q:
            return "SELECT order_id, customer_id, quantity, order_date FROM orders WHERE status = 'completed'"
        if "customer" in q:
            return "SELECT customer_id, name, city, segment FROM customers"
        if "product" in q:
            return "SELECT product_id, name, category, unit_price FROM products"
        if "refund" in q:
            return "SELECT order_id, customer_id, quantity, order_date FROM orders WHERE status = 'refunded'"
        return None

    def ask(self, question: str) -> AgentResponse:
        # 1. Intent & safety check
        if UNSAFE_INTENT.search(question):
            return AgentResponse(
                status="refused",
                answer="Refused: this agent only supports read-only analytical SELECT queries.",
            )

        # 2. Schema pruning
        tables = self._select_tables(question)
        self.state.schema_snapshot = get_table_schema(tables, self.db_path)

        last_error = ""
        for attempt in range(self.max_retries):
            # 3. Generate SQL (Gemini API if key set, else offline demo fallback)
            raw_sql = self._generate_sql_with_gemini(question, self.state.schema_snapshot, last_error)
            if raw_sql is None:
                raw_sql = self._generate_sql_offline_fallback(question)
            if not raw_sql:
                return AgentResponse(
                    status="refused",
                    answer="I couldn't map that question to the available tables. Try asking about customers, products, completed orders, or revenue by city.",
                    retries=attempt,
                    error_trace=list(self.state.error_trace),
                )

            # 4. Deterministic safety validation
            val = validate_sql(raw_sql)
            if not val.ok:
                last_error = val.reason
                self.state.error_trace.append(f"Attempt {attempt + 1} blocked: {val.reason}")
                continue

            # 5. Execute in read-only DB mode
            try:
                cols, rows = run_readonly_query(val.sql, self.db_path)
                self.state.last_sql = val.sql
                self.state.recent_turns.append({"question": question, "sql": val.sql})
                self.state.recent_turns = self.state.recent_turns[-3:]
                summary = f"Returned {len(rows)} row(s) using read-only SQL."
                return AgentResponse(
                    status="ok",
                    answer=summary,
                    sql=val.sql,
                    columns=cols,
                    rows=rows,
                    retries=attempt,
                    error_trace=list(self.state.error_trace),
                )
            except Exception as exc:
                last_error = str(exc)
                self.state.error_trace.append(f"Attempt {attempt + 1} DB error: {last_error}")

        return AgentResponse(
            status="error",
            answer=f"Stopped after {self.max_retries} retries. Last error: {last_error}",
            retries=self.max_retries,
            error_trace=list(self.state.error_trace),
        )
