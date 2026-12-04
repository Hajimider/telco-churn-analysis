import json
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from telco_da.segments import DIMENSIONS, aggregate_cube
from telco_da.stats import sample_size_two_proportions

ROOT = Path(__file__).resolve().parents[1]
PAGES = ["总览", "分群诊断", "交叉与曲线", "价值风险矩阵", "挽留测算", "实验设计"]


def open_page(page: str) -> AppTest:
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=60).run()
    assert not app.exception
    app.sidebar.radio[0].set_value(page).run()
    assert not app.exception
    return app


def test_each_dashboard_page_runs():
    for page in PAGES:
        assert not open_page(page).exception


def test_page2_cube_cross_filter_and_all_selected_equivalence():
    cube = pd.read_csv(ROOT / "outputs" / "segment_cube.csv")
    reference = pd.read_csv(ROOT / "outputs" / "segment_churn.csv")
    dimension = DIMENSIONS["支付方式"]
    full, hidden, _ = aggregate_cube(cube, dimension)
    expected = reference.query("dimension == '支付方式' and customers >= 30").sort_values("churn_rate", ascending=False)
    actual = full.sort_values("churn_rate", ascending=False)
    pd.testing.assert_series_equal(actual.segment.reset_index(drop=True), expected.segment.reset_index(drop=True), check_names=False)
    for column in ("customers", "churned"):
        pd.testing.assert_series_equal(actual[column].reset_index(drop=True), expected[column].reset_index(drop=True), check_names=False)
    assert actual.churned_mrr.to_numpy() == pytest.approx(expected.churned_mrr.to_numpy())
    assert actual.churn_rate.to_numpy() == pytest.approx(expected.churn_rate.to_numpy())
    for column in ("wilson_low", "wilson_high", "lift"):
        assert actual[column].to_numpy() == pytest.approx(expected[column].to_numpy())
    all_groups = cube.groupby(dimension, observed=True).customers.sum()
    assert hidden == int(all_groups.lt(30).sum())
    assert actual.customers.ge(30).all()

    filtered, _, totals = aggregate_cube(cube, dimension, {"Contract": "Month-to-month"})
    assert totals["customers"] < cube.customers.sum()
    assert not filtered.empty
    assert not actual.churn_rate.reset_index(drop=True).equals(filtered.churn_rate.reset_index(drop=True))
    app = open_page("分群诊断")
    assert app.metric[0].value == f"{int(cube.customers.sum()):,}"
    app.sidebar.selectbox(key="segment_contract").set_value("Month-to-month")
    app.selectbox(key="segment_dimension").set_value("支付方式")
    app.run()
    assert not app.exception
    assert app.metric[0].value == f"{totals['customers']:,}"
    assert app.metric[2].value == f"\u00a5{totals['churned_mrr']:,.2f}"
    assert app.metric[0].value != f"{int(cube.customers.sum()):,}"


def test_page6_sample_size_reacts_to_baseline_and_mde():
    app = open_page("实验设计")
    app.radio(key="baseline_mode").set_value("自定义")
    app.run()
    app.number_input(key="baseline_custom").set_value(0.40)
    app.select_slider(key="mde_pp").set_value(5)
    app.run()
    assert not app.exception
    first = int(app.metric[0].value.replace(",", ""))
    assert first == sample_size_two_proportions(.40, .35, .05, .80)
    app.number_input(key="baseline_custom").set_value(0.30)
    app.run()
    second = int(app.metric[0].value.replace(",", ""))
    assert second == sample_size_two_proportions(.30, .25, .05, .80)
    assert second != first
    app.select_slider(key="mde_pp").set_value(8)
    app.run()
    third = int(app.metric[0].value.replace(",", ""))
    assert third == sample_size_two_proportions(.30, .22, .05, .80)
    assert third != second



def test_page5_retention_months_recalculates_scenario_net_value():
    app = open_page("挽留测算")
    capacity = pd.read_csv(ROOT / "outputs" / "campaign_capacity.csv")
    summary = json.loads((ROOT / "outputs" / "summary.json").read_text(encoding="utf-8"))
    row = capacity.query("method == '规则分组打分' and capacity == 0.1").iloc[0]
    cost = 50
    success = 0.3
    arpu = summary["kpi"]["arpu"]
    expected = row.hits * success * arpu * 12 - row.selected * cost
    assert app.metric[2].value == f"\u00a5{expected:,.2f}"
    app.slider(key="retention_months").set_value(24)
    app.run()
    doubled = row.hits * success * arpu * 24 - row.selected * cost
    assert not app.exception
    assert app.metric[2].value == f"\u00a5{doubled:,.2f}"
    assert doubled != expected


def test_dashboard_does_not_use_deprecated_width_argument():
    assert "use_container_width" not in (ROOT / "dashboard.py").read_text(encoding="utf-8")


def test_template_outputs_match_summary():
    summary = json.loads((ROOT / "outputs" / "summary.json").read_text(encoding="utf-8"))
    report = (ROOT / "docs" / "业务分析报告.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    interview = (ROOT / "docs" / "面试讲稿.md").read_text(encoding="utf-8")
    assert "{{" not in report + readme + interview
    assert str(summary["dataset"]["customers"]) in report and str(summary["dataset"]["customers"]) in readme
    assert summary["strongest_dimension"]["name"] in report and summary["strongest_dimension"]["name"] in interview
    assert (ROOT / "outputs" / "telco_analysis.xlsx").exists()


def test_dashboard_currency_and_copy_are_consistent():
    source = (ROOT / "dashboard.py").read_text(encoding="utf-8")
    assert "$" not in source
    assert "\u8cbb" not in source
    assert len(PAGES) == 6


def test_overview_exposes_mann_whitney_and_odds_ratio_crosscheck():
    summary = json.loads((ROOT / "outputs" / "summary.json").read_text(encoding="utf-8"))
    test = summary["monthly_charges_test"]
    assert test["churned_median"] > 0 and test["retained_median"] > 0
    assert test["u_statistic"] > 0 and 0 <= test["p_value"] <= 1
    assert summary["driver_odds_ratios"]["top_positive"]
    assert summary["driver_odds_ratios"]["top_negative"]
    app = open_page("总览")
    assert not app.exception
