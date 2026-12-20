"""Deterministic SQL safety guardrails — never rely on prompts alone."""
import re
from dataclasses import dataclass

FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|PRAGMA|VACUUM|REINDEX)\b",
    re.IGNORECASE,
)


@dataclass
class ValidationResult:
    ok: bool
    sql: str = ""
    reason: str = ""


def validate_sql(raw_sql: str, default_limit: int = 50) -> ValidationResult:
    """Tool 2: Enforce single-statement SELECT-only queries and attach a row limit."""
    if not raw_sql or not raw_sql.strip():
        return ValidationResult(ok=False, reason="Empty SQL query.")

    cleaned = raw_sql.strip()
    # Strip trailing semicolon only; reject any internal semicolon (multi-statement chaining)
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if ";" in cleaned:
        return ValidationResult(ok=False, reason="Multi-statement queries are blocked.")

    # Reject SQL comments used in common injection payloads
    if "--" in cleaned or "/*" in cleaned or "*/" in cleaned:
        return ValidationResult(ok=False, reason="SQL comments are blocked for safety.")

    if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        return ValidationResult(ok=False, reason="Only SELECT queries are allowed.")

    match = FORBIDDEN_KEYWORDS.search(cleaned)
    if match:
        return ValidationResult(ok=False, reason=f"Forbidden keyword blocked: {match.group(1).upper()}.")

    if not re.search(r"\bLIMIT\s+\d+\b", cleaned, re.IGNORECASE):
        cleaned = f"{cleaned} LIMIT {default_limit}"

    return ValidationResult(ok=True, sql=cleaned)
