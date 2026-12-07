from telco_da.stats import sample_size_two_proportions


def test_sample_size_monotonically_decreases_as_detectable_effect_grows():
    samples = [sample_size_two_proportions(0.565, 0.565 - effect) for effect in (0.05, 0.08, 0.10)]
    assert samples == sorted(samples, reverse=True)

