import re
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

        # The SQL segment query must match every grouped metric and rank.
        segment_rows = []
        sql_text = Path("sql/02_segment_churn.sql").read_text(encoding="utf-8")
        labels = re.findall(r"SELECT '([^']+)'(?: AS dimension)?", sql_text)
        source_columns = ["Contract", "tenure_segment", "monthly_fee_segment", "PaymentMethod", "network_type", "senior", "family_status", "paperless", "service_count"]
        dimension_columns = dict(zip(labels, source_columns, strict=True))
        total_churn = frame.churn_flag.sum()
        overall_rate = frame.churn_flag.mean()
        for dimension, column in dimension_columns.items():
            grouped = frame.groupby(column, observed=True, dropna=False).agg(
                customers=("customerID", "size"), churned=("churn_flag", "sum"),
                churned_mrr=("MonthlyCharges", lambda values: float(values[frame.loc[values.index, "churn_flag"].eq(1)].sum())),
            ).reset_index().rename(columns={column: "segment"})
            if column == "service_count":
                grouped["segment"] = grouped.segment.astype(str)
            grouped["dimension"] = dimension
            grouped["churn_rate"] = grouped.churned / grouped.customers
            grouped["lift"] = grouped.churn_rate / overall_rate
            grouped["churn_share"] = grouped.churned / total_churn
            grouped["rate_rank"] = grouped.churn_rate.rank(method="min", ascending=False).astype(int)
            segment_rows.append(grouped[["dimension", "segment", "customers", "churned", "churn_rate", "lift", "churn_share", "churned_mrr", "rate_rank"]])
        expected_02 = pd.concat(segment_rows, ignore_index=True).sort_values(
            ["dimension", "rate_rank", "segment"], kind="stable", ignore_index=True,
        )
        actual_02 = results["02_segment_churn"].sort_values(
            ["dimension", "rate_rank", "segment"], kind="stable", ignore_index=True,
        )
        pd.testing.assert_frame_equal(actual_02, expected_02, check_dtype=False, check_exact=False, rtol=1e-12, atol=1e-12)

        pareto = frame.groupby(["Contract", "tenure_segment"], observed=True).agg(
            customers=("customerID", "size"), churned=("churn_flag", "sum"),
            churned_mrr=("MonthlyCharges", lambda values: float(values[frame.loc[values.index, "churn_flag"].eq(1)].sum())),
        ).reset_index().rename(columns={"Contract": "contract"})
        pareto = pareto.sort_values(["churned_mrr", "contract", "tenure_segment"], ascending=[False, True, True], kind="stable", ignore_index=True)
        pareto["exposure_share"] = pareto.churned_mrr / pareto.churned_mrr.sum()
        pareto["cumulative_share"] = pareto.exposure_share.cumsum()
        pareto["exposure_rank"] = range(1, len(pareto) + 1)
        expected_06 = pareto[["contract", "tenure_segment", "customers", "churned", "churned_mrr", "exposure_share", "cumulative_share", "exposure_rank"]]
        actual_06 = results["06_pareto_exposure"].sort_values("exposure_rank", ignore_index=True)
        pd.testing.assert_frame_equal(actual_06, expected_06, check_dtype=False, check_exact=False, rtol=1e-12, atol=1e-12)

        matrix_frame = classify_value_risk(frame)
        expected_matrix = matrix_frame.groupby("quadrant", observed=True).agg(
            customers=("customerID", "size"), churned=("churn_flag", "sum"),
        ).sort_index()
        actual_matrix = results["07_value_risk_matrix"].set_index("quadrant").sort_index()
        pd.testing.assert_series_equal(actual_matrix.customers, expected_matrix.customers, check_names=False)
        pd.testing.assert_series_equal(actual_matrix.churned, expected_matrix.churned, check_names=False)
        expected_matrix_full = matrix_frame.groupby("quadrant", observed=True).agg(
            customers=("customerID", "size"), churned=("churn_flag", "sum"),
            active_customers=("Churn", lambda values: int(values.eq("No").sum())),
            churn_rate=("churn_flag", "mean"), avg_monthly_charge=("MonthlyCharges", "mean"),
            churned_mrr=("MonthlyCharges", lambda values: float(values[matrix_frame.loc[values.index, "churn_flag"].eq(1)].sum())),
        ).sort_index()
        pd.testing.assert_frame_equal(actual_matrix[expected_matrix_full.columns], expected_matrix_full, check_dtype=False, check_exact=False, rtol=1e-12, atol=1e-12)
    finally:
        conn.close()
