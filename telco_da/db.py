import os
import sqlite3
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv


def build_sqlite(df: pd.DataFrame, path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    df.to_sql("dwd_customers", conn, if_exists="replace", index=False)
    return conn


def build_mysql(df: pd.DataFrame):
    import pymysql

    load_dotenv()
    conn = pymysql.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "telco"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "telco_analysis"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )
    definitions = []
    for name, dtype in df.dtypes.items():
        sql_type = "DOUBLE" if pd.api.types.is_numeric_dtype(dtype) else "VARCHAR(255)"
        definitions.append(f"`{name}` {sql_type}")
    with conn.cursor() as cursor:
        cursor.execute("DROP TABLE IF EXISTS dwd_customers")
        cursor.execute(f"CREATE TABLE dwd_customers ({', '.join(definitions)})")
        columns = ", ".join(f"`{name}`" for name in df.columns)
        placeholders = ", ".join(["%s"] * len(df.columns))
        cursor.executemany(
            f"INSERT INTO dwd_customers ({columns}) VALUES ({placeholders})",
            [
                tuple(None if pd.isna(value) else value for value in row)
                for row in df.itertuples(index=False, name=None)
            ],
        )
    conn.commit()
    return conn


def run_sql_files(conn, sql_dir: Path) -> dict[str, pd.DataFrame]:
    results = {}
    for path in sorted(sql_dir.glob("*.sql")):
        results[path.stem] = pd.read_sql_query(path.read_text(encoding="utf-8-sig"), conn)
    return results
