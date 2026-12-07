
from telco_da.config import DATA
from telco_da.load import load_customers
from telco_da.stats import dimension_tests, driver_odds_ratios, mann_whitney_charges, sample_size_two_proportions
from telco_da.transform import transform_customers


def test_sample_size_targets():
    assert sample_size_two_proportions(0.565, 0.485) == 611
    assert sample_size_two_proportions(0.565, 0.515) == 1559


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
    for column in ("Contract", "Partner", "Dependents", "InternetService", "OnlineSecurity", "TechSupport", "PaperlessBilling", "PaymentMethod"):
        dummies = [name for name in odds_ratios.feature if name.startswith(f"{column}_")]
        assert len(dummies) == customers[column].nunique() - 1
    assert vif.feature.iloc[0] == "const"
    assert vif.vif.notna().all()

