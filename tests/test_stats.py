from telco_da.stats import holm_adjust, sample_size_two_proportions, wilson_interval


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
