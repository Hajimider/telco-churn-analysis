import sqlite3
from pathlib import Path

import pandas as pd

from telco_da.db import run_sql_files
from telco_da.segments import classify_value_risk


def test_seven_sql_queries_run_directly_on_customers_table(customers):
    conn = sqlite3.connect(":memory:")
    try:
        customers.to_sql("customers", conn, index=False)
        results = run_sql_files(conn, Path("sql"))
        assert len(results) == 7
        frame = customers
        kpi = results["01_kpi_overview"].iloc[0]
        assert kpi.customers == len(frame)
        assert kpi.churned == frame.churn_flag.sum()
        assert abs(kpi.churn_rate - frame.churn_flag.mean()) < 1e-12

        expected_segments = (
            frame.groupby(["Contract", "tenure_segment"], observed=True)
            .agg(customers=("customerID", "size"), churned=("churn_flag", "sum"))
            .reset_index()
        )
        actual_segments = results["03_cross_contract_tenure"]
        expected_segments = expected_segments.rename(columns={"Contract": "contract"})
        joined = actual_segments.merge(expected_segments, on=["contract", "tenure_segment"], suffixes=("_sql", "_pandas"))
        assert len(joined) == len(expected_segments)
        assert (joined.customers_sql == joined.customers_pandas).all()
        assert (joined.churned_sql == joined.churned_pandas).all()

        expected_service = frame.groupby(["network_type", "TechSupport", "service_count"], observed=True).agg(
            customers=("customerID", "size"), churned=("churn_flag", "sum"),
        ).reset_index()
        actual_service = results["04_service_bundle"].rename(columns={"tech_support": "TechSupport"})
        joined_service = actual_service.merge(expected_service, on=["network_type", "TechSupport", "service_count"], suffixes=("_sql", "_pandas"))
        assert (joined_service.customers_sql == joined_service.customers_pandas).all()
        assert (joined_service.churned_sql == joined_service.churned_pandas).all()

        expected_curve = frame.groupby(["Contract", "tenure"], observed=True).agg(
            customers=("customerID", "size"), churned=("churn_flag", "sum"),
        ).reset_index()
        actual_curve = results["05_tenure_curve"]
        expected_curve = expected_curve.rename(columns={"Contract": "contract"})
        joined_curve = actual_curve.merge(expected_curve, on=["contract", "tenure"], suffixes=("_sql", "_pandas"))
        assert (joined_curve.customers_sql == joined_curve.customers_pandas).all()

        matrix_frame = classify_value_risk(frame)
        expected_matrix = matrix_frame.groupby("quadrant", observed=True).agg(
            customers=("customerID", "size"), churned=("churn_flag", "sum"),
        ).sort_index()
        actual_matrix = results["07_value_risk_matrix"].set_index("quadrant").sort_index()
        pd.testing.assert_series_equal(actual_matrix.customers, expected_matrix.customers, check_names=False)
        pd.testing.assert_series_equal(actual_matrix.churned, expected_matrix.churned, check_names=False)
    finally:
        conn.close()
