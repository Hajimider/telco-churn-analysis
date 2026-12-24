import re
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import pandas as pd
import pytest

from telco_da.db import connect_mysql, load_customers_table, load_mysql_config, run_sql_files
from telco_da.segments import classify_value_risk


@contextmanager
def _isolated_customers_table(conn):
    backup_name = f"customers_bak_{uuid4().hex[:10]}"
    had_existing = False
    with conn.cursor() as cur:
        cur.execute("SHOW TABLES LIKE 'customers'")
        had_existing = cur.fetchone() is not None
        if had_existing:
            cur.execute(f"RENAME TABLE `customers` TO `{backup_name}`")
            conn.commit()
    try:
        yield
    finally:
        with conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS `customers`")
            if had_existing:
                cur.execute(f"RENAME TABLE `{backup_name}` TO `customers`")
        conn.commit()


def test_seven_sql_queries_run_directly_on_mysql_customers_table(customers):
    conn = connect_mysql()
    try:
        with _isolated_customers_table(conn):
            inserted = load_customers_table(conn, customers)
            assert inserted == len(customers)

            results = run_sql_files(conn, Path("sql"))
            assert len(results) == 7
            frame = customers

            kpi = results["01_kpi_overview"].iloc[0]
            assert int(kpi.customers) == len(frame)
            assert int(kpi.churned) == int(frame.churn_flag.sum())
            assert pd.api.types.is_integer_dtype(results["01_kpi_overview"]["customers"])
            assert pd.api.types.is_integer_dtype(results["01_kpi_overview"]["churned"])
            assert abs(float(kpi.churn_rate) - float(frame.churn_flag.mean())) < 1e-12
            assert abs(float(kpi.arpu) - float(frame.MonthlyCharges.mean())) < 1e-12
            assert abs(float(kpi.mrr) - float(frame.MonthlyCharges.sum())) < 1e-10
            expected_churned_mrr = float(frame.loc[frame.churn_flag.eq(1), "MonthlyCharges"].sum())
            assert abs(float(kpi.churned_mrr) - expected_churned_mrr) < 1e-10
            assert abs(float(kpi.churned_mrr_share) - expected_churned_mrr / float(frame.MonthlyCharges.sum())) < 1e-12

            expected_segments = (
                frame.groupby(["Contract", "tenure_segment"], observed=True)
                .agg(customers=("customerID", "size"), churned=("churn_flag", "sum"), churn_rate=("churn_flag", "mean"))
                .reset_index()
                .rename(columns={"Contract": "contract"})
                .sort_values(["contract", "tenure_segment"], kind="stable", ignore_index=True)
            )
            actual_segments = results["03_cross_contract_tenure"]
            pd.testing.assert_frame_equal(
                actual_segments, expected_segments, check_dtype=False, check_exact=False, rtol=1e-12, atol=1e-12
            )

            expected_service = (
                frame.groupby(["network_type", "TechSupport", "service_count"], observed=True)
                .agg(customers=("customerID", "size"), churned=("churn_flag", "sum"), churn_rate=("churn_flag", "mean"))
                .reset_index()
                .rename(columns={"TechSupport": "tech_support"})
                .sort_values(["network_type", "tech_support", "service_count"], kind="stable", ignore_index=True)
            )
            actual_service = results["04_service_bundle"]
            pd.testing.assert_frame_equal(
                actual_service, expected_service, check_dtype=False, check_exact=False, rtol=1e-12, atol=1e-12
            )

            expected_curve = (
                frame.groupby(["Contract", "tenure"], observed=True)
                .agg(customers=("customerID", "size"), churned=("churn_flag", "sum"), churn_rate=("churn_flag", "mean"))
                .reset_index()
                .rename(columns={"Contract": "contract"})
                .sort_values(["contract", "tenure"], kind="stable", ignore_index=True)
            )
            actual_curve = results["05_tenure_curve"]
            pd.testing.assert_frame_equal(
                actual_curve, expected_curve, check_dtype=False, check_exact=False, rtol=1e-12, atol=1e-12
            )

            # The SQL segment query must match every grouped metric and rank.
            segment_rows = []
            sql_text = Path("sql/02_segment_churn.sql").read_text(encoding="utf-8")
            labels = re.findall(r"SELECT '([^']+)'(?: AS dimension)?", sql_text)
            source_columns = [
                "Contract", "tenure_segment", "monthly_fee_segment", "PaymentMethod",
                "network_type", "senior", "family_status", "paperless", "service_count",
            ]
            dimension_columns = dict(zip(labels, source_columns, strict=True))
            total_churn = frame.churn_flag.sum()
            overall_rate = frame.churn_flag.mean()
            for dimension, column in dimension_columns.items():
                grouped = frame.groupby(column, observed=True, dropna=False).agg(
                    customers=("customerID", "size"),
                    churned=("churn_flag", "sum"),
                    churned_mrr=(
                        "MonthlyCharges",
                        lambda values: float(values[frame.loc[values.index, "churn_flag"].eq(1)].sum()),
                    ),
                ).reset_index().rename(columns={column: "segment"})
                if column == "service_count":
                    grouped["segment"] = grouped.segment.astype(str)
                grouped["dimension"] = dimension
                grouped["churn_rate"] = grouped.churned / grouped.customers
                grouped["lift"] = grouped.churn_rate / overall_rate
                grouped["churn_share"] = grouped.churned / total_churn
                grouped["rate_rank"] = grouped.churn_rate.rank(method="min", ascending=False).astype(int)
                segment_rows.append(
                    grouped[[
                        "dimension", "segment", "customers", "churned",
                        "churn_rate", "lift", "churn_share", "churned_mrr", "rate_rank",
                    ]]
                )
            expected_02 = pd.concat(segment_rows, ignore_index=True).sort_values(
                ["dimension", "rate_rank", "segment"], kind="stable", ignore_index=True,
            )
            actual_02 = results["02_segment_churn"]
            pd.testing.assert_frame_equal(
                actual_02, expected_02, check_dtype=False, check_exact=False, rtol=1e-12, atol=1e-12
            )

            pareto = frame.groupby(["Contract", "tenure_segment"], observed=True).agg(
                customers=("customerID", "size"),
                churned=("churn_flag", "sum"),
                churned_mrr=(
                    "MonthlyCharges",
                    lambda values: float(values[frame.loc[values.index, "churn_flag"].eq(1)].sum()),
                ),
            ).reset_index().rename(columns={"Contract": "contract"})
            pareto = pareto.sort_values(
                ["churned_mrr", "contract", "tenure_segment"], ascending=[False, True, True], kind="stable", ignore_index=True,
            )
            pareto["exposure_share"] = pareto.churned_mrr / pareto.churned_mrr.sum()
            pareto["cumulative_share"] = pareto.exposure_share.cumsum()
            pareto["exposure_rank"] = range(1, len(pareto) + 1)
            expected_06 = pareto[[
                "contract", "tenure_segment", "customers", "churned",
                "churned_mrr", "exposure_share", "cumulative_share", "exposure_rank",
            ]]
            actual_06 = results["06_pareto_exposure"]
            pd.testing.assert_frame_equal(
                actual_06, expected_06, check_dtype=False, check_exact=False, rtol=1e-12, atol=1e-12
            )

            matrix_frame = classify_value_risk(frame)
            expected_matrix_full = matrix_frame.groupby("quadrant", observed=True).agg(
                customers=("customerID", "size"),
                churned=("churn_flag", "sum"),
                active_customers=("Churn", lambda values: int(values.eq("No").sum())),
                churn_rate=("churn_flag", "mean"),
                avg_monthly_charge=("MonthlyCharges", "mean"),
                churned_mrr=(
                    "MonthlyCharges",
                    lambda values: float(values[matrix_frame.loc[values.index, "churn_flag"].eq(1)].sum()),
                ),
            ).reset_index().sort_values("quadrant", kind="stable", ignore_index=True)
            actual_matrix = results["07_value_risk_matrix"]
            pd.testing.assert_frame_equal(
                actual_matrix, expected_matrix_full, check_dtype=False, check_exact=False, rtol=1e-12, atol=1e-12
            )
    finally:
        conn.close()


def test_load_customers_table_creates_composite_index_and_cleans_up(customers):
    table_name = f"test_customers_{uuid4().hex[:10]}"
    conn = connect_mysql()
    try:
        inserted = load_customers_table(conn, customers, table_name=table_name, batch_size=25)
        assert inserted == len(customers)
        with conn.cursor() as cur:
            cur.execute(f"SHOW INDEX FROM `{table_name}`")
            rows = cur.fetchall()
        indexes: dict[str, list[str]] = {}
        for row in rows:
            indexes.setdefault(row[2], []).append(row[4])
        assert indexes.get("PRIMARY") == ["customerID"]
        assert indexes.get("idx_customers_training_contract_tenure") == [
            "is_training", "Contract", "tenure_segment",
        ]
    finally:
        with conn.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS `{table_name}`")
        conn.commit()
        conn.close()


def test_load_mysql_config_supports_url_and_discrete_env_vars(monkeypatch, tmp_path):
    for key in (
        "MYSQL_URL", "DATABASE_URL",
        "MYSQL_HOST", "MYSQL_PORT", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DATABASE",
    ):
        monkeypatch.delenv(key, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_URL=mysql://demo_user:demo_pass@127.0.0.1:3307/demo_db\n", encoding="utf-8")
    cfg = load_mysql_config(env_file=env_file)
    assert (cfg.host, cfg.port, cfg.user, cfg.password, cfg.database) == (
        "127.0.0.1", 3307, "demo_user", "demo_pass", "demo_db",
    )
    assert "demo_pass" not in repr(cfg)

    monkeypatch.setenv("MYSQL_URL", "mysql+pymysql://env_user:env_secret@db.internal:3308/analytics")
    cfg_env = load_mysql_config(env_file=env_file)
    assert (cfg_env.host, cfg_env.port, cfg_env.user, cfg_env.database) == (
        "db.internal", 3308, "env_user", "analytics",
    )

    monkeypatch.delenv("MYSQL_URL")
    env_file.write_text("", encoding="utf-8")
    monkeypatch.setenv("MYSQL_HOST", "127.0.0.1")
    monkeypatch.setenv("MYSQL_PORT", "3309")
    monkeypatch.setenv("MYSQL_USER", "part_user")
    monkeypatch.setenv("MYSQL_PASSWORD", "part_pass")
    monkeypatch.setenv("MYSQL_DATABASE", "part_db")
    cfg_parts = load_mysql_config(env_file=env_file)
    assert (cfg_parts.host, cfg_parts.port, cfg_parts.user, cfg_parts.password, cfg_parts.database) == (
        "127.0.0.1", 3309, "part_user", "part_pass", "part_db",
    )


def test_load_mysql_config_raises_clear_error_when_unconfigured(monkeypatch, tmp_path):
    for key in (
        "MYSQL_URL", "DATABASE_URL",
        "MYSQL_HOST", "MYSQL_PORT", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DATABASE",
    ):
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(ValueError, match="MYSQL_URL"):
        load_mysql_config(env_file=tmp_path / "missing.env")
