import pandas as pd
import pytest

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


def test_partial_returns_report_missing_and_srm(customers):
    from scipy.stats import chisquare, norm

    assignment = build_ab_assignment(customers)
    returns = simulate_returns(assignment)
    control_pool = assignment.loc[assignment.arm.eq(CONTROL), "customerID"]
    treatment_pool = assignment.loc[assignment.arm.eq(TREATMENT), "customerID"]
    drop_n = max(1, min(len(control_pool) - 1, int(len(control_pool) * 0.8)))
    control_ids = control_pool.head(drop_n)
    partial = returns.loc[~returns.customerID.isin(control_ids)].copy()
    outcome = evaluate_experiment(assignment, partial)
    assert outcome["missing_control"] == len(control_ids)
    assert outcome["missing_treatment"] == 0
    assert outcome["return_rate"] == pytest.approx(len(partial) / len(assignment))
    expected_srm = chisquare(
        [outcome["control_n"], outcome["treatment_n"]],
        f_exp=[len(partial) * 0.5, len(partial) * 0.5],
    )
    assert outcome["srm_chi2"] == pytest.approx(float(expected_srm.statistic))
    assert outcome["srm_p_value"] == pytest.approx(float(expected_srm.pvalue))
    assert outcome["srm_warning"] is True

    # Symmetric equal-count partial returns must not trigger a false SRM chi-square mismatch.
    equal_n = min(len(control_pool), len(treatment_pool)) - 2
    sym_ids = pd.concat([control_pool.head(equal_n), treatment_pool.head(equal_n)])
    symmetric = returns.loc[returns.customerID.isin(sym_ids)].copy()
    sym_outcome = evaluate_experiment(assignment, symmetric)
    assert sym_outcome["srm_chi2"] == pytest.approx(0.0)
    assert sym_outcome["srm_p_value"] == pytest.approx(1.0)
    assert sym_outcome["missing_control"] > 0 and sym_outcome["missing_treatment"] > 0
    assert sym_outcome["srm_warning"] is True

    # Exact numerical check on a deterministic experiment (full + asymmetric SRM drop).
    small_assign = pd.DataFrame(
        {"customerID": [f"C{i}" for i in range(40)] + [f"T{i}" for i in range(40)], "arm": [CONTROL] * 40 + [TREATMENT] * 40}
    )
    small_res = pd.DataFrame(
        {
            "customerID": small_assign["customerID"],
            "churned": ([1] * 20 + [0] * 20) + ([1] * 10 + [0] * 30),
            "retained_revenue": [50.0] * 40 + [80.0] * 40,
            "contact_cost": [0.0] * 40 + [10.0] * 40,
        }
    )
    exact = evaluate_experiment(small_assign, small_res)
    assert exact["control_churn_rate"] == pytest.approx(0.5)
    assert exact["treatment_churn_rate"] == pytest.approx(0.25)
    assert exact["churn_reduction"] == pytest.approx(0.25)
    pooled = 30 / 80
    expected_p = float(2 * norm.sf(abs(0.25 / ((pooled * (1 - pooled) * (1 / 40 + 1 / 40)) ** 0.5))))
    assert exact["p_value"] == pytest.approx(expected_p)
    assert exact["incremental_revenue"] == pytest.approx(1200.0)
    assert exact["incremental_cost"] == pytest.approx(400.0)
    assert exact["net_value"] == pytest.approx(800.0)
    assert exact["roi"] == pytest.approx(2.0)
    assert exact["srm_chi2"] == pytest.approx(0.0)
    assert exact["srm_p_value"] == pytest.approx(1.0)
    assert exact["srm_warning"] is False

    # Asymmetric drop (10 vs 40): Pearson chi2 = 18.0, p < 0.0001 -> true SRM alert.
    asym_res = small_res.iloc[30:].copy()
    asym = evaluate_experiment(small_assign, asym_res)
    assert asym["missing_control"] == 30 and asym["missing_treatment"] == 0
    assert asym["srm_chi2"] == pytest.approx(18.0)
    assert asym["srm_p_value"] < 0.0001
    assert asym["srm_warning"] is True


def test_results_customer_ids_are_trimmed_and_invalid_ids_rejected(customers):
    assignment = build_ab_assignment(customers)
    returns = simulate_returns(assignment)
    padded = returns.copy()
    padded["customerID"] = padded.customerID.map(lambda value: f"  {value} ")
    assert evaluate_experiment(assignment, padded)["return_rate"] == 1.0
    duplicate = pd.concat([returns, returns.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="duplicate"):
        evaluate_experiment(assignment, duplicate)
    unknown = returns.copy()
    unknown.loc[0, "customerID"] = "UNKNOWN"
    with pytest.raises(ValueError, match="unknown"):
        evaluate_experiment(assignment, unknown)


def test_balance_check_constant_covariates_have_zero_smd(customers):
    assignment = build_ab_assignment(customers)
    constant = customers.copy()
    constant["MonthlyCharges"] = 42.0
    constant["tenure"] = 12
    balance = balance_check(constant, assignment)
    assert (balance.loc[balance.test.str.startswith("SMD"), "smd"] == 0).all()
