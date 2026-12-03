import os
import sqlite3
from pathlib import Path

import pytest

from telco_da.db import build_mysql, run_sql_files
from telco_da.segments import segment_table


def test_sql_executes_and_matches_python(customers):
    conn = sqlite3.connect(":memory:")
    customers.to_sql("dwd_customers", conn, index=False)
    result = run_sql_files(conn, Path("sql"))
    kpi = result["01_kpi_overview"].iloc[0]
    assert kpi.customers == len(customers)
    assert abs(kpi.churn_rate - customers.churn_flag.mean()) < 1e-12
    python = segment_table(customers)
    sql = result["02_segment_churn"]
    merged = python.merge(sql, on=["dimension", "segment"], suffixes=("_python", "_sql"))
    assert len(merged) == len(python)
    assert (merged.customers_python == merged.customers_sql).all()
    assert (merged.churned_python == merged.churned_sql).all()
    assert (abs(merged.churn_rate_python - merged.churn_rate_sql) < 1e-12).all()
    assert (abs(merged.churned_mrr_python - merged.churned_mrr_sql) < 1e-12).all()
    conn.close()


@pytest.mark.mysql
def test_mysql_parity_optional(customers):
    if not all(os.getenv(key) for key in ("MYSQL_HOST", "MYSQL_USER", "MYSQL_DATABASE")):
        pytest.skip("未配置 MYSQL_HOST、MYSQL_USER、MYSQL_DATABASE")
    mysql = build_mysql(customers)
    sqlite = sqlite3.connect(":memory:")
    customers.to_sql("dwd_customers", sqlite, index=False)
    try:
        mysql_kpi = run_sql_files(mysql, Path("sql"))["01_kpi_overview"].iloc[0]
        sqlite_kpi = run_sql_files(sqlite, Path("sql"))["01_kpi_overview"].iloc[0]
        assert mysql_kpi.customers == sqlite_kpi.customers
        assert abs(mysql_kpi.churn_rate - sqlite_kpi.churn_rate) < 1e-12
    finally:
        mysql.close()
        sqlite.close()
