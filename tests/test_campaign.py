from telco_da.campaign import campaign_analysis


def test_capacity_scenarios_and_stratified_holdout(customers):
    ranking, scenarios, train = campaign_analysis(customers)
    assert set(ranking.capacity) == {0.05, 0.1, 0.2, 0.3}
    assert ranking.selected.max() <= len(customers)
    assert len(train) == 64
    assert set(scenarios.contact_cost) == {30, 50, 80}
    assert set(scenarios.retain_months) == {6, 12, 18, 24}
    assert scenarios.net_value.notna().all()


def test_tie_breaking_is_deterministic(customers):
    first = campaign_analysis(customers)[0]
    second = campaign_analysis(customers)[0]
    assert first.equals(second)

