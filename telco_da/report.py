import json
from datetime import datetime, timezone

import pandas as pd
from openpyxl.styles import Font, PatternFill

from .config import OUTPUTS, SEED
from .stats import mann_whitney_charges
from .transform import training_monthly_fee_median

PERCENT_COLUMNS = {
    "churn_rate", "churned_mrr_share", "churn_rate_range", "churn_share", "exposure_share", "cumulative_share",
    "capacity", "hit_rate", "success_rate", "risk_prob", "covered_churn_mrr_share",
}
MONEY_COLUMNS = {
    "arpu", "mrr", "churned_mrr", "avg_monthly_charge", "MonthlyCharges", "expected_mrr_at_risk",
    "covered_churn_mrr", "contact_cost", "expected_value", "net_value",
}


def export_results(
    sql_results: dict[str, pd.DataFrame],
    extras: dict[str, pd.DataFrame],
    customers: pd.DataFrame,
    sample_sizes: dict[str, int | float],
    pseudo_r2: float,
) -> dict:
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    results = {**sql_results, **extras}
    for name, result in results.items():
        result.to_csv(OUTPUTS / f"{name}.csv", index=False, encoding="utf-8-sig")

    kpi = sql_results["01_kpi_overview"].iloc[0]
    tests = extras["dimension_tests"]
    matrix = sql_results["07_value_risk_matrix"]
    high_value_high_risk = matrix.set_index("quadrant").loc["高价值高风险"]
    train = customers.loc[customers.is_training.eq(1)]
    train_fee = training_monthly_fee_median(customers)
    summary = {
        "customers": int(kpi.customers),
        "churned": int(kpi.churned),
        "churn_rate": float(kpi.churn_rate),
        "arpu": float(kpi.arpu),
        "mrr": float(kpi.mrr),
        "churned_mrr": float(kpi.churned_mrr),
        "churned_mrr_share": float(kpi.churned_mrr_share),
        "monthly_fee_median": train_fee,
        "training_churn_rate": float(train.churn_flag.mean()),
        "training_arpu": float(train.MonthlyCharges.mean()),
        "monthly_charges_test": mann_whitney_charges(customers),
        "strongest_dimension": tests.iloc[0].to_dict(),
        "strongest_dimension_by_cramers_v": tests.loc[tests.cramers_v.idxmax()].to_dict(),
        "high_value_high_risk": high_value_high_risk.to_dict(),
        "value_risk_quadrants": matrix.to_dict(orient="records"),
        "sample_sizes": sample_sizes,
        "logit": {"mcfadden_pseudo_r2": pseudo_r2, "training_rows": len(train)},
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "seed": SEED,
            "training_monthly_fee_median": train_fee,
            "data_rows": len(customers),
        },
    }
    (OUTPUTS / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8",
    )

    with pd.ExcelWriter(OUTPUTS / "telco_analysis.xlsx", engine="openpyxl") as writer:
        for name, result in results.items():
            result.to_excel(writer, sheet_name=name[:31], index=False)
            sheet = writer.book[name[:31]]
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for header, *cells in sheet.columns:
                header.font = Font(bold=True, color="FFFFFF")
                header.fill = PatternFill(fill_type="solid", fgColor="365B77")
                fmt = "0.0%" if header.value in PERCENT_COLUMNS else "$#,##0.00" if header.value in MONEY_COLUMNS else None
                width = max(len(str(cell.value or "")) for cell in [header, *cells]) + 2
                sheet.column_dimensions[header.column_letter].width = min(42, max(10, width))
                if fmt:
                    for cell in cells:
                        cell.number_format = fmt
    return summary
