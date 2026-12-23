import sqlite3
from pathlib import Path

import pandas as pd


def build_sqlite(df: pd.DataFrame, path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    try:
        df.to_sql("customers", conn, index=False)
        conn.execute("CREATE INDEX idx_customers_training_contract_tenure ON customers(is_training, Contract, tenure_segment)")
        conn.commit()
    except Exception:
        conn.close()
        raise
    return conn


def run_sql_files(conn: sqlite3.Connection, sql_dir: Path) -> dict[str, pd.DataFrame]:
    return {
        path.stem: pd.read_sql_query(path.read_text(encoding="utf-8-sig"), conn)
        for path in sorted(sql_dir.glob("*.sql"))
    }
