from telco_da.campaign import campaign_analysis


def test_capacity_and_scenarios(customers):
    ranking, scenarios = campaign_analysis(customers)
    assert set(ranking.capacity) == {0.05, 0.1, 0.2, 0.3}
    assert ranking.selected.max() <= len(customers)
    random = ranking[ranking.method.eq("随机选择期望")]
    assert (random.lift == 1).all()
    assert random[["wilson_low", "wilson_high"]].notna().all().all()
    assert (random.wilson_low <= random.hit_rate).all()
    assert (random.hit_rate <= random.wilson_high).all()
    assert scenarios.label.str.contains("非实测").all()
