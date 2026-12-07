import sqlite3
from pathlib import Path

import pandas as pd


def build_sqlite(df: pd.DataFrame, path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    df.to_sql("customers", conn, if_exists="replace", index=False)
    return conn


def run_sql_files(conn: sqlite3.Connection, sql_dir: Path) -> dict[str, pd.DataFrame]:
    return {
        path.stem: pd.read_sql_query(path.read_text(encoding="utf-8-sig"), conn)
        for path in sorted(sql_dir.glob("*.sql"))
    }
