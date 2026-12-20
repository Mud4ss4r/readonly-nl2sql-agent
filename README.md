# Read-Only NL-to-SQL Safety Agent

A minimal, auditable Python agent that lets non-technical users query a SQLite database safely—without write access or blind trust in LLM prompts.

## Architecture
- **Bounded planner loop (`src/agent.py`):** Intent/safety check → schema pruning (only relevant tables) → SQL generation → deterministic validation → read-only execution (capped at 3 retries).
- **Three narrow tools:**
  1. `get_table_schema(table_names)` — returns column metadata for requested tables only.
  2. `validate_sql(raw_sql)` — blocks mutating keywords, multi-statement chaining (`;`), and SQL comments; auto-attaches `LIMIT 50`.
  3. `run_readonly_query(sql)` — runs against SQLite in strict `mode=ro` URI mode with timeout.
- **Explicit state:** Tracks `schema_snapshot`, last 3 resolved turns (`recent_turns`), `last_sql`, and exact `error_trace` outside the prompt.
- **Evaluation harness (`evals/test_evals.py`):** Regression tests covering destructive keywords, prompt injection, multi-statement chaining, multi-table revenue joins, and state capping.

## Quickstart
```bash
pip install -r requirements.txt
pytest -v
streamlit run app.py
```

By default, the agent runs in **offline demo mode** (no API key needed) for testing and evaluation. Set `GEMINI_API_KEY` in your environment to switch to live Gemini SQL generation (`gemini-2.5-flash`).
