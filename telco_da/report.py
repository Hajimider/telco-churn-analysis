from __future__ import annotations

import json

import pandas as pd
from jinja2 import Environment, FileSystemLoader

from .config import DOCS, OUTPUTS
from .segments import DIMENSIONS
from .stats import dimension_tests, driver_odds_ratios, mann_whitney_charges, sample_size_two_proportions


def export_results(
    results: dict[str, pd.DataFrame],
    df: pd.DataFrame,
    quality: pd.DataFrame,
    campaign: pd.DataFrame,
    scenarios: pd.DataFrame,
) -> dict:
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    extras = {
        "data_quality": quality,
        "segment_churn": results["02_segment_churn"],
        "dimension_tests": dimension_tests(df, DIMENSIONS),
        "cross_contract_tenure": results["03_cross_contract_tenure"],
        "service_bundle": results["04_service_bundle"],
        "tenure_curve": results["05_tenure_curve"],
        "pareto_exposure": results["06_pareto_exposure"],
        "value_risk_matrix": results["07_value_risk_matrix"],
        "campaign_capacity": campaign,
        "campaign_scenarios": scenarios,
    }
    for name, data in results.items():
        data.to_csv(OUTPUTS / f"{name}.csv", index=False, encoding="utf-8-sig")
    extras["driver_odds_ratios"] = driver_odds_ratios(df)
    for name, data in extras.items():
        data.to_csv(OUTPUTS / f"{name}.csv", index=False, encoding="utf-8-sig")
    kpi = results["01_kpi_overview"].iloc[0].to_dict()
    top = extras["dimension_tests"].iloc[0].to_dict()
    exposed = extras["pareto_exposure"].iloc[0].to_dict()
    quadrant = extras["value_risk_matrix"].sort_values("customers", ascending=False).iloc[0].to_dict()
    high_risk = extras["value_risk_matrix"].loc[extras["value_risk_matrix"].quadrant.eq("高价值高风险")]
    quadrant_n = int(high_risk.iloc[0].customers) if len(high_risk) else 0
    quadrant_rate = float(high_risk.iloc[0].churn_rate) if len(high_risk) else 0.0
    n_5 = sample_size_two_proportions(quadrant_rate, max(0.001, quadrant_rate - 0.05))
    n_8 = sample_size_two_proportions(quadrant_rate, max(0.001, quadrant_rate - 0.08))
    mw = mann_whitney_charges(df)
    drivers = extras["driver_odds_ratios"]
    rules = extras["campaign_capacity"].query("method == '规则分组打分' and capacity == 0.1").iloc[0]
    summary = {
        "dataset": {
            "customers": int(kpi["customers"]),
            "churned": int(kpi["churned"]),
            "source_rows": len(df),
            "totalcharges_blank_filled": int(quality.loc[quality.check.eq("TotalCharges空字符串"), "count"].iloc[0]),
        },
        "kpi": {
            **{k: float(kpi[k]) for k in ("churn_rate", "arpu", "mrr", "churned_mrr", "churned_mrr_share")},
            "monthly_fee_median": float(df.MonthlyCharges.median()),
        },
        "monthly_charges_test": mw,
        "driver_odds_ratios": {"top_positive": drivers.nlargest(5, "standardized_coefficient").to_dict("records"), "top_negative": drivers.nsmallest(5, "standardized_coefficient").to_dict("records")},
        "strongest_dimension": {
            "name": str(top["dimension"]),
            "cramers_v": float(top["cramers_v"]),
            "p_holm": float(top["p_holm"]),
        },
        "largest_exposure_segment": {
            "dimension": str(exposed["dimension"]),
            "segment": str(exposed["segment"]),
            "churned_mrr": float(exposed["churned_mrr"]),
            "cumulative_share": float(exposed["cumulative_share"]),
        },
        "largest_quadrant": {
            "name": str(quadrant["quadrant"]),
            "customers": int(quadrant["customers"]),
            "churn_rate": float(quadrant["churn_rate"]),
        },
        "high_value_high_risk": {
            "customers": quadrant_n,
            "churn_rate": quadrant_rate,
            "sample_size_mde_5pp_each_arm": int(n_5),
            "sample_size_mde_8pp_each_arm": int(n_8),
        },
        "campaign_10pct_rule": {
            "selected": int(rules.selected),
            "hits": int(rules.hits),
            "hit_rate": float(rules.hit_rate),
            "lift": float(rules.lift),
        },
        "dimension_tests": extras["dimension_tests"].to_dict("records"),
        "top_risk_segments": extras["segment_churn"]
        .query("customers >= 30")
        .sort_values(["lift", "churned_mrr"], ascending=False)
        .head(6)
        .to_dict("records"),
        "pareto_top": extras["pareto_exposure"].head(6).to_dict("records"),
        "value_risk_quadrants": extras["value_risk_matrix"]
        .sort_values("churned_mrr", ascending=False)
        .to_dict("records"),
        "campaign_capacities": extras["campaign_capacity"].to_dict("records"),
        "campaign_10pct_scenarios": extras["campaign_scenarios"]
        .query("capacity == 0.1")
        .to_dict("records"),
        "campaign_assumptions": {
            "retain_months": 12,
            "default_contact_cost": 50,
            "default_success_rate": 0.3,
            "label": "情景假设/假设值，非实测",
        },
        "method_notes": {
            "cross_sectional": "横截面相关性，不作因果解释；在网曲线不是同期群留存",
            "segment_min_n": 30,
            "confidence_level": 0.95,
            "multiple_testing": "Holm",
        },
    }
    (OUTPUTS / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    with pd.ExcelWriter(OUTPUTS / "telco_analysis.xlsx", engine="openpyxl") as writer:
        for name, data in {**results, **extras}.items():
            sheet = name[:31]
            data.to_excel(writer, sheet_name=sheet, index=False)
            ws = writer.book[sheet]
            ws.freeze_panes = "A2"
            for col in ws.columns:
                letter = col[0].column_letter
                ws.column_dimensions[letter].width = min(42, max(10, max(len(str(c.value or "")) for c in col) + 2))
                if any(token in letter.lower() for token in ()):  # formatting is applied by column name below
                    pass
            for idx, title in enumerate(data.columns, 1):
                if any(word in str(title).lower() for word in ("rate", "share", "lift", "probability", "success")):
                    for row in range(2, ws.max_row + 1):
                        ws.cell(row, idx).number_format = (
                            "0.00%"
                            if "rate" in str(title).lower()
                            or "share" in str(title).lower()
                            or "success" in str(title).lower()
                            else "0.00"
                        )
    env = Environment(
        loader=FileSystemLoader(str(__import__("pathlib").Path(__file__).parent / "templates")), autoescape=False
    )
    report = env.get_template("业务分析报告.md.j2").render(
        s=summary,
        monthly_charges_test=mw,
        segments=extras["segment_churn"]
        .query("customers >= 30")
        .sort_values("lift", ascending=False)
        .head(5)
        .to_dict("records"),
    )
    report_path = DOCS / "业务分析报告.md"
    report_path.write_text(report, encoding="utf-8")
    return summary
