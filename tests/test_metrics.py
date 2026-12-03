from telco_da.stats import wilson_interval


def test_core_metrics(customers):
    assert customers.churn_flag.sum() == 2
    assert customers.churn_flag.mean() == 0.5
    assert customers.MonthlyCharges.mean() == 55
    assert wilson_interval(2, 4)[0] < 0.5 < wilson_interval(2, 4)[1]
