from telco_da.campaign import campaign_analysis


def test_capacity_scenarios_and_stratified_holdout(customers):
    ranking, scenarios, train = campaign_analysis(customers)
    assert set(ranking.capacity) == {0.05, 0.1, 0.2, 0.3}
    assert ranking.selected.max() <= len(customers)
    assert len(train) == 64
    assert set(scenarios.contact_cost) == {30, 50, 80}
    assert set(scenarios.retain_months) == {6, 12, 18, 24}
    assert scenarios.net_value.notna().all()
    assert ranking.hit_avg_monthly_charge.gt(0).all()
    assert scenarios.hit_avg_monthly_charge.gt(0).all()
    assert (scenarios.reference_expected_value == scenarios.expected_retained * scenarios.hit_avg_monthly_charge * scenarios.retain_months).all()
    expected_reference_net = scenarios.expected_retained * scenarios.hit_avg_monthly_charge * scenarios.retain_months - scenarios.selected * scenarios.contact_cost
    assert (scenarios.reference_net_value == expected_reference_net).all()
    assert (scenarios.reference_roi == scenarios.reference_net_value / (scenarios.selected * scenarios.contact_cost)).all()


def test_tie_breaking_is_deterministic(customers):
    first = campaign_analysis(customers)[0]
    second = campaign_analysis(customers)[0]
    assert first.equals(second)



def test_campaign_default_matches_production_model_path_and_has_no_leakage(customers):
    from telco_da.campaign import fit_scoring_model

    train = customers.loc[customers.is_training.eq(1)].copy()
    model = fit_scoring_model(train)
    explicit_ranking, explicit_scenarios = campaign_analysis(customers, model)
    default_ranking, default_scenarios, default_train = campaign_analysis(customers)
    assert set(default_train.customerID).isdisjoint(set(customers.loc[customers.is_training.eq(0), "customerID"]))
    assert len(default_train) == int(customers.is_training.eq(1).sum())
    assert explicit_ranking.equals(default_ranking)
    assert explicit_scenarios.equals(default_scenarios)


def test_campaign_compatibility_split_without_marker_is_mutually_exclusive(customers):
    ranking, scenarios, train = campaign_analysis(customers.drop(columns="is_training"))
    assert not ranking.empty and not scenarios.empty
    assert len(train) + round(len(customers) * 0.2) == len(customers)


def test_build_outbound_call_list_uses_scoring_model(customers):
    from telco_da.campaign import build_outbound_call_list, fit_scoring_model

    model = fit_scoring_model(customers.loc[customers.is_training.eq(1)])
    outbound = build_outbound_call_list(customers, model)
    assert outbound.customerID.is_unique
    assert outbound.priority_rank.tolist() == list(range(1, len(outbound) + 1))
    assert outbound.expected_mrr_at_risk.is_monotonic_decreasing
