
import pytest

from telco_da.config import DATA
from telco_da.load import load_customers
from telco_da.stats import dimension_tests, driver_odds_ratios, mann_whitney_charges, sample_size_two_proportions
from telco_da.transform import training_monthly_fee_median, transform_customers


def test_sample_size_targets():
    assert sample_size_two_proportions(0.565, 0.485) == 611
    assert sample_size_two_proportions(0.565, 0.515) == 1559


def test_sample_size_matches_current_high_risk_baseline():
    baseline = 1070 / 2025
    assert baseline == pytest.approx(0.528395061728395, abs=1e-15)
    assert sample_size_two_proportions(baseline, baseline - 0.08) == 612
    assert sample_size_two_proportions(baseline, baseline - 0.05) == 1569


def test_nine_dimension_tests_and_monthly_fee_test():
    raw, _ = load_customers(DATA)
    customers = transform_customers(raw)
    columns = {
        "合同类型": "Contract", "在网时长": "tenure_segment", "月费分段": "monthly_fee_segment",
        "支付方式": "PaymentMethod", "网络类型": "network_type", "老年客户": "senior",
        "家庭状态": "family_status", "无纸化账单": "paperless", "增值服务数": "service_count",
    }
    tests = dimension_tests(customers, columns)
    assert len(tests) == 9
    assert tests.cramers_v.between(0, 1).all()
    assert tests.p_adj_fdr.between(0, 1).all()
    assert tests.p_adj_bonferroni.between(0, 1).all()
    assert tests.loc[tests.dimension.eq("合同类型"), "cramers_v"].item() > .40
    assert tests.p_value.between(0, 1).all()
    assert tests.churn_rate_range.is_monotonic_decreasing
    result = mann_whitney_charges(customers)
    assert result["churned_median"] > result["retained_median"]
    assert 0 <= result["p_value"] <= 1


def test_logistic_odds_ratios_and_vif_include_intercept():
    raw, _ = load_customers(DATA)
    customers = transform_customers(raw)
    odds_ratios, vif = driver_odds_ratios(customers)
    assert odds_ratios.odds_ratio.gt(0).all()
    assert "OnlineSecurity_No internet service" not in set(odds_ratios.feature)
    assert "TechSupport_No internet service" not in set(odds_ratios.feature)
    no_internet = odds_ratios.set_index("feature").loc["InternetService_No"]
    assert 0.40 < no_internet.odds_ratio < 0.55
    assert {"ci_low", "ci_high", "p_value", "significant"}.issubset(odds_ratios.columns)
    assert vif.feature.iloc[0] == "const"
    assert vif.vif.notna().all()
    assert vif.loc[vif.feature.ne('const'), 'vif'].max() < 10
    assert training_monthly_fee_median(customers) == customers.loc[customers.is_training.eq(1), 'MonthlyCharges'].median()



def test_transform_and_logistic_features_reject_missing_or_invalid_categories():
    raw, _ = load_customers(DATA)
    missing = raw.copy()
    missing.loc[missing.index[0], "Contract"] = None
    with pytest.raises(ValueError, match="Contract"):
        transform_customers(missing)

    invalid = transform_customers(raw)
    invalid.loc[invalid.index[0], "InternetService"] = "unexpected"
    from telco_da.stats import logistic_features

    with pytest.raises(ValueError, match="InternetService"):
        logistic_features(invalid)
