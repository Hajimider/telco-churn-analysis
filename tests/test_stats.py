import pandas as pd

from telco_da.config import DATA, OUTPUTS
from telco_da.load import load_customers
from telco_da.stats import holm_adjust, mann_whitney_charges, sample_size_two_proportions, wilson_interval
from telco_da.transform import transform_customers


def test_wilson_and_sample_size():
    low, high = wilson_interval(50, 100)
    assert round(low, 3) == 0.404
    assert round(high, 3) == 0.596
    assert sample_size_two_proportions(0.2, 0.15) > 100


def test_holm_monotone_in_sorted_order():
    raw = [0.03, 0.001, 0.02]
    adjusted = holm_adjust(raw)
    ordered = [adjusted[i] for i in sorted(range(len(raw)), key=lambda i: raw[i])]
    assert ordered == sorted(ordered)


def test_mann_whitney_reports_group_medians_and_test():
    df, _ = load_customers(DATA)
    df = transform_customers(df)
    result = mann_whitney_charges(df)
    assert result["churned_median"] == df.loc[df.churn_flag.eq(1), "MonthlyCharges"].median()
    assert result["retained_median"] == df.loc[df.churn_flag.eq(0), "MonthlyCharges"].median()
    assert result["u_statistic"] > 0
    assert 0 <= result["p_value"] <= 1


def test_driver_odds_ratio_artifact_is_valid_and_chinese_labeled():
    drivers = pd.read_csv(OUTPUTS / "driver_odds_ratios.csv")
    assert drivers["feature"].notna().all()
    assert drivers["standardized_coefficient"].notna().all()
    assert drivers["odds_ratio"].notna().all()
    assert drivers["odds_ratio"].gt(0).all()
    assert any("合同" in name for name in drivers.feature)
    displayed = drivers.assign(abs_coefficient=drivers.standardized_coefficient.abs()).nlargest(12, "abs_coefficient")
    assert displayed.odds_ratio.lt(1).any() and displayed.odds_ratio.gt(1).any()
    assert displayed.loc[displayed.feature.eq("在网月数"), "odds_ratio"].iloc[0] < 1
    assert displayed.loc[displayed.feature.eq("合同：两年"), "odds_ratio"].iloc[0] < 1
