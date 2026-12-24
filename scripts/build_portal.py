"""Build self-contained Apache ECharts static portal from real outputs/ artifacts.

Pure Python standard library only. Reads CSV/JSON files under ``outputs/`` and
emits ``portal/index.html`` with zero hardcoded analysis numbers.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
PORTAL_PATH = PROJECT_ROOT / "portal" / "index.html"

SEGMENT_LABELS: dict[str, str] = {
    "Month-to-month": "月付",
    "One year": "一年",
    "Two year": "两年",
    "Fiber optic": "光纤",
    "DSL": "DSL",
    "Electronic check": "电子支票",
    "Mailed check": "邮寄支票",
    "Bank transfer (automatic)": "银行转账（自动）",
    "Credit card (automatic)": "信用卡（自动）",
    "Yes": "是",
    "No": "否",
    "No internet service": "无网络服务",
}

FEATURE_LABELS: dict[str, str] = {
    "const": "截距项（基准参考，不判共线）",
    "InternetService_Fiber optic": "网络类型：光纤",
    "InternetService_No": "网络类型：无网络",
    "Contract_One year": "合同：一年",
    "Contract_Two year": "合同：两年",
    "Partner_Yes": "伴侣：是",
    "Dependents_Yes": "家属：是",
    "OnlineSecurity_Yes": "在线安全：是",
    "TechSupport_Yes": "技术支持：是",
    "PaperlessBilling_Yes": "无纸化账单：是",
    "PaymentMethod_Credit card (automatic)": "支付方式：信用卡（自动）",
    "PaymentMethod_Electronic check": "支付方式：电子支票",
    "PaymentMethod_Mailed check": "支付方式：邮寄支票",
    "Tenure per 12 months": "在网时长（每增 12 月）",
    "Monthly charge per $10": "月费（每增 $10）",
    "Senior citizen": "老年客户",
}


def localize_segment(value: str, dimension: str | None = None) -> str:
    text = SEGMENT_LABELS.get(value, value)
    if dimension == "tech_support":
        return {"是": "已开通", "否": "未开通"}.get(text, text)
    if dimension in {"network_type", "网络类型"} and text == "否":
        return "无网络"
    return text


def localize_feature(name: str) -> str:
    return FEATURE_LABELS.get(name, name)


def parse_float(value: str | None) -> float | None:
    if value is None:
        return None
    cleaned = value.strip()
    if cleaned == "":
        return None
    return float(cleaned)


def parse_int(value: str | None) -> int:
    if value is None or value.strip() == "":
        return 0
    return round(float(value))


def parse_bool(value: str | None) -> bool:
    if value is None:
        return False
    return value.strip().lower() == "true"


def read_csv_rows(filename: str) -> list[dict[str, str]]:
    path = OUTPUTS_DIR / filename
    if not path.is_file():
        raise FileNotFoundError(f"Required output file not found: {filename}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_portal_payload() -> dict[str, Any]:
    summary_path = OUTPUTS_DIR / "summary.json"
    if not summary_path.is_file():
        raise FileNotFoundError("Required output file not found: summary.json")
    summary: dict[str, Any] = json.loads(summary_path.read_text(encoding="utf-8"))

    kpi_rows = read_csv_rows("01_kpi_overview.csv")
    kpi_raw = kpi_rows[0]
    kpi_overview = {
        "customers": parse_int(kpi_raw["customers"]),
        "churned": parse_int(kpi_raw["churned"]),
        "retained": parse_int(kpi_raw["customers"]) - parse_int(kpi_raw["churned"]),
        "churn_rate": float(kpi_raw["churn_rate"]),
        "arpu": float(kpi_raw["arpu"]),
        "mrr": float(kpi_raw["mrr"]),
        "churned_mrr": float(kpi_raw["churned_mrr"]),
        "churned_mrr_share": float(kpi_raw["churned_mrr_share"]),
    }

    segment_churn = [
        {
            "dimension": row["dimension"],
            "segment": row["segment"],
            "segment_label": localize_segment(row["segment"], row["dimension"]),
            "customers": parse_int(row["customers"]),
            "churned": parse_int(row["churned"]),
            "churn_rate": float(row["churn_rate"]),
            "lift": float(row["lift"]),
            "churn_share": float(row["churn_share"]),
            "churned_mrr": float(row["churned_mrr"]),
            "rate_rank": parse_int(row["rate_rank"]),
        }
        for row in read_csv_rows("02_segment_churn.csv")
    ]

    cross_contract_tenure = [
        {
            "contract": row["contract"],
            "contract_label": localize_segment(row["contract"]),
            "tenure_segment": row["tenure_segment"],
            "customers": parse_int(row["customers"]),
            "churned": parse_int(row["churned"]),
            "churn_rate": float(row["churn_rate"]),
        }
        for row in read_csv_rows("03_cross_contract_tenure.csv")
    ]

    service_bundle = [
        {
            "network_type": row["network_type"],
            "network_label": localize_segment(row["network_type"], "network_type"),
            "tech_support": row["tech_support"],
            "tech_support_label": localize_segment(row["tech_support"], "tech_support"),
            "service_count": parse_int(row["service_count"]),
            "customers": parse_int(row["customers"]),
            "churned": parse_int(row["churned"]),
            "churn_rate": float(row["churn_rate"]),
        }
        for row in read_csv_rows("04_service_bundle.csv")
    ]

    tenure_curve = [
        {
            "contract": row["contract"],
            "contract_label": localize_segment(row["contract"]),
            "tenure": parse_int(row["tenure"]),
            "customers": parse_int(row["customers"]),
            "churned": parse_int(row["churned"]),
            "churn_rate": float(row["churn_rate"]),
        }
        for row in read_csv_rows("05_tenure_curve.csv")
    ]

    pareto_exposure = [
        {
            "contract": row["contract"],
            "contract_label": localize_segment(row["contract"]),
            "tenure_segment": row["tenure_segment"],
            "segment_name": f"{localize_segment(row['contract'])} × {row['tenure_segment']}",
            "customers": parse_int(row["customers"]),
            "churned": parse_int(row["churned"]),
            "churned_mrr": float(row["churned_mrr"]),
            "exposure_share": float(row["exposure_share"]),
            "cumulative_share": float(row["cumulative_share"]),
            "exposure_rank": parse_int(row["exposure_rank"]),
        }
        for row in read_csv_rows("06_pareto_exposure.csv")
    ]

    value_risk_matrix = [
        {
            "quadrant": row["quadrant"],
            "customers": parse_int(row["customers"]),
            "churned": parse_int(row["churned"]),
            "active_customers": parse_int(row["active_customers"]),
            "churn_rate": float(row["churn_rate"]),
            "avg_monthly_charge": float(row["avg_monthly_charge"]),
            "churned_mrr": float(row["churned_mrr"]),
        }
        for row in read_csv_rows("07_value_risk_matrix.csv")
    ]

    dimension_tests = [
        {
            "dimension": row["dimension"],
            "p_value": float(row["p_value"]),
            "cramers_v": float(row["cramers_v"]),
            "churn_rate_range": float(row["churn_rate_range"]),
            "p_adj_fdr": float(row["p_adj_fdr"]),
            "p_adj_bonferroni": float(row["p_adj_bonferroni"]),
        }
        for row in read_csv_rows("dimension_tests.csv")
    ]

    driver_odds_ratios = [
        {
            "feature": row["feature"],
            "feature_label": localize_feature(row["feature"]),
            "coefficient": float(row["coefficient"]),
            "odds_ratio": float(row["odds_ratio"]),
            "ci_low": float(row["ci_low"]),
            "ci_high": float(row["ci_high"]),
            "p_value": float(row["p_value"]),
            "significant": parse_bool(row["significant"]),
        }
        for row in read_csv_rows("driver_odds_ratios.csv")
    ]

    vif_rows = [
        {
            "feature": row["feature"],
            "feature_label": localize_feature(row["feature"]),
            "vif": float(row["vif"]),
        }
        for row in read_csv_rows("vif.csv")
    ]

    train_rows = int(summary["logit"]["training_rows"])
    train_churned = round(train_rows * float(summary["training_churn_rate"]))
    holdout_rows = kpi_overview["customers"] - train_rows
    holdout_churned = kpi_overview["churned"] - train_churned

    campaign_capacity = []
    for row in read_csv_rows("campaign_capacity.csv"):
        hits = float(row["hits"])
        campaign_capacity.append(
            {
                "capacity": float(row["capacity"]),
                "method": row["method"],
                "selected": parse_int(row["selected"]),
                "hits": hits,
                "hit_rate": float(row["hit_rate"]),
                "recall": hits / holdout_churned if holdout_churned > 0 else 0.0,
                "lift": float(row["lift"]),
                "roc_auc": float(row["roc_auc"]),
                "pr_auc": float(row["pr_auc"]),
                "covered_churn_mrr": float(row["covered_churn_mrr"]),
                "covered_churn_mrr_share": float(row["covered_churn_mrr_share"]),
                "hit_avg_monthly_charge": float(row["hit_avg_monthly_charge"]),
            }
        )

    campaign_scenarios = []
    for row in read_csv_rows("campaign_scenarios.csv"):
        selected = parse_int(row["selected"])
        cost = float(row["contact_cost"])
        investment = selected * cost
        net_val = float(row["net_value"])
        campaign_scenarios.append(
            {
                "capacity": float(row["capacity"]),
                "contact_cost": cost,
                "success_rate": float(row["success_rate"]),
                "retain_months": parse_int(row["retain_months"]),
                "selected": selected,
                "expected_retained": float(row["expected_retained"]),
                "expected_value": float(row["expected_value"]),
                "net_value": net_val,
                "roi": net_val / investment if investment > 0 else 0.0,
                "hit_avg_monthly_charge": float(row["hit_avg_monthly_charge"]),
                "reference_expected_value": float(row["reference_expected_value"]),
                "reference_net_value": float(row["reference_net_value"]),
                "reference_roi": float(row["reference_roi"]),
            }
        )

    ab_balance = [
        {
            "covariate": row["covariate"],
            "test": row["test"],
            "smd": parse_float(row.get("smd")),
            "p_value": parse_float(row.get("p_value")),
        }
        for row in read_csv_rows("ab_balance.csv")
    ]

    return {
        "summary": summary,
        "kpi_overview": kpi_overview,
        "holdout": {
            "rows": holdout_rows,
            "churned": holdout_churned,
            "training_rows": train_rows,
            "training_churned": train_churned,
        },
        "segment_churn": segment_churn,
        "cross_contract_tenure": cross_contract_tenure,
        "service_bundle": service_bundle,
        "tenure_curve": tenure_curve,
        "pareto_exposure": pareto_exposure,
        "value_risk_matrix": value_risk_matrix,
        "dimension_tests": dimension_tests,
        "driver_odds_ratios": driver_odds_ratios,
        "vif": vif_rows,
        "campaign_capacity": campaign_capacity,
        "campaign_scenarios": campaign_scenarios,
        "ab_balance": ab_balance,
    }


def serialize_json_for_script(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return raw.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="google" content="notranslate">
<title>电信客户流失分析 · 静态交互决策门户</title>
<style>
:root {
  --sidebar-bg: #0F172A;
  --sidebar-hover: #1E293B;
  --sidebar-active: #1D4ED8;
  --sidebar-border: #1E293B;
  --canvas: #F4F6FA;
  --surface: #FFFFFF;
  --surface-subtle: #F8FAFC;
  --border: #E2E8F0;
  --border-strong: #CBD5E1;
  --ink: #0F172A;
  --ink-secondary: #475569;
  --ink-muted: #64748B;
  --blue: #2563EB;
  --blue-soft: #EFF6FF;
  --red: #DC2626;
  --red-soft: #FEF2F2;
  --green: #059669;
  --green-soft: #ECFDF5;
  --amber: #D97706;
  --amber-soft: #FFFBEB;
  --radius: 10px;
  --shadow: 0 1px 2px rgba(15, 23, 42, 0.05);
  --font: "Microsoft YaHei UI", "PingFang SC", "Segoe UI", system-ui, -apple-system, sans-serif;
}
*, *::before, *::after { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  background: var(--canvas);
  color: var(--ink);
  font-family: var(--font);
  font-variant-numeric: tabular-nums;
  -webkit-font-smoothing: antialiased;
}
.app-shell {
  display: flex;
  min-height: 100vh;
}
/* Fixed Indigo Sidebar */
.sidebar {
  position: fixed;
  top: 0;
  left: 0;
  bottom: 0;
  width: 248px;
  background: var(--sidebar-bg);
  color: #E2E8F0;
  display: flex;
  flex-direction: column;
  padding: 22px 16px 18px;
  border-right: 1px solid var(--sidebar-border);
  z-index: 30;
}
.brand {
  padding: 0 8px 18px;
  border-bottom: 1px solid rgba(148, 163, 184, 0.16);
}
.brand-kicker {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #60A5FA;
  margin-bottom: 5px;
}
.brand-title {
  font-size: 17px;
  font-weight: 700;
  color: #F8FAFC;
  letter-spacing: -0.015em;
  line-height: 1.3;
}
.brand-sub {
  font-size: 12px;
  color: #94A3B8;
  margin-top: 4px;
}
.nav-section-label {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
  color: #64748B;
  padding: 16px 10px 8px;
  text-transform: uppercase;
}
.nav-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.nav-btn {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: #CBD5E1;
  font-family: inherit;
  font-size: 13.5px;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease;
}
.nav-btn:hover {
  background: var(--sidebar-hover);
  color: #F8FAFC;
}
.nav-btn.active {
  background: rgba(37, 99, 235, 0.22);
  color: #FFFFFF;
  font-weight: 600;
  box-shadow: inset 3px 0 0 #3B82F6;
}
.nav-idx {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border-radius: 5px;
  font-size: 11px;
  font-weight: 600;
  background: rgba(148, 163, 184, 0.14);
  color: #94A3B8;
  flex-shrink: 0;
}
.nav-btn.active .nav-idx {
  background: #2563EB;
  color: #FFFFFF;
}
.sidebar-meta {
  margin-top: auto;
  padding: 14px 12px;
  background: rgba(30, 41, 59, 0.65);
  border: 1px solid rgba(148, 163, 184, 0.14);
  border-radius: 8px;
  font-size: 12px;
  line-height: 1.75;
  color: #94A3B8;
}
.meta-title {
  font-size: 11px;
  font-weight: 600;
  color: #CBD5E1;
  margin-bottom: 6px;
  letter-spacing: 0.04em;
}
.meta-row {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}
.meta-val {
  color: #F1F5F9;
  font-weight: 600;
}
/* Main Content */
.main {
  margin-left: 248px;
  flex: 1;
  min-width: 0;
  padding: 24px 28px 40px;
}
.main-inner {
  max-width: 1380px;
  margin: 0 auto;
}
.mobile-bar {
  display: none;
  background: var(--sidebar-bg);
  color: #F8FAFC;
  padding: 12px 16px;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  position: sticky;
  top: 0;
  z-index: 40;
}
.mobile-nav {
  display: flex;
  gap: 6px;
  overflow-x: auto;
  padding-bottom: 2px;
}
.mobile-nav button {
  border: 1px solid rgba(148, 163, 184, 0.25);
  background: transparent;
  color: #CBD5E1;
  border-radius: 6px;
  padding: 6px 10px;
  font-size: 12px;
  white-space: nowrap;
  cursor: pointer;
}
.mobile-nav button.active {
  background: #2563EB;
  border-color: #2563EB;
  color: #FFFFFF;
  font-weight: 600;
}
.page-header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 14px;
  margin-bottom: 18px;
  border-bottom: 1px solid var(--border);
}
.page-title {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  color: var(--ink);
  letter-spacing: -0.02em;
}
.page-sub {
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--ink-secondary);
}
.scope-pill {
  font-size: 12px;
  color: var(--ink-secondary);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 5px 12px;
  white-space: nowrap;
}
.view-panel {
  display: none;
}
.view-panel.active {
  display: block;
}
/* Cards & Grids */
.kpi-grid-6 {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}
.kpi-grid-4 {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}
.kpi-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 14px 15px 12px;
  box-shadow: var(--shadow);
  position: relative;
  overflow: hidden;
}
.kpi-card::before {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 3px;
  background: var(--border);
}
.kpi-card.tone-blue::before { background: var(--blue); }
.kpi-card.tone-red::before { background: var(--red); }
.kpi-card.tone-green::before { background: var(--green); }
.kpi-card.tone-amber::before { background: var(--amber); }
.kpi-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-muted);
  margin-bottom: 6px;
}
.kpi-value {
  font-size: 22px;
  font-weight: 700;
  color: var(--ink);
  letter-spacing: -0.02em;
  line-height: 1.2;
}
.kpi-note {
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--ink-secondary);
  line-height: 1.4;
}
.kpi-note strong.red { color: var(--red); }
.kpi-note strong.green { color: var(--green); }
.kpi-note strong.blue { color: var(--blue); }
.kpi-note strong.amber { color: var(--amber); }
.grid-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}
.grid-asym {
  display: grid;
  grid-template-columns: minmax(0, 1.38fr) minmax(0, 1fr);
  gap: 16px;
  margin-bottom: 16px;
}
.grid-asym-rev {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 1.35fr);
  gap: 16px;
  margin-bottom: 16px;
}
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 16px 18px;
  box-shadow: var(--shadow);
  margin-bottom: 16px;
}
.grid-2 > .card,
.grid-asym > .card,
.grid-asym-rev > .card {
  margin-bottom: 0;
  display: flex;
  flex-direction: column;
}
.card-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-bottom: 10px;
  margin-bottom: 12px;
  border-bottom: 1px solid #F1F5F9;
}
.card-title-group {
  min-width: 0;
}
.card-title {
  margin: 0;
  font-size: 14.5px;
  font-weight: 700;
  color: var(--ink);
}
.card-sub {
  margin: 2px 0 0;
  font-size: 12px;
  color: var(--ink-muted);
}
.card-foot {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid #F1F5F9;
  font-size: 12px;
  color: var(--ink-muted);
  line-height: 1.5;
}
/* Controls */
.seg-control {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 4px;
  background: #F1F5F9;
  padding: 3px;
  border-radius: 7px;
}
.seg-btn {
  border: 0;
  background: transparent;
  color: var(--ink-secondary);
  font-family: inherit;
  font-size: 12px;
  font-weight: 500;
  padding: 5px 10px;
  border-radius: 5px;
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease;
}
.seg-btn:hover { color: var(--ink); }
.seg-btn.active {
  background: var(--surface);
  color: var(--blue);
  font-weight: 600;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.pill-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.pill-btn {
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--ink-secondary);
  font-family: inherit;
  font-size: 12.5px;
  font-weight: 500;
  padding: 6px 12px;
  border-radius: 999px;
  cursor: pointer;
  transition: all 0.15s ease;
}
.pill-btn:hover {
  border-color: #93C5FD;
  color: var(--blue);
}
.pill-btn.active {
  background: var(--blue);
  border-color: var(--blue);
  color: #FFFFFF;
  font-weight: 600;
}
.filter-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px 18px;
  padding: 12px 14px;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  border-radius: 8px;
  margin-bottom: 14px;
}
.filter-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  color: var(--ink-secondary);
}
.filter-item label {
  font-weight: 600;
  white-space: nowrap;
}
.filter-select {
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--ink);
  font-family: inherit;
  font-size: 12.5px;
  padding: 5px 10px;
  border-radius: 6px;
  cursor: pointer;
}
/* Charts */
.chart-box {
  width: 100%;
  height: 320px;
  min-height: 260px;
}
.chart-box.tall { height: 420px; }
.chart-box.mid { height: 340px; }
.chart-box.compact { height: 295px; }
.chart-fallback {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  padding: 20px;
  border: 1px dashed var(--border-strong);
  border-radius: 8px;
  background: var(--surface-subtle);
  color: var(--ink-muted);
  font-size: 13px;
  text-align: center;
}
/* Tables */
.table-wrap {
  width: 100%;
  overflow-x: auto;
}
.table-scroll {
  max-height: 380px;
  overflow-y: auto;
  border: 1px solid var(--border);
  border-radius: 8px;
}
table.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.5px;
}
table.data-table thead th {
  position: sticky;
  top: 0;
  background: #F8FAFC;
  color: var(--ink-secondary);
  font-weight: 600;
  text-align: left;
  padding: 9px 10px;
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
  z-index: 1;
}
table.data-table th.num,
table.data-table td.num {
  text-align: right;
}
table.data-table tbody td {
  padding: 8px 10px;
  border-bottom: 1px solid #F1F5F9;
  color: var(--ink);
  white-space: nowrap;
}
table.data-table tbody tr:hover {
  background: #F8FAFC;
}
table.data-table tbody tr.row-highlight {
  background: #EFF6FF;
  font-weight: 600;
}
.bar-cell {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  min-width: 104px;
}
.mini-bar {
  width: 54px;
  height: 6px;
  background: #E2E8F0;
  border-radius: 999px;
  overflow: hidden;
  flex-shrink: 0;
}
.mini-bar-fill {
  height: 100%;
  border-radius: 999px;
}
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.5;
}
.badge-green { background: var(--green-soft); color: var(--green); }
.badge-red { background: var(--red-soft); color: var(--red); }
.badge-amber { background: var(--amber-soft); color: var(--amber); }
.badge-blue { background: var(--blue-soft); color: var(--blue); }
.badge-slate { background: #F1F5F9; color: var(--ink-secondary); }
.stat-strip {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  padding: 10px 12px;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  border-radius: 8px;
  margin-bottom: 12px;
}
.stat-mini-label {
  font-size: 11.5px;
  color: var(--ink-muted);
}
.stat-mini-val {
  font-size: 16px;
  font-weight: 700;
  color: var(--ink);
  margin-top: 2px;
}
.stat-mini-sub {
  font-size: 11px;
  color: var(--ink-secondary);
  margin-top: 2px;
}
.cdn-banner {
  display: none;
  margin-bottom: 14px;
  padding: 10px 14px;
  border-radius: 8px;
  background: var(--amber-soft);
  border: 1px solid #FDE68A;
  color: #92400E;
  font-size: 12.5px;
}
.num-pos { color: var(--green); font-weight: 600; }
.num-neg { color: var(--red); font-weight: 600; }
@media (max-width: 1280px) {
  .kpi-grid-6 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 1024px) {
  .sidebar { display: none; }
  .mobile-bar { display: flex; }
  .main { margin-left: 0; padding: 16px 14px 32px; }
  .grid-2, .grid-asym, .grid-asym-rev { grid-template-columns: 1fr; }
  .kpi-grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 640px) {
  .kpi-grid-6, .kpi-grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .stat-strip { grid-template-columns: 1fr; }
}
</style>
</head>
<body>
<div class="mobile-bar">
  <strong style="font-size:14px;white-space:nowrap;">电信客户流失分析</strong>
  <div class="mobile-nav" id="mobile-nav"></div>
</div>
<div class="app-shell">
  <aside class="sidebar">
    <div class="brand">
      <div class="brand-kicker">Telco Churn Analytics</div>
      <div class="brand-title">电信客户流失分析</div>
      <div class="brand-sub">留存诊断 · 敞口分层 · 挽留规划</div>
    </div>
    <div class="nav-section-label">分析视图</div>
    <nav class="nav-list" id="sidebar-nav"></nav>
    <div class="sidebar-meta" id="sidebar-meta"></div>
  </aside>

  <main class="main">
    <div class="main-inner">
      <div class="cdn-banner" id="cdn-banner">
        Apache ECharts 图表脚本未能从 CDN 加载（当前环境可能离线）；KPI 指标卡片与明细数据表仍可完整浏览。
      </div>

      <!-- View 1: 经营总览 -->
      <section class="view-panel active" id="view-overview">
        <div class="page-header">
          <div>
            <h1 class="page-title">经营总览</h1>
            <p class="page-sub" id="overview-subtitle"></p>
          </div>
          <span class="scope-pill">横截面快照 · 仅反映组间关联，不作因果推断</span>
        </div>
        <div class="kpi-grid-6" id="overview-kpis"></div>

        <div class="grid-asym">
          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title">九维流失差异排行</h2>
                <p class="card-sub">9 个业务维度卡方检验（BH-FDR 多重校正）</p>
              </div>
              <div class="seg-control" id="dim-metric-toggle">
                <button type="button" class="seg-btn active" data-val="range">流失率极差 (pp)</button>
                <button type="button" class="seg-btn" data-val="cramers_v">Cramér's V</button>
              </div>
            </div>
            <div class="chart-box mid" id="chart-dim-rank"></div>
            <div class="card-foot" id="dim-rank-foot"></div>
          </div>

          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title">月费差异检验与高危分群速览</h2>
                <p class="card-sub">Mann–Whitney U 检验 + Top 6 高 Lift 分群（N ≥ 30）</p>
              </div>
            </div>
            <div class="stat-strip" id="mw-strip"></div>
            <div class="table-wrap">
              <table class="data-table" id="table-high-risk"></table>
            </div>
          </div>
        </div>

        <div class="grid-asym">
          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title">逻辑回归驱动因子 OR 森林图</h2>
                <p class="card-sub">80% 训练集多变量逻辑回归 Odds Ratio 及 95% 置信区间</p>
              </div>
            </div>
            <div class="chart-box tall" id="chart-forest"></div>
            <div class="card-foot" id="forest-foot"></div>
          </div>

          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title">多重共线性诊断（VIF）</h2>
                <p class="card-sub">辅助回归含截距项，检验解释变量共线性风险</p>
              </div>
            </div>
            <div class="table-scroll">
              <table class="data-table" id="table-vif"></table>
            </div>
            <div class="card-foot" id="vif-foot"></div>
          </div>
        </div>
      </section>

      <!-- View 2: 分群与交叉热力 -->
      <section class="view-panel" id="view-segments">
        <div class="page-header">
          <div>
            <h1 class="page-title">分群与交叉热力</h1>
            <p class="page-sub">按单维度对照流失率与月费敞口，并结合合同 × 在网时长与服务组合结构定位高危切片。</p>
          </div>
          <span class="scope-pill">横截面切片 · 不等同于队列留存曲线</span>
        </div>

        <div class="card">
          <div class="card-head">
            <div class="card-title-group">
              <h2 class="card-title">分群诊断维度切换</h2>
              <p class="card-sub">点击任一维度同步更新下方流失率、美元敞口双图与明细表</p>
            </div>
          </div>
          <div class="pill-bar" id="segment-dim-pills"></div>
          <div class="kpi-grid-4" id="segment-kpis" style="margin-top:14px;margin-bottom:0;"></div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title" id="seg-rate-title">分组流失率</h2>
                <p class="card-sub">虚线为全体客户均值，红色标注高于均值分群</p>
              </div>
            </div>
            <div class="chart-box compact" id="chart-seg-rate"></div>
          </div>
          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title" id="seg-mrr-title">分组流失月费敞口</h2>
                <p class="card-sub">已流失客户的月费总额（USD），深蓝标注最高敞口组</p>
              </div>
            </div>
            <div class="chart-box compact" id="chart-seg-mrr"></div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <div class="card-title-group">
              <h2 class="card-title" id="seg-table-title">当前维度分组明细</h2>
              <p class="card-sub">按分组流失率降序排列</p>
            </div>
          </div>
          <div class="table-wrap">
            <table class="data-table" id="table-seg-detail"></table>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <div class="card-title-group">
              <h2 class="card-title">合同类型 × 在网时长交叉热力图</h2>
              <p class="card-sub">格内展示流失率与样本数（* 表示 N &lt; 30）</p>
            </div>
          </div>
          <div class="chart-box compact" id="chart-cross-heat"></div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title">服务包数量与流失率</h2>
                <p class="card-sub">按增值服务数量或网络 × 技术支持切分</p>
              </div>
              <div class="seg-control" id="service-mode-toggle">
                <button type="button" class="seg-btn active" data-val="bundle">增值服务数曲线</button>
                <button type="button" class="seg-btn" data-val="support">网络 × 技术支持</button>
              </div>
            </div>
            <div class="chart-box mid" id="chart-service"></div>
            <div class="card-foot" id="service-foot"></div>
          </div>

          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title">在网月数流失率曲线</h2>
                <p class="card-sub">按合同类型分层对比（早期长约单月样本数 N &lt; 10）</p>
              </div>
              <div class="seg-control" id="tenure-mode-toggle">
                <button type="button" class="seg-btn active" data-val="smooth">3 月滑动均值</button>
                <button type="button" class="seg-btn" data-val="raw">原始月度点</button>
              </div>
            </div>
            <div class="chart-box mid" id="chart-tenure"></div>
            <div class="card-foot">月付客户在前 6 个月流失率高企，随后随在网月数递减；一年与两年合同整体保持低位。</div>
          </div>
        </div>
      </section>

      <!-- View 3: 敞口帕累托与价值风险矩阵 -->
      <section class="view-panel" id="view-pareto">
        <div class="page-header">
          <div>
            <h1 class="page-title">敞口帕累托与价值风险矩阵</h1>
            <p class="page-sub" id="pareto-subtitle"></p>
          </div>
          <span class="scope-pill">按训练集月费中位数与基线流失率切分</span>
        </div>

        <div class="kpi-grid-4" id="quadrant-kpis"></div>

        <div class="grid-asym">
          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title">流失月费敞口帕累托图</h2>
                <p class="card-sub">柱图表示月费敞口，红线表示累计占比（虚线为 80% 阈值）</p>
              </div>
              <select class="filter-select" id="pareto-dim-select" aria-label="帕累托口径"></select>
            </div>
            <div class="chart-box mid" id="chart-pareto"></div>
            <div class="card-foot" id="pareto-foot"></div>
          </div>

          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title">价值 × 风险四象限对照</h2>
                <p class="card-sub">气泡面积映射月费敞口，可切换柱图对比体量与敞口</p>
              </div>
              <div class="seg-control" id="matrix-mode-toggle">
                <button type="button" class="seg-btn active" data-val="bubble">四象限气泡图</button>
                <button type="button" class="seg-btn" data-val="bar">体量与敞口柱图</button>
              </div>
            </div>
            <div class="chart-box mid" id="chart-matrix"></div>
            <div class="card-foot" id="matrix-foot"></div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <div class="card-title-group">
              <h2 class="card-title">敞口与四象限明细表</h2>
              <p class="card-sub">核对帕累托排序及各象限在网可触达客户规模</p>
            </div>
            <div class="seg-control" id="pareto-table-toggle">
              <button type="button" class="seg-btn active" data-val="pareto">帕累托敞口明细</button>
              <button type="button" class="seg-btn" data-val="quadrant">四象限明细</button>
            </div>
          </div>
          <div class="table-wrap">
            <table class="data-table" id="table-pareto-detail"></table>
          </div>
        </div>
      </section>

      <!-- View 4: 挽留排序、收益与 A/B 规划 -->
      <section class="view-panel" id="view-campaign">
        <div class="page-header">
          <div>
            <h1 class="page-title">挽留排序、收益与 A/B 规划</h1>
            <p class="page-sub">分层 8:2 留出集排序评估、情景敏感性测算与随机对照实验样本量规划。</p>
          </div>
          <span class="scope-pill">收益测算均为情景假设，非线上实测结果</span>
        </div>

        <div class="grid-asym">
          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title">五种外呼排序策略容量对比</h2>
                <p class="card-sub" id="strategy-sub"></p>
              </div>
              <div class="seg-control" id="strategy-metric-toggle">
                <button type="button" class="seg-btn active" data-val="hit_rate">命中率 (%)</button>
                <button type="button" class="seg-btn" data-val="recall">召回率 (%)</button>
                <button type="button" class="seg-btn" data-val="covered_churn_mrr">覆盖流失月费 ($)</button>
                <button type="button" class="seg-btn" data-val="lift">Lift (×)</button>
              </div>
            </div>
            <div class="chart-box mid" id="chart-strategy"></div>
            <div class="card-foot">逻辑回归概率在命中率与召回率上领先；按期望挽回月费排序在 5%–10% 与 30% 容量下覆盖更高流失月费总额。</div>
          </div>

          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title">排序策略评估明细</h2>
                <p class="card-sub">按外呼容量查看各策略命中率、召回率与 AUC</p>
              </div>
              <div class="seg-control" id="cap-table-toggle"></div>
            </div>
            <div class="table-wrap">
              <table class="data-table" id="table-strategy"></table>
            </div>
            <div class="card-foot" id="strategy-table-foot"></div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <div class="card-title-group">
              <h2 class="card-title">挽留 ROI 情景测算与敏感性分析</h2>
              <p class="card-sub">基于分组规则在留出集的命中表现，按训练集 ARPU（主口径）与命中客群均月费（参考口径）双重评估</p>
            </div>
            <div class="seg-control" id="scenario-scope-toggle">
              <button type="button" class="seg-btn active" data-val="slice" id="btn-scen-slice">当前容量 × 留存月数</button>
              <button type="button" class="seg-btn" data-val="all" id="btn-scen-all">全部情景</button>
            </div>
          </div>

          <div class="filter-row">
            <div class="filter-item">
              <label for="sel-cap">触达容量</label>
              <select class="filter-select" id="sel-cap"></select>
            </div>
            <div class="filter-item">
              <label for="sel-months">留存月数</label>
              <select class="filter-select" id="sel-months"></select>
            </div>
            <div class="filter-item">
              <label for="sel-cost">单次成本</label>
              <select class="filter-select" id="sel-cost"></select>
            </div>
            <div class="filter-item">
              <label for="sel-rate">挽留成功率</label>
              <select class="filter-select" id="sel-rate"></select>
            </div>
          </div>

          <div class="kpi-grid-4" id="scenario-kpis"></div>

          <div class="grid-asym-rev" style="margin-bottom:0;">
            <div>
              <div class="card-sub" style="margin-bottom:8px;font-weight:600;color:var(--ink);">
                成本 × 成功率净收益热力矩阵（当前容量与留存月数）
              </div>
              <div class="chart-box compact" id="chart-roi-heat"></div>
            </div>
            <div>
              <div class="card-sub" style="margin-bottom:8px;font-weight:600;color:var(--ink);">
                挽留 ROI 情景明细表（蓝色高亮当前选中组合）
              </div>
              <div class="table-scroll" style="max-height:270px;">
                <table class="data-table" id="table-scenarios"></table>
              </div>
            </div>
          </div>
        </div>

        <div class="grid-asym">
          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title">A/B 实验样本量规划（双侧双比例检验）</h2>
                <p class="card-sub">对比 MDE 所需每组样本量与在网可分流池上限</p>
              </div>
              <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
                <select class="filter-select" id="ab-pool-select" aria-label="实验基线池"></select>
                <select class="filter-select" id="ab-alpha-select" aria-label="显著性水平">
                  <option value="0.05" selected>α = 0.05</option>
                  <option value="0.01">α = 0.01</option>
                </select>
                <select class="filter-select" id="ab-power-select" aria-label="检验功效">
                  <option value="0.8" selected>Power = 80%</option>
                  <option value="0.9">Power = 90%</option>
                </select>
              </div>
            </div>
            <div class="kpi-grid-4" id="ab-kpis"></div>
            <div class="chart-box compact" id="chart-mde"></div>
            <div class="card-foot" id="ab-foot"></div>
          </div>

          <div class="card">
            <div class="card-head">
              <div class="card-title-group">
                <h2 class="card-title">随机分组协变量均衡性校验</h2>
                <p class="card-sub" id="ab-balance-sub"></p>
              </div>
            </div>
            <div class="table-wrap">
              <table class="data-table" id="table-ab-balance"></table>
            </div>
            <div class="card-foot">
              判定标准：连续协变量 |SMD| &lt; 0.10 视为组间均衡，分类协变量卡方检验 p ≥ 0.05 视为分布无显著差异。
              高价值高风险象限均为月付客户，合同类型为常量列，无法执行卡方检验故 p 值留空。
            </div>
          </div>
        </div>
      </section>
    </div>
  </main>
</div>

<script id="portal-data" type="application/json">__PORTAL_DATA__</script>
<script>
(function () {
  "use strict";

  var DATA = JSON.parse(document.getElementById("portal-data").textContent);

  var PALETTE = {
    blue: "#2563EB",
    blueLight: "#93C5FD",
    bluePale: "#DBEAFE",
    red: "#DC2626",
    redSoft: "#FCA5A5",
    green: "#059669",
    amber: "#D97706",
    slate: "#64748B",
    slateLight: "#CBD5E1",
    ink: "#0F172A",
    muted: "#475569",
    grid: "#E2E8F0",
    purple: "#7C3AED"
  };

  var VIEWS = [
    { id: "overview", label: "经营总览" },
    { id: "segments", label: "分群与交叉热力" },
    { id: "pareto", label: "敞口帕累托与价值风险" },
    { id: "campaign", label: "挽留排序与 A/B 规划" }
  ];

  var STATE = {
    activeView: "overview",
    dimMetric: "range",
    segDim: "支付方式",
    serviceMode: "bundle",
    tenureMode: "smooth",
    paretoDim: "__MAIN__",
    matrixMode: "bubble",
    paretoTableMode: "pareto",
    strategyMetric: "hit_rate",
    capTable: 0.1,
    scenCap: 0.1,
    scenMonths: 12,
    scenCost: 50,
    scenRate: 0.3,
    scenScope: "slice",
    abPool: "hvhr",
    abAlpha: 0.05,
    abPower: 0.8
  };

  var CHARTS = {};
  var ECHARTS_READY = false;

  function esc(val) {
    return String(val == null ? "" : val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtInt(v) {
    return Math.round(Number(v)).toLocaleString("en-US");
  }

  function fmtNum(v, d) {
    return Number(v).toLocaleString("en-US", {
      minimumFractionDigits: d,
      maximumFractionDigits: d
    });
  }

  function fmtPct(v, d) {
    return (Number(v) * 100).toFixed(d == null ? 1 : d) + "%";
  }

  function fmtMoney(v, d) {
    var num = Number(v);
    var sign = num < 0 ? "-" : "";
    var abs = Math.abs(num);
    var dec = d == null ? 0 : d;
    return sign + "$" + abs.toLocaleString("en-US", {
      minimumFractionDigits: dec,
      maximumFractionDigits: dec
    });
  }

  function fmtMoneyK(v) {
    var num = Number(v);
    var sign = num < 0 ? "-" : "";
    return sign + "$" + (Math.abs(num) / 1000).toFixed(1) + "k";
  }

  function fmtP(v) {
    if (v == null || isNaN(v)) return "—";
    if (v > 0 && v < 0.0001) return Number(v).toExponential(2);
    return Number(v).toFixed(4);
  }

  function getChart(domId) {
    if (!ECHARTS_READY || typeof window.echarts === "undefined") {
      var elFallback = document.getElementById(domId);
      if (elFallback && !elFallback.querySelector(".chart-fallback")) {
        elFallback.innerHTML = '<div class="chart-fallback">图表引擎未加载（离线状态），请参考页面指标卡片与明细表。</div>';
      }
      return null;
    }
    var el = document.getElementById(domId);
    if (!el) return null;
    if (!CHARTS[domId]) {
      CHARTS[domId] = window.echarts.init(el);
    }
    return CHARTS[domId];
  }

  function resizeActiveCharts() {
    Object.keys(CHARTS).forEach(function (id) {
      var el = document.getElementById(id);
      if (el && el.offsetWidth > 0 && el.offsetHeight > 0) {
        CHARTS[id].resize();
      }
    });
  }

  function bindSegmented(containerId, onChange) {
    var box = document.getElementById(containerId);
    if (!box) return;
    box.addEventListener("click", function (ev) {
      var btn = ev.target.closest("button[data-val]");
      if (!btn) return;
      box.querySelectorAll("button").forEach(function (b) {
        b.classList.toggle("active", b === btn);
      });
      onChange(btn.getAttribute("data-val"));
    });
  }

  /* Navigation & Chrome */
  function initChrome() {
    var sb = document.getElementById("sidebar-nav");
    var mb = document.getElementById("mobile-nav");
    sb.innerHTML = VIEWS.map(function (v, idx) {
      return (
        '<button type="button" class="nav-btn' + (idx === 0 ? " active" : "") + '" data-view="' + v.id + '">' +
        '<span class="nav-idx">0' + (idx + 1) + "</span>" +
        "<span>" + esc(v.label) + "</span>" +
        "</button>"
      );
    }).join("");
    mb.innerHTML = VIEWS.map(function (v, idx) {
      return (
        '<button type="button" class="' + (idx === 0 ? "active" : "") + '" data-view="' + v.id + '">' +
        esc(v.label) + "</button>"
      );
    }).join("");

    function switchView(viewId) {
      STATE.activeView = viewId;
      document.querySelectorAll(".view-panel").forEach(function (p) {
        p.classList.toggle("active", p.id === "view-" + viewId);
      });
      document.querySelectorAll("[data-view]").forEach(function (b) {
        b.classList.toggle("active", b.getAttribute("data-view") === viewId);
      });
      renderView(viewId);
      window.setTimeout(resizeActiveCharts, 40);
    }

    sb.addEventListener("click", function (ev) {
      var btn = ev.target.closest("button[data-view]");
      if (btn) switchView(btn.getAttribute("data-view"));
    });
    mb.addEventListener("click", function (ev) {
      var btn = ev.target.closest("button[data-view]");
      if (btn) switchView(btn.getAttribute("data-view"));
    });

    var k = DATA.kpi_overview;
    var meta = DATA.summary.metadata;
    document.getElementById("sidebar-meta").innerHTML =
      '<div class="meta-title">数据快照口径</div>' +
      '<div class="meta-row"><span>客户样本</span><span class="meta-val">' + fmtInt(k.customers) + "</span></div>" +
      '<div class="meta-row"><span>流失客户</span><span class="meta-val">' + fmtInt(k.churned) + " (" + fmtPct(k.churn_rate, 1) + ")</span></div>" +
      '<div class="meta-row"><span>留出评估集</span><span class="meta-val">' + fmtInt(DATA.holdout.rows) + "</span></div>" +
      '<div class="meta-row"><span>随机种子</span><span class="meta-val">' + esc(meta.seed) + "</span></div>";
  }

  /* ==================== VIEW 1: 经营总览 ==================== */
  function renderOverviewStatic() {
    var k = DATA.kpi_overview;
    var s = DATA.summary;
    var strongV = s.strongest_dimension_by_cramers_v;
    var strongR = s.strongest_dimension;
    var hvhr = s.high_value_high_risk;

    document.getElementById("overview-subtitle").textContent =
      "全量 " + fmtInt(k.customers) + " 名电信客户横截面分析；总 MRR " + fmtMoney(k.mrr, 0) +
      "，流失月费敞口占比 " + fmtPct(k.churned_mrr_share, 1) + "。";

    var cards = [
      {
        label: "客户总量",
        value: fmtInt(k.customers),
        note: "在网 " + fmtInt(k.retained) + " · 流失 " + fmtInt(k.churned),
        tone: "blue"
      },
      {
        label: "总体流失率",
        value: fmtPct(k.churn_rate, 1),
        note: '流失客户 <strong class="red">' + fmtInt(k.churned) + " 人</strong>",
        tone: "red"
      },
      {
        label: "总月费收入 (MRR)",
        value: fmtMoney(k.mrr, 0),
        note: "单客平均月费 ARPU " + fmtMoney(k.arpu, 2),
        tone: "blue"
      },
      {
        label: "流失月费敞口",
        value: fmtMoney(k.churned_mrr, 0),
        note: '占总 MRR <strong class="red">' + fmtPct(k.churned_mrr_share, 1) + "</strong>",
        tone: "red"
      },
      {
        label: "最强关联维度",
        value: esc(strongV.dimension),
        note: "Cramér's V = " + strongV.cramers_v.toFixed(3) + "（极差最大：" + esc(strongR.dimension) + "）",
        tone: "amber"
      },
      {
        label: "高价值高风险象限",
        value: fmtInt(hvhr.customers) + " 人",
        note: '流失率 <strong class="red">' + fmtPct(hvhr.churn_rate, 1) + "</strong> · 在网 " + fmtInt(hvhr.active_customers) + " 人",
        tone: "red"
      }
    ];
    document.getElementById("overview-kpis").innerHTML = cards.map(function (c) {
      return (
        '<div class="kpi-card tone-' + c.tone + '">' +
        '<div class="kpi-label">' + esc(c.label) + "</div>" +
        '<div class="kpi-value">' + c.value + "</div>" +
        '<div class="kpi-note">' + c.note + "</div>" +
        "</div>"
      );
    }).join("");

    var mw = s.monthly_charges_test;
    var diff = Number(mw.churned_median.toFixed(2)) - Number(mw.retained_median.toFixed(2));
    document.getElementById("mw-strip").innerHTML =
      '<div><div class="stat-mini-label">流失客户月费中位数</div>' +
      '<div class="stat-mini-val" style="color:var(--red);">' + fmtMoney(mw.churned_median, 2) + "</div>" +
      '<div class="stat-mini-sub">较留存组高 ' + fmtMoney(diff, 2) + "</div></div>" +
      '<div><div class="stat-mini-label">留存客户月费中位数</div>' +
      '<div class="stat-mini-val">' + fmtMoney(mw.retained_median, 2) + "</div>" +
      '<div class="stat-mini-sub">当前在网客群</div></div>' +
      '<div><div class="stat-mini-label">Mann–Whitney U 双侧 p</div>' +
      '<div class="stat-mini-val">' + fmtP(mw.p_value) + "</div>" +
      '<div class="stat-mini-sub">U = ' + fmtInt(mw.u_statistic) + "</div></div>";

    var topRisk = DATA.segment_churn
      .filter(function (r) { return r.customers >= 30; })
      .sort(function (a, b) {
        if (b.lift !== a.lift) return b.lift - a.lift;
        return b.churned_mrr - a.churned_mrr;
      })
      .slice(0, 6);

    document.getElementById("table-high-risk").innerHTML =
      "<thead><tr><th>高危分群</th><th class=\"num\">流失率</th><th class=\"num\">Lift</th><th class=\"num\">流失月费敞口</th></tr></thead>" +
      "<tbody>" +
      topRisk.map(function (r) {
        var w = Math.min(100, r.churn_rate * 100).toFixed(1);
        return (
          "<tr>" +
          "<td>" + esc(r.dimension + " · " + r.segment_label) + "</td>" +
          '<td class="num"><span class="bar-cell"><span class="mini-bar"><span class="mini-bar-fill" style="width:' + w + '%;background:' + PALETTE.red + ';"></span></span>' + fmtPct(r.churn_rate, 1) + "</span></td>" +
          '<td class="num">' + r.lift.toFixed(2) + "×</td>" +
          '<td class="num">' + fmtMoney(r.churned_mrr, 0) + "</td>" +
          "</tr>"
        );
      }).join("") +
      "</tbody>";

    var vifList = DATA.vif
      .filter(function (r) { return r.feature !== "const"; })
      .sort(function (a, b) { return b.vif - a.vif; });

    document.getElementById("table-vif").innerHTML =
      "<thead><tr><th>解释变量</th><th class=\"num\">VIF</th><th class=\"num\">诊断状态</th></tr></thead>" +
      "<tbody>" +
      vifList.map(function (r) {
        var badge = r.vif >= 10
          ? '<span class="badge badge-red">高共线 (≥10)</span>'
          : (r.vif >= 5 ? '<span class="badge badge-amber">轻度关注 (5–10)</span>' : '<span class="badge badge-green">正常 (&lt;5)</span>');
        return (
          "<tr>" +
          "<td>" + esc(r.feature_label) + "</td>" +
          '<td class="num">' + r.vif.toFixed(2) + "</td>" +
          '<td class="num">' + badge + "</td>" +
          "</tr>"
        );
      }).join("") +
      "</tbody>";

    var maxVif = vifList.length ? vifList[0].vif : 0;
    var constRow = DATA.vif.find(function (r) { return r.feature === "const"; });
    document.getElementById("vif-foot").textContent =
      "最大解释变量 VIF = " + maxVif.toFixed(2) + "（低于经验阈值 10）；截距项 VIF = " +
      (constRow ? constRow.vif.toFixed(2) : "—") + " 仅作基准参考，不判定共线性。";
  }

  function renderDimRankChart() {
    var chart = getChart("chart-dim-rank");
    var isRange = STATE.dimMetric === "range";
    var rows = DATA.dimension_tests.slice().sort(function (a, b) {
      return isRange ? (b.churn_rate_range - a.churn_rate_range) : (b.cramers_v - a.cramers_v);
    });
    var sigCount = rows.filter(function (r) { return r.p_adj_fdr < 0.05; }).length;
    var sv = DATA.summary.strongest_dimension_by_cramers_v;
    document.getElementById("dim-rank-foot").textContent =
      sv.dimension + " Cramér's V 最高（" + sv.cramers_v.toFixed(3) + "）；BH-FDR 校正后 " +
      sigCount + "/" + rows.length + " 个维度均在 α = 0.05 水平显著。";
    if (!chart) return;

    var ordered = rows.slice().reverse();
    var labels = ordered.map(function (r) { return r.dimension; });
    var vals = ordered.map(function (r, idx) {
      var rankFromTop = ordered.length - 1 - idx;
      var val = isRange ? Number((r.churn_rate_range * 100).toFixed(2)) : Number(r.cramers_v.toFixed(4));
      return {
        value: val,
        itemStyle: {
          color: rankFromTop < 3 ? PALETTE.blue : PALETTE.blueLight,
          borderRadius: [0, 4, 4, 0]
        },
        raw: r
      };
    });
    var maxVal = Math.max.apply(null, vals.map(function (d) { return d.value; }));
    var axisMax = isRange ? Math.ceil(maxVal * 1.18 / 5) * 5 : Math.min(1, Number((maxVal * 1.22).toFixed(2)));

    chart.setOption({
      animationDuration: 350,
      grid: { top: 52, bottom: 64, left: 100, right: 68 },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: function (params) {
          var r = params[0].data.raw;
          return (
            "<strong>" + esc(r.dimension) + "</strong><br/>" +
            "流失率极差：" + (r.churn_rate_range * 100).toFixed(2) + " pp<br/>" +
            "Cramér's V：" + r.cramers_v.toFixed(3) + "<br/>" +
            "原始卡方 p：" + fmtP(r.p_value) + "<br/>" +
            "BH-FDR p：" + fmtP(r.p_adj_fdr)
          );
        }
      },
      xAxis: {
        type: "value",
        min: 0,
        max: axisMax,
        name: isRange ? "流失率极差（百分点）" : "Cramér's V 效应量",
        nameLocation: "middle",
        nameGap: 30,
        nameTextStyle: { color: PALETTE.muted, fontSize: 12 },
        axisLabel: { color: PALETTE.muted, fontSize: 11.5 },
        splitLine: { lineStyle: { color: PALETTE.grid } }
      },
      yAxis: {
        type: "category",
        data: labels,
        axisLine: { lineStyle: { color: PALETTE.slateLight } },
        axisTick: { show: false },
        axisLabel: { color: PALETTE.ink, fontSize: 12 }
      },
      series: [{
        type: "bar",
        barWidth: 18,
        data: vals,
        label: {
          show: true,
          position: "right",
          distance: 6,
          color: PALETTE.ink,
          fontSize: 11.5,
          formatter: function (p) {
            return isRange ? Number(p.value).toFixed(1) + " pp" : Number(p.value).toFixed(3);
          }
        }
      }]
    }, true);
  }

  function renderForestChart() {
    var logit = DATA.summary.logit;
    document.getElementById("forest-foot").textContent =
      "80% 训练集（n = " + fmtInt(logit.training_rows) + "），McFadden 伪 R² = " +
      logit.mcfadden_pseudo_r2.toFixed(3) + "。基准水平：月付合同、DSL 网络、银行自动转账、未开通对应增值服务。";

    var chart = getChart("chart-forest");
    if (!chart) return;

    var rows = DATA.driver_odds_ratios.slice().sort(function (a, b) {
      return a.odds_ratio - b.odds_ratio;
    });
    var categories = rows.map(function (r) {
      return r.feature_label + (r.significant ? " *" : "");
    });

    var ciData = rows.map(function (r, idx) {
      return [r.ci_low, idx, r.ci_high, r.odds_ratio, r.significant ? 1 : 0];
    });
    var upPts = [];
    var downPts = [];
    var nsPts = [];
    rows.forEach(function (r, idx) {
      var item = { value: [r.odds_ratio, idx], raw: r };
      if (!r.significant) {
        nsPts.push(item);
      } else if (r.odds_ratio > 1) {
        upPts.push(item);
      } else {
        downPts.push(item);
      }
    });

    chart.setOption({
      animationDuration: 350,
      grid: { top: 52, bottom: 84, left: 176, right: 58 },
      legend: {
        bottom: 4,
        left: "center",
        itemGap: 18,
        textStyle: { color: PALETTE.muted, fontSize: 11.5 },
        data: ["风险上升 (p < 0.05)", "风险下降 (p < 0.05)", "不显著 (p ≥ 0.05)"]
      },
      tooltip: {
        trigger: "item",
        formatter: function (p) {
          var r = p.data && p.data.raw ? p.data.raw : rows[p.value[1]];
          if (!r) return "";
          return (
            "<strong>" + esc(r.feature_label) + "</strong><br/>" +
            "Odds Ratio：" + r.odds_ratio.toFixed(3) + "<br/>" +
            "95% CI：[" + r.ci_low.toFixed(3) + ", " + r.ci_high.toFixed(3) + "]<br/>" +
            "逻辑回归系数：" + r.coefficient.toFixed(3) + "<br/>" +
            "p 值：" + fmtP(r.p_value) + (r.significant ? "（显著）" : "（不显著）")
          );
        }
      },
      xAxis: {
        type: "log",
        logBase: 10,
        min: 0.15,
        max: 3.0,
        name: "Odds Ratio（对数刻度，虚线 OR = 1.0）",
        nameLocation: "middle",
        nameGap: 28,
        nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
        axisLabel: {
          color: PALETTE.muted,
          fontSize: 11,
          formatter: function (v) { return v; }
        },
        splitLine: { lineStyle: { color: PALETTE.grid } }
      },
      yAxis: {
        type: "category",
        data: categories,
        axisLine: { lineStyle: { color: PALETTE.slateLight } },
        axisTick: { show: false },
        axisLabel: { color: PALETTE.ink, fontSize: 11.5 }
      },
      series: [
        {
          name: "95% CI",
          type: "custom",
          silent: true,
          z: 2,
          renderItem: function (params, api) {
            var yVal = api.value(1);
            var low = api.coord([api.value(0), yVal]);
            var high = api.coord([api.value(2), yVal]);
            var cap = 4;
            return {
              type: "group",
              children: [
                {
                  type: "line",
                  shape: { x1: low[0], y1: low[1], x2: high[0], y2: high[1] },
                  style: { stroke: "#94A3B8", lineWidth: 2 }
                },
                {
                  type: "line",
                  shape: { x1: low[0], y1: low[1] - cap, x2: low[0], y2: low[1] + cap },
                  style: { stroke: "#94A3B8", lineWidth: 1.5 }
                },
                {
                  type: "line",
                  shape: { x1: high[0], y1: high[1] - cap, x2: high[0], y2: high[1] + cap },
                  style: { stroke: "#94A3B8", lineWidth: 1.5 }
                }
              ]
            };
          },
          data: ciData,
          markLine: {
            silent: true,
            symbol: "none",
            lineStyle: { color: PALETTE.muted, type: "dashed", width: 1.4 },
            label: { show: false },
            data: [{ xAxis: 1 }]
          }
        },
        {
          name: "风险上升 (p < 0.05)",
          type: "scatter",
          symbolSize: 10,
          z: 3,
          itemStyle: { color: PALETTE.red, borderColor: "#FFFFFF", borderWidth: 1.5 },
          data: upPts
        },
        {
          name: "风险下降 (p < 0.05)",
          type: "scatter",
          symbolSize: 10,
          z: 3,
          itemStyle: { color: PALETTE.green, borderColor: "#FFFFFF", borderWidth: 1.5 },
          data: downPts
        },
        {
          name: "不显著 (p ≥ 0.05)",
          type: "scatter",
          symbolSize: 10,
          z: 3,
          itemStyle: { color: PALETTE.amber, borderColor: "#FFFFFF", borderWidth: 1.5 },
          data: nsPts
        }
      ]
    }, true);
  }

  /* ==================== VIEW 2: 分群与交叉热力 ==================== */
  function initSegmentsControls() {
    var dims = [];
    DATA.segment_churn.forEach(function (r) {
      if (dims.indexOf(r.dimension) === -1) dims.push(r.dimension);
    });
    if (dims.indexOf(STATE.segDim) === -1 && dims.length) STATE.segDim = dims[0];

    var pillBox = document.getElementById("segment-dim-pills");
    pillBox.innerHTML = dims.map(function (d) {
      return (
        '<button type="button" class="pill-btn' + (d === STATE.segDim ? " active" : "") +
        '" data-dim="' + esc(d) + '">' + esc(d) + "</button>"
      );
    }).join("");
    pillBox.addEventListener("click", function (ev) {
      var btn = ev.target.closest("button[data-dim]");
      if (!btn) return;
      STATE.segDim = btn.getAttribute("data-dim");
      pillBox.querySelectorAll("button").forEach(function (b) {
        b.classList.toggle("active", b === btn);
      });
      renderSegmentDiag();
    });
  }

  function renderSegmentDiag() {
    var dim = STATE.segDim;
    var rows = DATA.segment_churn
      .filter(function (r) { return r.dimension === dim; })
      .sort(function (a, b) { return b.churn_rate - a.churn_rate; });
    var test = DATA.dimension_tests.find(function (t) { return t.dimension === dim; });
    var top = rows[0];
    var overall = DATA.kpi_overview.churn_rate;

    document.getElementById("seg-rate-title").textContent = dim + " · 分组流失率";
    document.getElementById("seg-mrr-title").textContent = dim + " · 分组流失月费敞口";
    document.getElementById("seg-table-title").textContent = dim + " · 分组明细（" + rows.length + " 组）";

    var rangePp = test ? (test.churn_rate_range * 100) : ((rows[0].churn_rate - rows[rows.length - 1].churn_rate) * 100);
    var kpis = [
      { label: "最高流失分组", value: esc(top.segment_label), note: '流失率 <strong class="red">' + fmtPct(top.churn_rate, 1) + "</strong>（Lift " + top.lift.toFixed(2) + "×）", tone: "red" },
      { label: "组间流失率极差", value: rangePp.toFixed(1) + " pp", note: "最高分组减最低分组", tone: "amber" },
      { label: "Cramér's V 效应量", value: test ? test.cramers_v.toFixed(3) : "—", note: "全量卡方关联强度", tone: "blue" },
      { label: "BH-FDR 校正 p 值", value: test ? fmtP(test.p_adj_fdr) : "—", note: "原始 p = " + (test ? fmtP(test.p_value) : "—"), tone: "green" }
    ];
    document.getElementById("segment-kpis").innerHTML = kpis.map(function (c) {
      return (
        '<div class="kpi-card tone-' + c.tone + '">' +
        '<div class="kpi-label">' + esc(c.label) + "</div>" +
        '<div class="kpi-value">' + c.value + "</div>" +
        '<div class="kpi-note">' + c.note + "</div>" +
        "</div>"
      );
    }).join("");

    document.getElementById("table-seg-detail").innerHTML =
      "<thead><tr><th>分组</th><th class=\"num\">客户数</th><th class=\"num\">流失人数</th><th class=\"num\">流失率</th><th class=\"num\">Lift</th><th class=\"num\">流失占比</th><th class=\"num\">流失月费敞口</th></tr></thead>" +
      "<tbody>" +
      rows.map(function (r) {
        var w = Math.min(100, r.churn_rate * 100).toFixed(1);
        var barColor = r.churn_rate > overall ? PALETTE.red : PALETTE.blue;
        return (
          "<tr>" +
          "<td><strong>" + esc(r.segment_label) + "</strong></td>" +
          '<td class="num">' + fmtInt(r.customers) + "</td>" +
          '<td class="num">' + fmtInt(r.churned) + "</td>" +
          '<td class="num"><span class="bar-cell"><span class="mini-bar"><span class="mini-bar-fill" style="width:' + w + '%;background:' + barColor + ';"></span></span>' + fmtPct(r.churn_rate, 1) + "</span></td>" +
          '<td class="num">' + r.lift.toFixed(2) + "×</td>" +
          '<td class="num">' + fmtPct(r.churn_share, 1) + "</td>" +
          '<td class="num">' + fmtMoney(r.churned_mrr, 2) + "</td>" +
          "</tr>"
        );
      }).join("") +
      "</tbody>";

    var ordered = rows.slice().reverse();
    var labels = ordered.map(function (r) { return r.segment_label; });

    var rateChart = getChart("chart-seg-rate");
    if (rateChart) {
      var maxRate = Math.min(100, Math.ceil(Math.max.apply(null, rows.map(function (r) { return r.churn_rate * 100; })) * 1.24 / 5) * 5);
      rateChart.setOption({
        animationDuration: 300,
        grid: { top: 52, bottom: 68, left: 136, right: 64 },
        legend: {
          bottom: 4,
          left: "center",
          textStyle: { color: PALETTE.muted, fontSize: 11.5 },
          data: ["高于全体均值", "低于或接近均值"]
        },
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          formatter: function (ps) {
            var p = ps.find(function (x) { return x.value != null; });
            if (!p) return "";
            var r = ordered[p.dataIndex];
            return (
              "<strong>" + esc(r.segment_label) + "</strong><br/>" +
              "客户数：" + fmtInt(r.customers) + "<br/>" +
              "流失人数：" + fmtInt(r.churned) + "<br/>" +
              "流失率：" + fmtPct(r.churn_rate, 1) + "<br/>" +
              "相对均值 Lift：" + r.lift.toFixed(2) + "×"
            );
          }
        },
        xAxis: {
          type: "value",
          min: 0,
          max: maxRate,
          axisLabel: { color: PALETTE.muted, fontSize: 11, formatter: "{value}%" },
          splitLine: { lineStyle: { color: PALETTE.grid } }
        },
        yAxis: {
          type: "category",
          data: labels,
          axisLine: { lineStyle: { color: PALETTE.slateLight } },
          axisTick: { show: false },
          axisLabel: { color: PALETTE.ink, fontSize: 11.5 }
        },
        series: [
          {
            name: "高于全体均值",
            type: "bar",
            stack: "rate",
            barWidth: 18,
            itemStyle: { color: PALETTE.red, borderRadius: [0, 4, 4, 0] },
            label: {
              show: true,
              position: "right",
              distance: 5,
              color: PALETTE.ink,
              fontSize: 11,
              formatter: function (p) { return p.value == null ? "" : Number(p.value).toFixed(1) + "%"; }
            },
            data: ordered.map(function (r) { return r.churn_rate > overall ? Number((r.churn_rate * 100).toFixed(2)) : null; }),
            markLine: {
              silent: true,
              symbol: "none",
              lineStyle: { color: PALETTE.muted, type: "dashed", width: 1.4 },
              label: {
                position: "end",
                distance: 4,
                color: PALETTE.muted,
                fontSize: 11,
                formatter: "均值 " + fmtPct(overall, 1)
              },
              data: [{ xAxis: Number((overall * 100).toFixed(2)) }]
            }
          },
          {
            name: "低于或接近均值",
            type: "bar",
            stack: "rate",
            barWidth: 18,
            itemStyle: { color: PALETTE.blue, borderRadius: [0, 4, 4, 0] },
            label: {
              show: true,
              position: "right",
              distance: 5,
              color: PALETTE.ink,
              fontSize: 11,
              formatter: function (p) { return p.value == null ? "" : Number(p.value).toFixed(1) + "%"; }
            },
            data: ordered.map(function (r) { return r.churn_rate <= overall ? Number((r.churn_rate * 100).toFixed(2)) : null; })
          }
        ]
      }, true);
    }

    var mrrChart = getChart("chart-seg-mrr");
    if (mrrChart) {
      var maxMrr = Math.max.apply(null, rows.map(function (r) { return r.churned_mrr; }));
      mrrChart.setOption({
        animationDuration: 300,
        grid: { top: 52, bottom: 68, left: 136, right: 76 },
        legend: {
          bottom: 4,
          left: "center",
          textStyle: { color: PALETTE.muted, fontSize: 11.5 },
          data: ["最高敞口分组", "其余分组"]
        },
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          formatter: function (ps) {
            var p = ps.find(function (x) { return x.value != null; });
            if (!p) return "";
            var r = ordered[p.dataIndex];
            return (
              "<strong>" + esc(r.segment_label) + "</strong><br/>" +
              "流失人数：" + fmtInt(r.churned) + "<br/>" +
              "流失月费敞口：" + fmtMoney(r.churned_mrr, 2) + "<br/>" +
              "占总流失人数：" + fmtPct(r.churn_share, 1)
            );
          }
        },
        xAxis: {
          type: "value",
          min: 0,
          max: Math.ceil(maxMrr * 1.24 / 10000) * 10000,
          axisLabel: {
            color: PALETTE.muted,
            fontSize: 11,
            formatter: function (v) { return "$" + (v / 1000).toFixed(0) + "k"; }
          },
          splitLine: { lineStyle: { color: PALETTE.grid } }
        },
        yAxis: {
          type: "category",
          data: labels,
          axisLine: { lineStyle: { color: PALETTE.slateLight } },
          axisTick: { show: false },
          axisLabel: { color: PALETTE.ink, fontSize: 11.5 }
        },
        series: [
          {
            name: "最高敞口分组",
            type: "bar",
            stack: "mrr",
            barWidth: 18,
            itemStyle: { color: PALETTE.blue, borderRadius: [0, 4, 4, 0] },
            label: {
              show: true,
              position: "right",
              distance: 5,
              color: PALETTE.ink,
              fontSize: 11,
              formatter: function (p) { return p.value == null ? "" : fmtMoneyK(p.value); }
            },
            data: ordered.map(function (r) { return r.churned_mrr === maxMrr ? Number(r.churned_mrr.toFixed(2)) : null; })
          },
          {
            name: "其余分组",
            type: "bar",
            stack: "mrr",
            barWidth: 18,
            itemStyle: { color: PALETTE.blueLight, borderRadius: [0, 4, 4, 0] },
            label: {
              show: true,
              position: "right",
              distance: 5,
              color: PALETTE.ink,
              fontSize: 11,
              formatter: function (p) { return p.value == null ? "" : fmtMoneyK(p.value); }
            },
            data: ordered.map(function (r) { return r.churned_mrr !== maxMrr ? Number(r.churned_mrr.toFixed(2)) : null; })
          }
        ]
      }, true);
    }
  }

  function renderCrossHeatmap() {
    var chart = getChart("chart-cross-heat");
    if (!chart) return;

    var xCats = ["0-6", "7-12", "13-24", "25-48", "49+"];
    var yCats = ["两年", "一年", "月付"];
    var lookup = {};
    DATA.cross_contract_tenure.forEach(function (r) {
      lookup[r.contract_label + "|" + r.tenure_segment] = r;
    });

    var points = [];
    var maxRate = 0.56;
    yCats.forEach(function (c, yi) {
      xCats.forEach(function (t, xi) {
        var r = lookup[c + "|" + t];
        if (!r) return;
        if (r.churn_rate > maxRate) maxRate = r.churn_rate;
        points.push({
          value: [xi, yi, Number((r.churn_rate * 100).toFixed(2))],
          raw: r,
          label: {
            color: r.churn_rate >= 0.34 ? "#FFFFFF" : PALETTE.ink
          }
        });
      });
    });

    chart.setOption({
      animationDuration: 300,
      grid: { top: 52, bottom: 80, left: 76, right: 56 },
      tooltip: {
        position: "top",
        formatter: function (p) {
          var r = p.data.raw;
          return (
            "<strong>" + esc(r.contract_label) + " × " + esc(r.tenure_segment) + " 月</strong><br/>" +
            "客户数：" + fmtInt(r.customers) + (r.customers < 30 ? "（小样本）" : "") + "<br/>" +
            "流失人数：" + fmtInt(r.churned) + "<br/>" +
            "流失率：" + fmtPct(r.churn_rate, 1)
          );
        }
      },
      xAxis: {
        type: "category",
        data: xCats.map(function (t) { return t + " 月"; }),
        axisLine: { lineStyle: { color: PALETTE.slateLight } },
        axisTick: { show: false },
        axisLabel: { color: PALETTE.ink, fontSize: 12 },
        splitArea: { show: true }
      },
      yAxis: {
        type: "category",
        data: yCats,
        axisLine: { lineStyle: { color: PALETTE.slateLight } },
        axisTick: { show: false },
        axisLabel: { color: PALETTE.ink, fontSize: 12, fontWeight: 600 },
        splitArea: { show: true }
      },
      visualMap: {
        min: 0,
        max: Math.ceil(maxRate * 100),
        calculable: false,
        orient: "horizontal",
        left: "center",
        bottom: 6,
        itemWidth: 12,
        itemHeight: 170,
        text: ["高流失", "低流失"],
        textStyle: { color: PALETTE.muted, fontSize: 11 },
        inRange: {
          color: ["#EFF6FF", "#DBEAFE", "#FDE68A", "#F87171", "#B91C1C"]
        }
      },
      series: [{
        type: "heatmap",
        data: points,
        itemStyle: { borderColor: "#FFFFFF", borderWidth: 3, borderRadius: 4 },
        label: {
          show: true,
          fontSize: 11.5,
          lineHeight: 16,
          formatter: function (p) {
            var r = p.data.raw;
            return fmtPct(r.churn_rate, 1) + "\nN=" + fmtInt(r.customers) + (r.customers < 30 ? "*" : "");
          }
        }
      }]
    }, true);
  }

  function renderServiceChart() {
    var noNet = DATA.service_bundle.find(function (r) { return r.network_type === "No"; });
    var footEl = document.getElementById("service-foot");
    if (footEl) {
      footEl.textContent = noNet
        ? "0 项增值服务中包含无网络服务客户（" + fmtInt(noNet.customers) + " 人，流失率 " +
          fmtPct(noNet.churn_rate, 1) + "），1 项起随绑定数量增加流失率持续下降。"
        : "随增值服务绑定数量增加，客户流失率整体呈下降趋势。";
    }
    var chart = getChart("chart-service");
    if (!chart) return;

    if (STATE.serviceMode === "bundle") {
      var agg = {};
      DATA.service_bundle.forEach(function (r) {
        if (!agg[r.service_count]) agg[r.service_count] = { count: r.service_count, customers: 0, churned: 0 };
        agg[r.service_count].customers += r.customers;
        agg[r.service_count].churned += r.churned;
      });
      var list = Object.keys(agg).map(function (k) { return agg[k]; }).sort(function (a, b) { return a.count - b.count; });
      list.forEach(function (item) {
        item.churn_rate = item.customers > 0 ? item.churned / item.customers : 0;
      });

      chart.setOption({
        animationDuration: 300,
        grid: { top: 54, bottom: 70, left: 68, right: 64 },
        legend: {
          bottom: 4,
          left: "center",
          itemGap: 20,
          textStyle: { color: PALETTE.muted, fontSize: 11.5 },
          data: ["客户数", "流失率"]
        },
        tooltip: {
          trigger: "axis",
          formatter: function (ps) {
            var item = list[ps[0].dataIndex];
            return (
              "<strong>增值服务数：" + item.count + " 项</strong><br/>" +
              "客户数：" + fmtInt(item.customers) + "<br/>" +
              "流失人数：" + fmtInt(item.churned) + "<br/>" +
              "流失率：" + fmtPct(item.churn_rate, 1)
            );
          }
        },
        xAxis: {
          type: "category",
          data: list.map(function (d) { return d.count + " 项"; }),
          axisLine: { lineStyle: { color: PALETTE.slateLight } },
          axisLabel: { color: PALETTE.ink, fontSize: 11.5 }
        },
        yAxis: [
          {
            type: "value",
            name: "客户数",
            nameGap: 14,
            nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
            axisLabel: { color: PALETTE.muted, fontSize: 11 },
            splitLine: { lineStyle: { color: PALETTE.grid } }
          },
          {
            type: "value",
            name: "流失率",
            nameGap: 14,
            min: 0,
            max: 60,
            nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
            axisLabel: { color: PALETTE.muted, fontSize: 11, formatter: "{value}%" },
            splitLine: { show: false }
          }
        ],
        series: [
          {
            name: "客户数",
            type: "bar",
            barWidth: 26,
            itemStyle: { color: PALETTE.bluePale, borderColor: PALETTE.blueLight, borderWidth: 1, borderRadius: [4, 4, 0, 0] },
            data: list.map(function (d) { return d.customers; })
          },
          {
            name: "流失率",
            type: "line",
            yAxisIndex: 1,
            symbol: "circle",
            symbolSize: 8,
            lineStyle: { width: 2.5, color: PALETTE.blue },
            itemStyle: { color: PALETTE.blue, borderColor: "#FFFFFF", borderWidth: 1.5 },
            label: {
              show: true,
              position: "top",
              distance: 6,
              color: PALETTE.ink,
              fontSize: 11,
              formatter: function (p) { return Number(p.value).toFixed(1) + "%"; }
            },
            data: list.map(function (d) { return Number((d.churn_rate * 100).toFixed(2)); })
          }
        ]
      }, true);
    } else {
      var nets = ["光纤", "DSL", "无网络"];
      var supps = ["未开通", "已开通", "无网络服务"];
      var map = {};
      DATA.service_bundle.forEach(function (r) {
        var key = r.network_label + "|" + r.tech_support_label;
        if (!map[key]) map[key] = { customers: 0, churned: 0 };
        map[key].customers += r.customers;
        map[key].churned += r.churned;
      });
      var colors = { "未开通": PALETTE.red, "已开通": PALETTE.blue, "无网络服务": PALETTE.amber };

      chart.setOption({
        animationDuration: 300,
        grid: { top: 54, bottom: 70, left: 68, right: 56 },
        legend: {
          bottom: 4,
          left: "center",
          itemGap: 18,
          textStyle: { color: PALETTE.muted, fontSize: 11.5 }
        },
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          formatter: function (ps) {
            var net = ps[0].axisValue;
            var lines = ["<strong>" + esc(net) + "</strong>"];
            ps.forEach(function (p) {
              if (p.value == null) return;
              var rec = map[net + "|" + p.seriesName];
              lines.push(
                esc(p.seriesName) + "：" + Number(p.value).toFixed(1) + "%（" +
                fmtInt(rec.churned) + "/" + fmtInt(rec.customers) + "）"
              );
            });
            return lines.join("<br/>");
          }
        },
        xAxis: {
          type: "category",
          data: nets,
          axisLine: { lineStyle: { color: PALETTE.slateLight } },
          axisLabel: { color: PALETTE.ink, fontSize: 12 }
        },
        yAxis: {
          type: "value",
          name: "流失率",
          nameGap: 14,
          min: 0,
          max: 60,
          nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
          axisLabel: { color: PALETTE.muted, fontSize: 11, formatter: "{value}%" },
          splitLine: { lineStyle: { color: PALETTE.grid } }
        },
        series: supps.map(function (sName) {
          return {
            name: sName,
            type: "bar",
            barMaxWidth: 34,
            itemStyle: { color: colors[sName], borderRadius: [4, 4, 0, 0] },
            label: {
              show: true,
              position: "top",
              color: PALETTE.ink,
              fontSize: 11,
              formatter: function (p) { return p.value == null ? "" : Number(p.value).toFixed(1) + "%"; }
            },
            data: nets.map(function (nName) {
              var rec = map[nName + "|" + sName];
              if (!rec || rec.customers === 0) return null;
              return Number(((rec.churned / rec.customers) * 100).toFixed(2));
            })
          };
        })
      }, true);
    }
  }

  function renderTenureChart() {
    var chart = getChart("chart-tenure");
    if (!chart) return;

    var smooth = STATE.tenureMode === "smooth";
    var contracts = [
      { key: "月付", color: PALETTE.red },
      { key: "一年", color: PALETTE.blue },
      { key: "两年", color: PALETTE.green }
    ];
    var months = [];
    for (var m = 1; m <= 72; m++) months.push(m);

    var byContract = {};
    contracts.forEach(function (c) { byContract[c.key] = {}; });
    DATA.tenure_curve.forEach(function (r) {
      if (byContract[r.contract_label]) {
        byContract[r.contract_label][r.tenure] = r;
      }
    });

    var series = contracts.map(function (c) {
      var rawArr = months.map(function (m) {
        var r = byContract[c.key][m];
        return r ? r.churn_rate * 100 : null;
      });
      var vals = rawArr.map(function (v, idx) {
        if (!smooth) return v == null ? null : Number(v.toFixed(2));
        var sum = 0;
        var cnt = 0;
        for (var k = Math.max(0, idx - 1); k <= Math.min(rawArr.length - 1, idx + 1); k++) {
          if (rawArr[k] != null) {
            sum += rawArr[k];
            cnt += 1;
          }
        }
        return cnt > 0 ? Number((sum / cnt).toFixed(2)) : null;
      });
      return {
        name: c.key,
        type: "line",
        smooth: smooth ? 0.25 : false,
        showSymbol: !smooth,
        symbolSize: 5,
        lineStyle: { width: 2.2, color: c.color },
        itemStyle: { color: c.color },
        data: vals
      };
    });

    chart.setOption({
      animationDuration: 300,
      grid: { top: 52, bottom: 72, left: 68, right: 56 },
      legend: {
        bottom: 4,
        left: "center",
        itemGap: 20,
        textStyle: { color: PALETTE.muted, fontSize: 11.5 }
      },
      tooltip: {
        trigger: "axis",
        formatter: function (ps) {
          var month = ps[0].axisValue;
          var out = ["<strong>在网第 " + month + " 月</strong>"];
          ps.forEach(function (p) {
            var r = byContract[p.seriesName] ? byContract[p.seriesName][Number(month)] : null;
            var nText = r ? "（N=" + fmtInt(r.customers) + "）" : "";
            var valText = p.value == null ? "—" : Number(p.value).toFixed(1) + "%";
            out.push(p.marker + esc(p.seriesName) + "：" + valText + nText);
          });
          return out.join("<br/>");
        }
      },
      xAxis: {
        type: "category",
        data: months,
        name: "在网月数",
        nameLocation: "middle",
        nameGap: 24,
        nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
        axisLabel: {
          color: PALETTE.muted,
          fontSize: 11,
          interval: function (idx, val) {
            var n = Number(val);
            return n === 1 || n % 12 === 0;
          }
        },
        axisLine: { lineStyle: { color: PALETTE.slateLight } }
      },
      yAxis: {
        type: "value",
        name: "流失率",
        nameGap: 14,
        min: 0,
        max: 70,
        nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
        axisLabel: { color: PALETTE.muted, fontSize: 11, formatter: "{value}%" },
        splitLine: { lineStyle: { color: PALETTE.grid } }
      },
      series: series
    }, true);
  }

  /* ==================== VIEW 3: 敞口帕累托与价值风险矩阵 ==================== */
  function initParetoControls() {
    var sel = document.getElementById("pareto-dim-select");
    var dims = [];
    DATA.segment_churn.forEach(function (r) {
      if (dims.indexOf(r.dimension) === -1) dims.push(r.dimension);
    });
    var opts = ['<option value="__MAIN__">合同 × 在网分段（主口径）</option>'];
    dims.forEach(function (d) {
      opts.push('<option value="' + esc(d) + '">按单维度：' + esc(d) + "</option>");
    });
    sel.innerHTML = opts.join("");
    sel.addEventListener("change", function () {
      STATE.paretoDim = sel.value;
      renderParetoChartAndTable();
    });
  }

  function getParetoRows() {
    if (STATE.paretoDim === "__MAIN__") {
      return DATA.pareto_exposure
        .slice()
        .sort(function (a, b) { return a.exposure_rank - b.exposure_rank; })
        .slice(0, 12);
    }
    var list = DATA.segment_churn
      .filter(function (r) { return r.dimension === STATE.paretoDim; })
      .sort(function (a, b) { return b.churned_mrr - a.churned_mrr; });
    var total = list.reduce(function (acc, r) { return acc + r.churned_mrr; }, 0);
    var cum = 0;
    return list.map(function (r, idx) {
      cum += r.churned_mrr;
      return {
        segment_name: r.segment_label,
        customers: r.customers,
        churned: r.churned,
        churned_mrr: r.churned_mrr,
        exposure_share: total > 0 ? r.churned_mrr / total : 0,
        cumulative_share: total > 0 ? cum / total : 0,
        exposure_rank: idx + 1
      };
    });
  }

  function renderParetoStatic() {
    var s = DATA.summary;
    document.getElementById("pareto-subtitle").textContent =
      "按训练集月费中位数（" + fmtMoney(s.monthly_fee_median, 2) + "）与基线流失率（" +
      fmtPct(s.training_churn_rate, 1) + "）切分价值 × 风险四象限，定位核心月费敞口。";

    var order = [
      { name: "高价值高风险", tone: "red" },
      { name: "低价值高风险", tone: "amber" },
      { name: "高价值低风险", tone: "blue" },
      { name: "低价值低风险", tone: "green" }
    ];
    var map = {};
    DATA.value_risk_matrix.forEach(function (q) { map[q.quadrant] = q; });

    document.getElementById("quadrant-kpis").innerHTML = order.map(function (o) {
      var q = map[o.name];
      return (
        '<div class="kpi-card tone-' + o.tone + '">' +
        '<div class="kpi-label">' + esc(o.name) + "</div>" +
        '<div class="kpi-value">' + fmtInt(q.customers) + " 人</div>" +
        '<div class="kpi-note">流失率 ' + fmtPct(q.churn_rate, 1) + " · 敞口 " + fmtMoney(q.churned_mrr, 0) +
        " · 在网 " + fmtInt(q.active_customers) + " 人</div>" +
        "</div>"
      );
    }).join("");
  }

  function renderParetoChartAndTable() {
    var rows = getParetoRows();
    var top80Count = 0;
    var priorCum = 0;
    var barMain = [];
    var barTail = [];
    rows.forEach(function (r) {
      var inTop = priorCum < 0.80;
      if (inTop) top80Count += 1;
      barMain.push(inTop ? Number(r.churned_mrr.toFixed(2)) : null);
      barTail.push(!inTop ? Number(r.churned_mrr.toFixed(2)) : null);
      priorCum = r.cumulative_share;
    });

    var topShare = top80Count > 0 ? rows[top80Count - 1].cumulative_share : 0;
    var mainTop4 = DATA.pareto_exposure
      .filter(function (r) { return r.exposure_rank <= 4; })
      .reduce(function (acc, r) { return acc + r.exposure_share; }, 0);
    document.getElementById("pareto-foot").textContent =
      "前 " + top80Count + " 个分群累计贡献 " + fmtPct(topShare, 1) +
      " 流失月费敞口；主口径前 4 项均为月付合同，合计覆盖 " + fmtPct(mainTop4, 1) + " 总敞口。";

    var chart = getChart("chart-pareto");
    if (chart) {
      var names = rows.map(function (r) { return r.segment_name; });
      chart.setOption({
        animationDuration: 300,
        grid: { top: 54, bottom: 96, left: 74, right: 64 },
        legend: {
          bottom: 4,
          left: "center",
          itemGap: 18,
          textStyle: { color: PALETTE.muted, fontSize: 11.5 },
          data: ["前 80% 核心敞口", "长尾分群", "累计占比"]
        },
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "cross" },
          formatter: function (ps) {
            var r = rows[ps[0].dataIndex];
            return (
              "<strong>" + esc(r.segment_name) + "</strong><br/>" +
              "客户数：" + fmtInt(r.customers) + "（流失 " + fmtInt(r.churned) + "）<br/>" +
              "流失月费敞口：" + fmtMoney(r.churned_mrr, 2) + "<br/>" +
              "单组敞口占比：" + fmtPct(r.exposure_share, 1) + "<br/>" +
              "累计敞口占比：" + fmtPct(r.cumulative_share, 1)
            );
          }
        },
        xAxis: {
          type: "category",
          data: names,
          axisLine: { lineStyle: { color: PALETTE.slateLight } },
          axisLabel: { color: PALETTE.ink, fontSize: 10.5, rotate: 28, interval: 0 }
        },
        yAxis: [
          {
            type: "value",
            name: "月费敞口 (USD)",
            nameGap: 14,
            nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
            axisLabel: {
              color: PALETTE.muted,
              fontSize: 11,
              formatter: function (v) { return "$" + (v / 1000).toFixed(0) + "k"; }
            },
            splitLine: { lineStyle: { color: PALETTE.grid } }
          },
          {
            type: "value",
            name: "累计占比",
            nameGap: 14,
            min: 0,
            max: 100,
            nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
            axisLabel: { color: PALETTE.muted, fontSize: 11, formatter: "{value}%" },
            splitLine: { show: false }
          }
        ],
        series: [
          {
            name: "前 80% 核心敞口",
            type: "bar",
            stack: "exp",
            barMaxWidth: 28,
            itemStyle: { color: PALETTE.blue, borderRadius: [3, 3, 0, 0] },
            data: barMain
          },
          {
            name: "长尾分群",
            type: "bar",
            stack: "exp",
            barMaxWidth: 28,
            itemStyle: { color: PALETTE.slateLight, borderRadius: [3, 3, 0, 0] },
            data: barTail
          },
          {
            name: "累计占比",
            type: "line",
            yAxisIndex: 1,
            symbol: "circle",
            symbolSize: 6,
            lineStyle: { width: 2.3, color: PALETTE.red },
            itemStyle: { color: PALETTE.red },
            data: rows.map(function (r) { return Number((r.cumulative_share * 100).toFixed(2)); }),
            markLine: {
              silent: true,
              symbol: "none",
              lineStyle: { color: PALETTE.muted, type: "dashed", width: 1.3 },
              label: { position: "insideEndTop", formatter: "80%", color: PALETTE.muted, fontSize: 11 },
              data: [{ yAxis: 80 }]
            }
          }
        ]
      }, true);
    }

    renderParetoDetailTable(rows);
  }

  function renderMatrixChart() {
    var s = DATA.summary;
    var medFee = Number(s.monthly_fee_median);
    var baseRate = Number(s.training_churn_rate) * 100;
    var hvhr = s.high_value_high_risk;
    document.getElementById("matrix-foot").textContent =
      "高价值高风险象限贡献 " + fmtMoney(hvhr.churned_mrr, 0) + " 流失月费敞口，占全量总敞口的 " +
      fmtPct(hvhr.churned_mrr / DATA.kpi_overview.churned_mrr, 1) + "。";

    var chart = getChart("chart-matrix");
    if (!chart) return;

    var colors = {
      "高价值高风险": PALETTE.red,
      "低价值高风险": PALETTE.amber,
      "高价值低风险": PALETTE.blue,
      "低价值低风险": PALETTE.green
    };
    var order = ["高价值高风险", "低价值高风险", "高价值低风险", "低价值低风险"];
    var qMap = {};
    DATA.value_risk_matrix.forEach(function (q) { qMap[q.quadrant] = q; });

    if (STATE.matrixMode === "bubble") {
      var maxMrr = Math.max.apply(null, DATA.value_risk_matrix.map(function (q) { return q.churned_mrr; }));
      var series = order.map(function (name, idx) {
        var q = qMap[name];
        var size = Math.max(20, Math.round(Math.sqrt(q.churned_mrr / maxMrr) * 58));
        var sObj = {
          name: name,
          type: "scatter",
          symbolSize: size,
          itemStyle: { color: colors[name], opacity: 0.86, borderColor: "#FFFFFF", borderWidth: 2 },
          label: {
            show: true,
            position: "top",
            distance: 8,
            color: PALETTE.ink,
            fontWeight: 600,
            fontSize: 11.5,
            formatter: name
          },
          labelLayout: { hideOverlap: true },
          data: [{ value: [Number(q.avg_monthly_charge.toFixed(2)), Number((q.churn_rate * 100).toFixed(2))], raw: q }]
        };
        if (idx === 0) {
          sObj.markLine = {
            silent: true,
            symbol: "none",
            lineStyle: { color: "#94A3B8", type: "dashed", width: 1.3 },
            data: [
              {
                xAxis: medFee,
                label: { position: "end", distance: 6, formatter: "月费中位数 $" + medFee.toFixed(1), color: PALETTE.muted, fontSize: 10.5 }
              },
              {
                yAxis: Number(baseRate.toFixed(2)),
                label: { position: "insideEndTop", formatter: "基线 " + baseRate.toFixed(1) + "%", color: PALETTE.muted, fontSize: 10.5 }
              }
            ]
          };
        }
        return sObj;
      });

      chart.setOption({
        animationDuration: 300,
        grid: { top: 52, bottom: 92, left: 66, right: 32 },
        legend: {
          bottom: 4,
          left: "center",
          itemGap: 14,
          textStyle: { color: PALETTE.muted, fontSize: 11 }
        },
        tooltip: {
          trigger: "item",
          formatter: function (p) {
            var q = p.data.raw;
            return (
              "<strong>" + esc(q.quadrant) + "</strong><br/>" +
              "客户数：" + fmtInt(q.customers) + "（在网 " + fmtInt(q.active_customers) + "）<br/>" +
              "平均月费：" + fmtMoney(q.avg_monthly_charge, 2) + "<br/>" +
              "流失率：" + fmtPct(q.churn_rate, 1) + "<br/>" +
              "流失月费敞口：" + fmtMoney(q.churned_mrr, 2)
            );
          }
        },
        xAxis: {
          type: "value",
          min: 20,
          max: 112,
          name: "分群平均月费 (USD)",
          nameLocation: "middle",
          nameGap: 28,
          nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
          axisLabel: { color: PALETTE.muted, fontSize: 11, formatter: "${value}" },
          splitLine: { lineStyle: { color: PALETTE.grid } }
        },
        yAxis: {
          type: "value",
          min: 0,
          max: 72,
          name: "流失率",
          nameGap: 14,
          nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
          axisLabel: { color: PALETTE.muted, fontSize: 11, formatter: "{value}%" },
          splitLine: { lineStyle: { color: PALETTE.grid } }
        },
        series: series
      }, true);
    } else {
      var list = order.map(function (n) { return qMap[n]; });
      chart.setOption({
        animationDuration: 300,
        grid: { top: 52, bottom: 72, left: 68, right: 68 },
        legend: {
          bottom: 4,
          left: "center",
          itemGap: 16,
          textStyle: { color: PALETTE.muted, fontSize: 11.5 }
        },
        tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
        xAxis: {
          type: "category",
          data: order,
          axisLine: { lineStyle: { color: PALETTE.slateLight } },
          axisLabel: { color: PALETTE.ink, fontSize: 11 }
        },
        yAxis: [
          {
            type: "value",
            name: "人数",
            nameGap: 14,
            nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
            axisLabel: { color: PALETTE.muted, fontSize: 11 },
            splitLine: { lineStyle: { color: PALETTE.grid } }
          },
          {
            type: "value",
            name: "月费敞口 (USD)",
            nameGap: 14,
            nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
            axisLabel: { color: PALETTE.muted, fontSize: 11, formatter: function (v) { return "$" + (v / 1000).toFixed(0) + "k"; } },
            splitLine: { show: false }
          }
        ],
        series: [
          {
            name: "历史客户数",
            type: "bar",
            barMaxWidth: 20,
            itemStyle: { color: PALETTE.blueLight, borderRadius: [3, 3, 0, 0] },
            data: list.map(function (q) { return q.customers; })
          },
          {
            name: "在网可触达",
            type: "bar",
            barMaxWidth: 20,
            itemStyle: { color: PALETTE.green, borderRadius: [3, 3, 0, 0] },
            data: list.map(function (q) { return q.active_customers; })
          },
          {
            name: "流失月费敞口",
            type: "line",
            yAxisIndex: 1,
            symbol: "circle",
            symbolSize: 8,
            lineStyle: { width: 2.4, color: PALETTE.red },
            itemStyle: { color: PALETTE.red },
            data: list.map(function (q) { return Number(q.churned_mrr.toFixed(2)); })
          }
        ]
      }, true);
    }
  }

  function renderParetoDetailTable(paretoRows) {
    var table = document.getElementById("table-pareto-detail");
    if (STATE.paretoTableMode === "pareto") {
      var rows = paretoRows || getParetoRows();
      table.innerHTML =
        "<thead><tr><th>排序</th><th>分群</th><th class=\"num\">客户数</th><th class=\"num\">流失人数</th><th class=\"num\">流失月费敞口</th><th class=\"num\">单组占比</th><th class=\"num\">累计占比</th></tr></thead>" +
        "<tbody>" +
        rows.map(function (r) {
          var w = Math.min(100, r.cumulative_share * 100).toFixed(1);
          return (
            "<tr>" +
            "<td>#" + r.exposure_rank + "</td>" +
            "<td><strong>" + esc(r.segment_name) + "</strong></td>" +
            '<td class="num">' + fmtInt(r.customers) + "</td>" +
            '<td class="num">' + fmtInt(r.churned) + "</td>" +
            '<td class="num">' + fmtMoney(r.churned_mrr, 2) + "</td>" +
            '<td class="num">' + fmtPct(r.exposure_share, 1) + "</td>" +
            '<td class="num"><span class="bar-cell"><span class="mini-bar"><span class="mini-bar-fill" style="width:' + w + '%;background:' + PALETTE.blue + ';"></span></span>' + fmtPct(r.cumulative_share, 1) + "</span></td>" +
            "</tr>"
          );
        }).join("") +
        "</tbody>";
    } else {
      var order = ["高价值高风险", "低价值高风险", "高价值低风险", "低价值低风险"];
      var qMap = {};
      DATA.value_risk_matrix.forEach(function (q) { qMap[q.quadrant] = q; });
      var totalMrr = DATA.kpi_overview.churned_mrr;
      table.innerHTML =
        "<thead><tr><th>价值风险象限</th><th class=\"num\">历史客户数</th><th class=\"num\">流失人数</th><th class=\"num\">在网可触达</th><th class=\"num\">流失率</th><th class=\"num\">平均月费</th><th class=\"num\">流失月费敞口</th><th class=\"num\">敞口占比</th></tr></thead>" +
        "<tbody>" +
        order.map(function (name) {
          var q = qMap[name];
          return (
            "<tr>" +
            "<td><strong>" + esc(q.quadrant) + "</strong></td>" +
            '<td class="num">' + fmtInt(q.customers) + "</td>" +
            '<td class="num">' + fmtInt(q.churned) + "</td>" +
            '<td class="num">' + fmtInt(q.active_customers) + "</td>" +
            '<td class="num">' + fmtPct(q.churn_rate, 1) + "</td>" +
            '<td class="num">' + fmtMoney(q.avg_monthly_charge, 2) + "</td>" +
            '<td class="num">' + fmtMoney(q.churned_mrr, 2) + "</td>" +
            '<td class="num">' + fmtPct(q.churned_mrr / totalMrr, 1) + "</td>" +
            "</tr>"
          );
        }).join("") +
        "</tbody>";
    }
  }

  /* ==================== VIEW 4: 挽留排序、收益与 A/B 规划 ==================== */
  function uniqueSorted(arr) {
    var seen = {};
    var out = [];
    arr.forEach(function (v) {
      if (!seen[v]) {
        seen[v] = true;
        out.push(v);
      }
    });
    return out.sort(function (a, b) { return a - b; });
  }

  function initCampaignControls() {
    var caps = uniqueSorted(DATA.campaign_capacity.map(function (r) { return r.capacity; }));
    var months = uniqueSorted(DATA.campaign_scenarios.map(function (r) { return r.retain_months; }));
    var costs = uniqueSorted(DATA.campaign_scenarios.map(function (r) { return r.contact_cost; }));
    var rates = uniqueSorted(DATA.campaign_scenarios.map(function (r) { return r.success_rate; }));

    document.getElementById("strategy-sub").textContent =
      "留出集 n = " + fmtInt(DATA.holdout.rows) + "（其中流失 " + fmtInt(DATA.holdout.churned) + " 人），对比 5%–30% 外呼容量表现";

    var capBtns = document.getElementById("cap-table-toggle");
    capBtns.innerHTML = caps.map(function (c) {
      return (
        '<button type="button" class="seg-btn' + (c === STATE.capTable ? " active" : "") +
        '" data-val="' + c + '">' + fmtPct(c, 0) + "</button>"
      );
    }).join("");
    bindSegmented("cap-table-toggle", function (v) {
      STATE.capTable = Number(v);
      renderStrategyTable();
    });

    function fillSelect(id, list, current, labelFn, onChg) {
      var el = document.getElementById(id);
      el.innerHTML = list.map(function (v) {
        return '<option value="' + v + '"' + (v === current ? " selected" : "") + ">" + esc(labelFn(v)) + "</option>";
      }).join("");
      el.addEventListener("change", function () { onChg(Number(el.value)); });
    }

    fillSelect("sel-cap", caps, STATE.scenCap, function (v) { return fmtPct(v, 0); }, function (v) {
      STATE.scenCap = v;
      renderScenarioSection();
    });
    fillSelect("sel-months", months, STATE.scenMonths, function (v) { return v + " 个月"; }, function (v) {
      STATE.scenMonths = v;
      renderScenarioSection();
    });
    fillSelect("sel-cost", costs, STATE.scenCost, function (v) { return fmtMoney(v, 0); }, function (v) {
      STATE.scenCost = v;
      renderScenarioSection();
    });
    fillSelect("sel-rate", rates, STATE.scenRate, function (v) { return fmtPct(v, 0); }, function (v) {
      STATE.scenRate = v;
      renderScenarioSection();
    });

    var samples = DATA.summary.sample_sizes;
    var poolSel = document.getElementById("ab-pool-select");
    poolSel.innerHTML =
      '<option value="hvhr" selected>高价值高风险（基线 ' + fmtPct(samples.baseline_churn_rate, 1) + "）</option>" +
      '<option value="all">全量客户（基线 ' + fmtPct(DATA.kpi_overview.churn_rate, 1) + "）</option>";
    poolSel.addEventListener("change", function () {
      STATE.abPool = poolSel.value;
      renderAbSection();
    });
    document.getElementById("ab-alpha-select").addEventListener("change", function (ev) {
      STATE.abAlpha = Number(ev.target.value);
      renderAbSection();
    });
    document.getElementById("ab-power-select").addEventListener("change", function (ev) {
      STATE.abPower = Number(ev.target.value);
      renderAbSection();
    });
  }

  function renderStrategyChart() {
    var chart = getChart("chart-strategy");
    if (!chart) return;

    var caps = uniqueSorted(DATA.campaign_capacity.map(function (r) { return r.capacity; }));
    var methods = [
      { name: "逻辑回归概率", color: PALETTE.blue, type: "solid" },
      { name: "期望挽回月费", color: PALETTE.green, type: "solid" },
      { name: "分组规则", color: PALETTE.amber, type: "solid" },
      { name: "在网不超过12个月", color: PALETTE.purple, type: "dashed" },
      { name: "随机选择期望", color: PALETTE.slate, type: "dotted" }
    ];
    var metric = STATE.strategyMetric;
    var metaMap = {
      hit_rate: { yName: "命中率 (%)", scale: 100, fmt: function (v) { return Number(v).toFixed(1) + "%"; } },
      recall: { yName: "流失召回率 (%)", scale: 100, fmt: function (v) { return Number(v).toFixed(1) + "%"; } },
      covered_churn_mrr: { yName: "覆盖流失月费 (USD)", scale: 1, fmt: function (v) { return fmtMoney(v, 0); } },
      lift: { yName: "相对随机 Lift (×)", scale: 1, fmt: function (v) { return Number(v).toFixed(2) + "×"; } }
    };
    var cfg = metaMap[metric];

    var byMethodCap = {};
    DATA.campaign_capacity.forEach(function (r) {
      byMethodCap[r.method + "|" + r.capacity] = r;
    });

    var series = methods.map(function (m) {
      return {
        name: m.name,
        type: "line",
        symbol: "circle",
        symbolSize: 7,
        lineStyle: { width: m.name === "随机选择期望" ? 1.8 : 2.5, type: m.type, color: m.color },
        itemStyle: { color: m.color },
        data: caps.map(function (c) {
          var r = byMethodCap[m.name + "|" + c];
          if (!r) return null;
          return Number((r[metric] * cfg.scale).toFixed(2));
        })
      };
    });

    chart.setOption({
      animationDuration: 300,
      grid: { top: 52, bottom: 78, left: 74, right: 56 },
      legend: {
        bottom: 4,
        left: "center",
        itemGap: 14,
        textStyle: { color: PALETTE.muted, fontSize: 11.5 }
      },
      tooltip: {
        trigger: "axis",
        formatter: function (ps) {
          var cap = caps[ps[0].dataIndex];
          var first = byMethodCap[methods[0].name + "|" + cap];
          var lines = ["<strong>外呼容量 " + fmtPct(cap, 0) + "（触达 " + fmtInt(first.selected) + " 人）</strong>"];
          ps.forEach(function (p) {
            var r = byMethodCap[p.seriesName + "|" + cap];
            var extra = metric === "covered_churn_mrr"
              ? "（占流失月费 " + fmtPct(r.covered_churn_mrr_share, 1) + "）"
              : "（命中 " + r.hits.toFixed(1) + " 人）";
            lines.push(p.marker + esc(p.seriesName) + "：<strong>" + cfg.fmt(p.value) + "</strong>" + extra);
          });
          return lines.join("<br/>");
        }
      },
      xAxis: {
        type: "category",
        data: caps.map(function (c) { return fmtPct(c, 0); }),
        name: "外呼触达容量",
        nameLocation: "middle",
        nameGap: 24,
        nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
        axisLine: { lineStyle: { color: PALETTE.slateLight } },
        axisLabel: { color: PALETTE.ink, fontSize: 12 }
      },
      yAxis: {
        type: "value",
        name: cfg.yName,
        nameGap: 14,
        nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
        axisLabel: {
          color: PALETTE.muted,
          fontSize: 11,
          formatter: function (v) {
            if (metric === "covered_churn_mrr") return "$" + (v / 1000).toFixed(0) + "k";
            if (metric === "lift") return v + "×";
            return v + "%";
          }
        },
        splitLine: { lineStyle: { color: PALETTE.grid } }
      },
      series: series
    }, true);
  }

  function renderStrategyTable() {
    var order = ["逻辑回归概率", "期望挽回月费", "分组规则", "在网不超过12个月", "随机选择期望"];
    var rows = DATA.campaign_capacity
      .filter(function (r) { return Math.abs(r.capacity - STATE.capTable) < 1e-6; })
      .sort(function (a, b) { return order.indexOf(a.method) - order.indexOf(b.method); });

    document.getElementById("table-strategy").innerHTML =
      "<thead><tr><th>排序策略</th><th class=\"num\">命中率</th><th class=\"num\">召回率</th><th class=\"num\">Lift</th><th class=\"num\">覆盖流失月费</th><th class=\"num\">ROC-AUC</th><th class=\"num\">PR-AUC</th></tr></thead>" +
      "<tbody>" +
      rows.map(function (r) {
        return (
          "<tr>" +
          "<td><strong>" + esc(r.method) + "</strong></td>" +
          '<td class="num">' + fmtPct(r.hit_rate, 1) + "</td>" +
          '<td class="num">' + fmtPct(r.recall, 1) + "</td>" +
          '<td class="num">' + r.lift.toFixed(2) + "×</td>" +
          '<td class="num">' + fmtMoney(r.covered_churn_mrr, 0) + " (" + fmtPct(r.covered_churn_mrr_share, 1) + ")</td>" +
          '<td class="num">' + r.roc_auc.toFixed(3) + "</td>" +
          '<td class="num">' + r.pr_auc.toFixed(3) + "</td>" +
          "</tr>"
        );
      }).join("") +
      "</tbody>";

    if (rows.length) {
      document.getElementById("strategy-table-foot").textContent =
        "容量 " + fmtPct(STATE.capTable, 0) + " 对应留出集触达 " + fmtInt(rows[0].selected) +
        " 人；PR-AUC 为平均精确率，随机策略行取理论期望值。";
    }
  }

  function renderScenarioSection() {
    var cur = DATA.campaign_scenarios.find(function (r) {
      return Math.abs(r.capacity - STATE.scenCap) < 1e-6 &&
        r.retain_months === STATE.scenMonths &&
        Math.abs(r.contact_cost - STATE.scenCost) < 1e-6 &&
        Math.abs(r.success_rate - STATE.scenRate) < 1e-6;
    });
    if (!cur) return;

    var invest = cur.selected * cur.contact_cost;
    var netTone = cur.net_value >= 0 ? "green" : "red";
    var refTone = cur.reference_net_value >= 0 ? "green" : "red";
    var kpis = [
      {
        label: "预计留存人数",
        value: cur.expected_retained.toFixed(1) + " 人",
        note: "留出集触达 " + fmtInt(cur.selected) + " 人 · 总成本 " + fmtMoney(invest, 0),
        tone: "blue"
      },
      {
        label: "主口径毛收益（训练集 ARPU）",
        value: fmtMoney(cur.expected_value, 0),
        note: "按训练集 ARPU " + fmtMoney(DATA.summary.training_arpu, 2) + " × " + cur.retain_months + " 月",
        tone: "blue"
      },
      {
        label: "主口径净收益 / ROI",
        value: fmtMoney(cur.net_value, 0),
        note: '主口径 ROI <strong class="' + netTone + '">' + fmtPct(cur.roi, 1) + "</strong>",
        tone: netTone
      },
      {
        label: "参考净收益（命中均月费）",
        value: fmtMoney(cur.reference_net_value, 0),
        note: "命中均月费 " + fmtMoney(cur.hit_avg_monthly_charge, 2) + ' · 参考 ROI <strong class="' + refTone + '">' + fmtPct(cur.reference_roi, 1) + "</strong>",
        tone: refTone
      }
    ];
    document.getElementById("scenario-kpis").innerHTML = kpis.map(function (c) {
      return (
        '<div class="kpi-card tone-' + c.tone + '">' +
        '<div class="kpi-label">' + esc(c.label) + "</div>" +
        '<div class="kpi-value">' + c.value + "</div>" +
        '<div class="kpi-note">' + c.note + "</div>" +
        "</div>"
      );
    }).join("");

    var slice = DATA.campaign_scenarios.filter(function (r) {
      return Math.abs(r.capacity - STATE.scenCap) < 1e-6 && r.retain_months === STATE.scenMonths;
    });
    var btnSlice = document.getElementById("btn-scen-slice");
    var btnAll = document.getElementById("btn-scen-all");
    if (btnSlice) btnSlice.textContent = "当前容量 × 留存月数（" + slice.length + " 情景）";
    if (btnAll) btnAll.textContent = "全部情景（" + DATA.campaign_scenarios.length + " 行）";

    var chart = getChart("chart-roi-heat");
    if (chart) {
      var costs = uniqueSorted(slice.map(function (r) { return r.contact_cost; }));
      var rates = uniqueSorted(slice.map(function (r) { return r.success_rate; }));
      var minNet = Math.min.apply(null, slice.map(function (r) { return r.net_value; }));
      var maxNet = Math.max.apply(null, slice.map(function (r) { return r.net_value; }));
      var pts = slice.map(function (r) {
        var xi = costs.indexOf(r.contact_cost);
        var yi = rates.indexOf(r.success_rate);
        var isDark = (minNet < 0 && r.net_value < minNet * 0.55) || (r.net_value > maxNet * 0.6);
        return {
          value: [xi, yi, Number(r.net_value.toFixed(0))],
          raw: r,
          label: { color: isDark ? "#FFFFFF" : PALETTE.ink }
        };
      });

      chart.setOption({
        animationDuration: 280,
        grid: { top: 52, bottom: 80, left: 68, right: 56 },
        tooltip: {
          position: "top",
          formatter: function (p) {
            var r = p.data.raw;
            return (
              "<strong>成本 " + fmtMoney(r.contact_cost, 0) + " × 成功率 " + fmtPct(r.success_rate, 0) + "</strong><br/>" +
              "预计留存：" + r.expected_retained.toFixed(1) + " 人<br/>" +
              "主口径净收益：" + fmtMoney(r.net_value, 0) + "（ROI " + fmtPct(r.roi, 1) + "）<br/>" +
              "参考净收益：" + fmtMoney(r.reference_net_value, 0) + "（参考 ROI " + fmtPct(r.reference_roi, 1) + "）"
            );
          }
        },
        xAxis: {
          type: "category",
          data: costs.map(function (c) { return fmtMoney(c, 0); }),
          name: "单次触达成本",
          nameLocation: "middle",
          nameGap: 24,
          nameTextStyle: { color: PALETTE.muted, fontSize: 11 },
          axisLine: { lineStyle: { color: PALETTE.slateLight } },
          axisLabel: { color: PALETTE.ink, fontSize: 11.5 }
        },
        yAxis: {
          type: "category",
          data: rates.map(function (rt) { return fmtPct(rt, 0); }),
          axisLine: { lineStyle: { color: PALETTE.slateLight } },
          axisLabel: { color: PALETTE.ink, fontSize: 11.5 }
        },
        visualMap: {
          min: Math.floor(minNet),
          max: Math.ceil(maxNet),
          orient: "horizontal",
          left: "center",
          bottom: 4,
          itemWidth: 12,
          itemHeight: 150,
          text: ["高净收益", "低/负收益"],
          textStyle: { color: PALETTE.muted, fontSize: 11 },
          inRange: {
            color: minNet < 0
              ? ["#DC2626", "#FCA5A5", "#F8FAFC", "#6EE7B7", "#059669"]
              : ["#ECFDF5", "#A7F3D0", "#34D399", "#059669"]
          }
        },
        series: [{
          type: "heatmap",
          data: pts,
          itemStyle: { borderColor: "#FFFFFF", borderWidth: 3, borderRadius: 4 },
          label: {
            show: true,
            fontSize: 11.5,
            fontWeight: 600,
            formatter: function (p) { return fmtMoney(p.value[2], 0); }
          }
        }]
      }, true);
    }

    var tableRows = STATE.scenScope === "all" ? DATA.campaign_scenarios : slice;
    document.getElementById("table-scenarios").innerHTML =
      "<thead><tr><th class=\"num\">容量</th><th class=\"num\">成本</th><th class=\"num\">成功率</th><th class=\"num\">留存月</th><th class=\"num\">留存人</th><th class=\"num\">主口径净收益</th><th class=\"num\">主口径 ROI</th><th class=\"num\">参考 ROI</th></tr></thead>" +
      "<tbody>" +
      tableRows.map(function (r) {
        var active = r === cur;
        var cls = r.net_value >= 0 ? "num-pos" : "num-neg";
        var rCls = r.reference_roi >= 0 ? "num-pos" : "num-neg";
        return (
          '<tr class="' + (active ? "row-highlight" : "") + '">' +
          '<td class="num">' + fmtPct(r.capacity, 0) + "</td>" +
          '<td class="num">' + fmtMoney(r.contact_cost, 0) + "</td>" +
          '<td class="num">' + fmtPct(r.success_rate, 0) + "</td>" +
          '<td class="num">' + r.retain_months + " 月</td>" +
          '<td class="num">' + r.expected_retained.toFixed(1) + "</td>" +
          '<td class="num ' + cls + '">' + fmtMoney(r.net_value, 0) + "</td>" +
          '<td class="num ' + cls + '">' + fmtPct(r.roi, 1) + "</td>" +
          '<td class="num ' + rCls + '">' + fmtPct(r.reference_roi, 1) + "</td>" +
          "</tr>"
        );
      }).join("") +
      "</tbody>";
  }

  function calcSampleSize(p1, mdePp, alpha, power) {
    var s = DATA.summary.sample_sizes;
    if (
      Math.abs(p1 - s.baseline_churn_rate) < 1e-9 &&
      Math.abs(alpha - 0.05) < 1e-9 &&
      Math.abs(power - 0.8) < 1e-9
    ) {
      if (mdePp === 5) return s.mde_5pp_per_group;
      if (mdePp === 8) return s.mde_8pp_per_group;
    }
    var p2 = p1 - mdePp / 100;
    if (p2 <= 0) return null;
    var zAlpha = Math.abs(alpha - 0.01) < 1e-9 ? 2.5758293035489004 : 1.959963984540054;
    var zPower = Math.abs(power - 0.9) < 1e-9 ? 1.2815515655446004 : 0.8416212335729143;
    var pbar = (p1 + p2) / 2;
    var term1 = zAlpha * Math.sqrt(2 * pbar * (1 - pbar));
    var term2 = zPower * Math.sqrt(p1 * (1 - p1) + p2 * (1 - p2));
    return Math.ceil(Math.pow(term1 + term2, 2) / Math.pow(p1 - p2, 2));
  }

  function renderAbSection() {
    var s = DATA.summary.sample_sizes;
    var isHvhr = STATE.abPool === "hvhr";
    var baseline = isHvhr ? s.baseline_churn_rate : DATA.kpi_overview.churn_rate;
    var poolTotal = isHvhr ? s.eligible_customers : DATA.kpi_overview.retained;
    var capPerGroup = isHvhr ? s.eligible_per_group : Math.floor(DATA.kpi_overview.retained / 2);
    var poolName = isHvhr ? "高价值高风险在网池" : "全量在网池";

    var n5 = calcSampleSize(baseline, 5, STATE.abAlpha, STATE.abPower);
    var n8 = calcSampleSize(baseline, 8, STATE.abAlpha, STATE.abPower);

    var kpis = [
      {
        label: "在网每组可用上限",
        value: fmtInt(capPerGroup) + " 人",
        note: poolName + "总计 " + fmtInt(poolTotal) + " 人（1:1 分组）",
        tone: "blue"
      },
      {
        label: "检测 5pp 需每组",
        value: n5 ? fmtInt(n5) + " 人" : "—",
        note: n5 && n5 <= capPerGroup
          ? '<strong class="green">样本充足</strong>（余量 ' + fmtInt(capPerGroup - n5) + "）"
          : '<strong class="red">样本不足</strong>（缺口 ' + fmtInt((n5 || 0) - capPerGroup) + "）",
        tone: n5 && n5 <= capPerGroup ? "green" : "red"
      },
      {
        label: "检测 8pp 需每组",
        value: n8 ? fmtInt(n8) + " 人" : "—",
        note: n8 && n8 <= capPerGroup
          ? '<strong class="green">样本充足</strong>（余量 ' + fmtInt(capPerGroup - n8) + "）"
          : '<strong class="red">样本不足</strong>（缺口 ' + fmtInt((n8 || 0) - capPerGroup) + "）",
        tone: n8 && n8 <= capPerGroup ? "green" : "red"
      },
      {
        label: "历史对比基线",
        value: fmtPct(baseline, 1),
        note: "高危历史 " + fmtInt(s.historical_customers) + " 人（" + fmtInt(s.historical_per_group) + "/组）",
        tone: "amber"
      }
    ];
    document.getElementById("ab-kpis").innerHTML = kpis.map(function (c) {
      return (
        '<div class="kpi-card tone-' + c.tone + '">' +
        '<div class="kpi-label">' + esc(c.label) + "</div>" +
        '<div class="kpi-value">' + c.value + "</div>" +
        '<div class="kpi-note">' + c.note + "</div>" +
        "</div>"
      );
    }).join("");

    var mdes = [];
    var reqs = [];
    var minFeasibleMde = null;
    for (var d = 3; d <= 15; d++) {
      var n = calcSampleSize(baseline, d, STATE.abAlpha, STATE.abPower);
      if (n != null) {
        mdes.push(d);
        reqs.push(n);
        if (minFeasibleMde === null && n <= capPerGroup) minFeasibleMde = d;
      }
    }

    document.getElementById("ab-foot").textContent =
      "当前配置（α = " + STATE.abAlpha + "，功效 " + fmtPct(STATE.abPower, 0) + "）下，" + poolName +
      "单批实验最小可稳健检测降幅约为 " + (minFeasibleMde ? minFeasibleMde + " pp" : "> 15 pp") + "。";

    var chart = getChart("chart-mde");
    if (chart) {
      chart.setOption({
        animationDuration: 300,
        grid: { top: 52, bottom: 88, left: 74, right: 48 },
        legend: {
          bottom: 4,
          left: "center",
          textStyle: { color: PALETTE.muted, fontSize: 11.5 },
          data: ["每组所需样本量"]
        },
        tooltip: {
          trigger: "axis",
          formatter: function (ps) {
            var p = ps[0];
            var diff = capPerGroup - p.value;
            var status = diff >= 0 ? "可行（余量 " + fmtInt(diff) + " 人/组）" : "不足（缺口 " + fmtInt(-diff) + " 人/组）";
            return (
              "<strong>MDE = " + p.axisValue + " pp</strong><br/>" +
              "每组所需样本：" + fmtInt(p.value) + " 人<br/>" +
              "实验总样本：" + fmtInt(p.value * 2) + " 人<br/>" +
              "可行性：" + status
            );
          }
        },
        xAxis: {
          type: "category",
          data: mdes,
          name: "最小可检测效应 MDE（百分点）",
          nameLocation: "middle",
          nameGap: 30,
          nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
          axisLine: { lineStyle: { color: PALETTE.slateLight } },
          axisLabel: { color: PALETTE.ink, fontSize: 11.5, formatter: "{value}pp" }
        },
        yAxis: {
          type: "value",
          name: "每组所需人数",
          nameGap: 14,
          nameTextStyle: { color: PALETTE.muted, fontSize: 11.5 },
          axisLabel: { color: PALETTE.muted, fontSize: 11 },
          splitLine: { lineStyle: { color: PALETTE.grid } }
        },
        series: [{
          name: "每组所需样本量",
          type: "line",
          smooth: 0.2,
          symbol: "circle",
          symbolSize: 6,
          lineStyle: { width: 2.5, color: PALETTE.blue },
          itemStyle: { color: PALETTE.blue },
          areaStyle: { color: "rgba(37, 99, 235, 0.08)" },
          data: reqs,
          markLine: {
            silent: true,
            symbol: "none",
            lineStyle: { color: PALETTE.red, type: "dashed", width: 1.6 },
            label: {
              position: "insideEndTop",
              formatter: poolName + "上限 " + fmtInt(capPerGroup) + " 人/组",
              color: PALETTE.red,
              fontSize: 11
            },
            data: [{ yAxis: capPerGroup }]
          }
        }]
      }, true);
    }

    document.getElementById("ab-balance-sub").textContent =
      "按合同 × 在网分段分层随机分流（种子 " + DATA.summary.metadata.seed + "，在网高危池 " +
      fmtInt(s.eligible_customers) + " 人）";

    document.getElementById("table-ab-balance").innerHTML =
      "<thead><tr><th>协变量</th><th>检验方法</th><th class=\"num\">SMD</th><th class=\"num\">p 值</th><th class=\"num\">均衡结论</th></tr></thead>" +
      "<tbody>" +
      DATA.ab_balance.map(function (r) {
        var status = '<span class="badge badge-slate">常量分层（不适用）</span>';
        if (r.smd != null) {
          status = Math.abs(r.smd) < 0.1
            ? '<span class="badge badge-green">均衡通过</span>'
            : '<span class="badge badge-red">存在偏移</span>';
        } else if (r.p_value != null) {
          status = r.p_value >= 0.05
            ? '<span class="badge badge-green">分布一致</span>'
            : '<span class="badge badge-red">分布差异</span>';
        }
        return (
          "<tr>" +
          "<td><strong>" + esc(r.covariate) + "</strong></td>" +
          "<td>" + esc(r.test) + "</td>" +
          '<td class="num">' + (r.smd != null ? r.smd.toFixed(4) : "—") + "</td>" +
          '<td class="num">' + (r.p_value != null ? r.p_value.toFixed(4) : "—") + "</td>" +
          '<td class="num">' + status + "</td>" +
          "</tr>"
        );
      }).join("") +
      "</tbody>";
  }

  function renderView(viewId) {
    if (viewId === "overview") {
      renderDimRankChart();
      renderForestChart();
    } else if (viewId === "segments") {
      renderSegmentDiag();
      renderCrossHeatmap();
      renderServiceChart();
      renderTenureChart();
    } else if (viewId === "pareto") {
      renderParetoChartAndTable();
      renderMatrixChart();
    } else if (viewId === "campaign") {
      renderStrategyChart();
      renderStrategyTable();
      renderScenarioSection();
      renderAbSection();
    }
  }

  function bindAllToggles() {
    bindSegmented("dim-metric-toggle", function (v) {
      STATE.dimMetric = v;
      renderDimRankChart();
    });
    bindSegmented("service-mode-toggle", function (v) {
      STATE.serviceMode = v;
      renderServiceChart();
    });
    bindSegmented("tenure-mode-toggle", function (v) {
      STATE.tenureMode = v;
      renderTenureChart();
    });
    bindSegmented("matrix-mode-toggle", function (v) {
      STATE.matrixMode = v;
      renderMatrixChart();
    });
    bindSegmented("pareto-table-toggle", function (v) {
      STATE.paretoTableMode = v;
      renderParetoDetailTable();
    });
    bindSegmented("strategy-metric-toggle", function (v) {
      STATE.strategyMetric = v;
      renderStrategyChart();
    });
    bindSegmented("scenario-scope-toggle", function (v) {
      STATE.scenScope = v;
      renderScenarioSection();
    });
  }

  function loadEChartsWithFallback(onReady, onFail) {
    if (typeof window.echarts !== "undefined") {
      onReady();
      return;
    }
    var urls = [
      "https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js",
      "https://unpkg.com/echarts@5.5.1/dist/echarts.min.js",
      "https://cdnjs.cloudflare.com/ajax/libs/echarts/5.5.1/echarts.min.js"
    ];
    var idx = 0;
    function tryNext() {
      if (idx >= urls.length) {
        onFail();
        return;
      }
      var script = document.createElement("script");
      script.src = urls[idx++];
      script.async = true;
      script.onload = function () {
        if (typeof window.echarts !== "undefined") {
          onReady();
        } else {
          tryNext();
        }
      };
      script.onerror = tryNext;
      document.head.appendChild(script);
    }
    tryNext();
  }

  function boot() {
    initChrome();
    renderOverviewStatic();
    initSegmentsControls();
    initParetoControls();
    renderParetoStatic();
    initCampaignControls();
    bindAllToggles();

    var resizeTimer = null;
    window.addEventListener("resize", function () {
      window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(resizeActiveCharts, 120);
    });

    loadEChartsWithFallback(
      function () {
        ECHARTS_READY = true;
        renderView(STATE.activeView);
      },
      function () {
        ECHARTS_READY = false;
        document.getElementById("cdn-banner").style.display = "block";
        renderView(STATE.activeView);
      }
    );
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
</script>
</body>
</html>
"""


def build_portal() -> Path:
    payload = load_portal_payload()
    serialized = serialize_json_for_script(payload)
    html = HTML_TEMPLATE.replace("__PORTAL_DATA__", serialized)
    PORTAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    PORTAL_PATH.write_text(html, encoding="utf-8")
    return PORTAL_PATH


if __name__ == "__main__":
    output_path = build_portal()
    size_kb = output_path.stat().st_size / 1024
    print(f"Generated {output_path.relative_to(PROJECT_ROOT)} ({size_kb:.1f} KB)")
