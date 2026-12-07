import json

import pandas as pd

from .config import OUTPUTS
from .stats import mann_whitney_charges


def export_results(
    sql_results: dict[str, pd.DataFrame],
    extras: dict[str, pd.DataFrame],
    customers: pd.DataFrame,
    sample_sizes: dict[str, int],
) -> dict:
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    for name, result in sql_results.items():
        result.to_csv(OUTPUTS / f"{name}.csv", index=False, encoding="utf-8-sig")
    for name, result in extras.items():
        result.to_csv(OUTPUTS / f"{name}.csv", index=False, encoding="utf-8-sig")

    kpi = sql_results["01_kpi_overview"].iloc[0]
    tests = extras["dimension_tests"]
    high_value_high_risk = sql_results["07_value_risk_matrix"].set_index("quadrant").loc["高价值高风险"]
    summary = {
        "customers": int(kpi.customers),
        "churned": int(kpi.churned),
        "churn_rate": float(kpi.churn_rate),
        "arpu": float(kpi.arpu),
        "mrr": float(kpi.mrr),
        "churned_mrr": float(kpi.churned_mrr),
        "churned_mrr_share": float(kpi.churned_mrr_share),
        "monthly_fee_median": float(customers["MonthlyCharges"].median()),
        "training_churn_rate": float(customers.loc[customers.is_training.eq(1), "churn_flag"].mean()),
        "monthly_charges_test": mann_whitney_charges(customers),
        "strongest_dimension": tests.iloc[0].to_dict(),
        "high_value_high_risk": high_value_high_risk.to_dict(),
        "sample_sizes": sample_sizes,
    }
    (OUTPUTS / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    with pd.ExcelWriter(OUTPUTS / "telco_analysis.xlsx", engine="openpyxl") as writer:
        for name, result in {**sql_results, **extras}.items():
            result.to_excel(writer, sheet_name=name[:31], index=False)
            sheet = writer.book[name[:31]]
            sheet.freeze_panes = "A2"
            for column in sheet.columns:
                letter = column[0].column_letter
                width = max(len(str(cell.value or "")) for cell in column) + 2
                sheet.column_dimensions[letter].width = min(42, max(10, width))
    return summary
