import pandas as pd

from telco_da.experiment import (
    CONTROL,
    TREATMENT,
    balance_check,
    build_ab_assignment,
    evaluate_experiment,
    simulate_returns,
)


def test_ab_assignment_is_reproducible_and_balanced(customers):
    first = build_ab_assignment(customers)
    second = build_ab_assignment(customers)
    pd.testing.assert_frame_equal(first, second)
    assert first.customerID.is_unique
    assert set(first.arm).issubset({CONTROL, TREATMENT})
    balance = balance_check(customers, first)
    assert balance.loc[balance.test.str.startswith("SMD"), "smd"].notna().all()


def test_experiment_evaluator_reports_srm_itt_and_returns(customers):
    assignment = build_ab_assignment(customers)
    result = evaluate_experiment(assignment, simulate_returns(assignment))
    assert result["control_n"] + result["treatment_n"] == len(assignment)
    assert 0 <= result["srm_p_value"] <= 1
    assert 0 <= result["p_value"] <= 1
    assert result["ci_low"] <= result["churn_reduction"] <= result["ci_high"]
    assert result["roi"] is not None
