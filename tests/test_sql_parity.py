import sqlite3
from pathlib import Path

from telco_da.db import run_sql_files


def test_seven_sql_queries_run_directly_on_customers_table(customers):
    conn = sqlite3.connect(":memory:")
    customers["is_training"] = [1, 1, 0, 0]
    customers.to_sql("customers", conn, index=False)
    results = run_sql_files(conn, Path("sql"))
    assert list(results) == [
        "01_kpi_overview", "02_segment_churn", "03_cross_contract_tenure",
        "04_service_bundle", "05_tenure_curve", "06_pareto_exposure", "07_value_risk_matrix",
    ]
    assert results["01_kpi_overview"].iloc[0].customers == len(customers)
    assert set(results["07_value_risk_matrix"].quadrant).issubset(
        {"高价值高风险", "高价值低风险", "低价值高风险", "低价值低风险"}
    )
    conn.close()

