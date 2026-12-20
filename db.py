"""Sample SQLite database and read-only query helpers."""
import pathlib
import sqlite3
from typing import Dict, List, Tuple, Any

DEFAULT_DB_PATH = pathlib.Path(__file__).resolve().parent.parent / "sample_sales.db"


def init_sample_db(db_path: pathlib.Path = DEFAULT_DB_PATH) -> pathlib.Path:
    """Create a small deterministic retail database if it does not exist."""
    db_path = pathlib.Path(db_path)
    if db_path.exists():
        return db_path
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.executescript("""
        CREATE TABLE customers (
            customer_id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            city TEXT NOT NULL,
            segment TEXT NOT NULL
        );
        CREATE TABLE products (
            product_id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            unit_price REAL NOT NULL
        );
        CREATE TABLE orders (
            order_id INTEGER PRIMARY KEY,
            customer_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            order_date TEXT NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
            FOREIGN KEY (product_id) REFERENCES products(product_id)
        );

        INSERT INTO customers VALUES
            (1, 'Aarav Mehta', 'Mumbai', 'Enterprise'),
            (2, 'Neha Sharma', 'Pune', 'SMB'),
            (3, 'Rohan Verma', 'Mumbai', 'SMB'),
            (4, 'Priya Nair', 'Bengaluru', 'Enterprise');

        INSERT INTO products VALUES
            (10, 'Cloud Analytics Seat', 'SaaS', 4500.0),
            (11, 'Data Pipeline Connector', 'SaaS', 2200.0),
            (12, 'Onboarding Workshop', 'Services', 12000.0);

        INSERT INTO orders VALUES
            (100, 1, 10, 5, '2026-10-12', 'completed'),
            (101, 2, 11, 3, '2026-10-20', 'completed'),
            (102, 3, 12, 1, '2026-11-05', 'completed'),
            (103, 4, 10, 8, '2026-11-18', 'completed'),
            (104, 1, 11, 2, '2026-12-01', 'refunded');
    """)
    conn.commit()
    conn.close()
    return db_path


def list_tables(db_path: pathlib.Path = DEFAULT_DB_PATH) -> List[str]:
    init_sample_db(db_path)
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        return [r[0] for r in rows]
    finally:
        conn.close()


def get_table_schema(table_names: List[str], db_path: pathlib.Path = DEFAULT_DB_PATH) -> Dict[str, List[Dict[str, str]]]:
    """Tool 1: Return column metadata for only the requested tables (schema pruning)."""
    init_sample_db(db_path)
    allowed = set(list_tables(db_path))
    schema: Dict[str, List[Dict[str, str]]] = {}
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        for name in table_names:
            if name not in allowed:
                continue
            cols = conn.execute(f"PRAGMA table_info({name})").fetchall()
            schema[name] = [{"name": c[1], "type": c[2]} for c in cols]
        return schema
    finally:
        conn.close()


def run_readonly_query(sql: str, db_path: pathlib.Path = DEFAULT_DB_PATH, timeout_s: float = 3.0) -> Tuple[List[str], List[Tuple[Any, ...]]]:
    """Tool 3: Execute a validated query in strict SQLite read-only URI mode."""
    init_sample_db(db_path)
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=timeout_s)
    try:
        cur = conn.execute(sql)
        headers = [d[0] for d in cur.description] if cur.description else []
        rows = cur.fetchall()
        return headers, rows
    finally:
        conn.close()
