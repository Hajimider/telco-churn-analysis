import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, chisquare, norm

from .config import SEED
from .segments import classify_value_risk

CONTROL, TREATMENT = "对照组", "实验组"
ARMS = [CONTROL, TREATMENT]
RESULT_COLUMNS = ["customerID", "churned", "retained_revenue", "contact_cost"]


def build_ab_assignment(df: pd.DataFrame, seed: int = SEED) -> pd.DataFrame:
    classified = classify_value_risk(df)
    pool = classified.loc[classified.Churn.eq("No") & classified.quadrant.eq("高价值高风险")].copy()
    pool["stratum"] = pool.Contract + " × " + pool.tenure_segment
    rng = np.random.default_rng(seed)
    extra_arm = int(rng.integers(2))
    rows = []
    for stratum, group in pool.groupby("stratum", sort=True):
        ids = rng.permutation(sorted(group.customerID)).tolist()
        n_control = len(ids) // 2 + int(len(ids) % 2 == 1 and extra_arm == 0)
        if len(ids) % 2:
            extra_arm = 1 - extra_arm
        rows.extend((customer_id, stratum, ARMS[i >= n_control], seed) for i, customer_id in enumerate(ids))
    return pd.DataFrame(rows, columns=["customerID", "stratum", "arm", "seed"])


def balance_check(df: pd.DataFrame, assignment: pd.DataFrame) -> pd.DataFrame:
    joined = assignment.merge(df, on="customerID", validate="one_to_one")
    rows = []
    for column, label in (("MonthlyCharges", "月费"), ("tenure", "在网时长")):
        control = joined.loc[joined.arm.eq(CONTROL), column]
        treatment = joined.loc[joined.arm.eq(TREATMENT), column]
        sd = np.sqrt((control.var(ddof=1) + treatment.var(ddof=1)) / 2)
        difference = float(treatment.mean() - control.mean())
        smd = difference / sd if sd > 0 else (0.0 if difference == 0 else np.nan)
        rows.append({"covariate": label, "test": "SMD（实验组减对照组）", "smd": smd, "p_value": np.nan})
    for column, label in (("Contract", "合同类型"), ("InternetService", "网络类型")):
        table = pd.crosstab(joined.arm, joined[column])
        p_value = chi2_contingency(table, correction=False)[1] if min(table.shape) > 1 else np.nan
        rows.append({"covariate": label, "test": "Pearson 卡方", "smd": np.nan, "p_value": p_value})
    return pd.DataFrame(rows)


def evaluate_experiment(
    assignment: pd.DataFrame,
    results: pd.DataFrame,
    alpha: float = .05,
    expected_control_share: float = .5,
) -> dict:
    """Evaluate an ITT experiment, allowing a partial return subset.

    Assignment remains the source of truth for arm labels. Returned rows must
    be unique, known assigned customers, and contain valid outcome values. A
    missing return is reported and contributes to the SRM warning rather than
    preventing evaluation.
    """
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1")
    if not 0 < expected_control_share < 1:
        raise ValueError("expected_control_share must be between 0 and 1")
    missing = set(RESULT_COLUMNS).difference(results.columns)
    if missing:
        raise ValueError(f"missing return columns: {', '.join(sorted(missing))}")
    if assignment.empty:
        raise ValueError("assignment must not be empty")

    assigned = assignment.copy()
    returned = results.loc[:, RESULT_COLUMNS].copy()
    assigned["customerID"] = assigned["customerID"].astype(str).str.strip()
    returned["customerID"] = returned["customerID"].astype(str).str.strip()
    if (
        assigned["customerID"].eq("").any()
        or returned["customerID"].eq("").any()
        or not assigned.arm.isin(ARMS).all()
        or assigned.customerID.duplicated().any()
    ):
        raise ValueError("assignment must contain unique customerID values and valid arms")
    if returned.customerID.duplicated().any():
        raise ValueError("results contains duplicate customerID values")
    unknown = set(returned.customerID).difference(assigned.customerID)
    if unknown:
        raise ValueError("results contains unknown customerID values")

    joined = assigned[["customerID", "arm"]].merge(returned, on="customerID", validate="one_to_one")
    for column in RESULT_COLUMNS[1:]:
        joined[column] = pd.to_numeric(joined[column], errors="coerce")
        values = joined[column].to_numpy(dtype=float)
        if not np.isfinite(values).all() or joined[column].lt(0).any():
            raise ValueError(f"{column} must contain finite non-negative values")
    if not joined.churned.isin([0, 1]).all():
        raise ValueError("churned must be 0 or 1")

    by_arm = joined.groupby("arm").agg(
        n=("churned", "size"), churned=("churned", "sum"),
        revenue=("retained_revenue", "mean"), cost=("contact_cost", "mean"),
    ).reindex(ARMS)
    if by_arm.n.isna().any() or (by_arm.n == 0).any():
        raise ValueError("both control and treatment groups need at least one returned row")
    n_c, n_t = (int(n) for n in by_arm.n)
    u_c, u_t = (int(n) for n in by_arm.churned)
    p_c, p_t = u_c / n_c, u_t / n_t
    reduction = p_c - p_t
    pooled = (u_c + u_t) / (n_c + n_t)
    se_pooled = np.sqrt(pooled * (1 - pooled) * (1 / n_c + 1 / n_t))
    z = reduction / se_pooled if se_pooled else 0.0

    z_crit = norm.ppf(1 - alpha / 2)
    intervals = []
    for rate, n in ((p_c, n_c), (p_t, n_t)):
        denom = 1 + z_crit**2 / n
        center = (rate + z_crit**2 / (2 * n)) / denom
        half = z_crit * np.sqrt(rate * (1 - rate) / n + z_crit**2 / (4 * n**2)) / denom
        intervals.append((center - half, center + half))
    (lo_c, hi_c), (lo_t, hi_t) = intervals

    inc_revenue = float((by_arm.revenue[TREATMENT] - by_arm.revenue[CONTROL]) * n_t)
    inc_cost = float((by_arm.cost[TREATMENT] - by_arm.cost[CONTROL]) * n_t)
    net = inc_revenue - inc_cost
    n_total = len(assigned)
    n_returned = n_c + n_t
    srm = chisquare(
        [n_c, n_t],
        f_exp=[n_returned * expected_control_share, n_returned * (1 - expected_control_share)],
    )
    assigned_control = int(assigned.arm.eq(CONTROL).sum())
    assigned_treatment = int(assigned.arm.eq(TREATMENT).sum())
    missing_control = assigned_control - n_c
    missing_treatment = assigned_treatment - n_t
    return_rate = float(n_returned / n_total)
    srm_warning = bool(float(srm.pvalue) < .01 or missing_control > 0 or missing_treatment > 0)

    stratified = {
        "stratified_churn_reduction": None,
        "stratified_se": None,
        "stratified_p_value": None,
        "stratified_ci_low": None,
        "stratified_ci_high": None,
        "strata_used": None,
    }
    if "stratum" in assigned.columns:
        stratified_joined = assigned[["customerID", "stratum"]].merge(
            joined[["customerID", "arm", "churned"]], on="customerID", how="inner", validate="one_to_one",
        )
        strata = []
        for stratum_name, group in stratified_joined.dropna(subset=["stratum"]).groupby("stratum", sort=True, observed=True):
            control = group.loc[group.arm.eq(CONTROL), "churned"]
            treatment = group.loc[group.arm.eq(TREATMENT), "churned"]
            if control.empty or treatment.empty:
                continue
            assigned_n = int(assigned.stratum.eq(stratum_name).sum())
            strata.append((assigned_n, control.mean(), treatment.mean(), len(control), len(treatment)))
        if len(strata) > 1:
            total = sum(item[0] for item in strata)
            weights = np.asarray([item[0] / total for item in strata], dtype=float)
            differences = np.asarray([item[1] - item[2] for item in strata], dtype=float)
            variances = np.asarray([
                item[1] * (1 - item[1]) / item[3] + item[2] * (1 - item[2]) / item[4]
                for item in strata
            ])
            stratified_ate = float(np.dot(weights, differences))
            stratified_se = float(np.sqrt(np.sum(weights**2 * variances)))
            stratified_z = stratified_ate / stratified_se if stratified_se else (0.0 if stratified_ate == 0 else np.inf)
            stratified.update({
                "stratified_churn_reduction": stratified_ate,
                "stratified_se": stratified_se,
                "stratified_p_value": float(2 * norm.sf(abs(stratified_z))),
                "stratified_ci_low": float(stratified_ate - z_crit * stratified_se),
                "stratified_ci_high": float(stratified_ate + z_crit * stratified_se),
                "strata_used": len(strata),
            })
    return {
        "control_n": n_c, "treatment_n": n_t, "control_churn_rate": p_c, "treatment_churn_rate": p_t,
        "srm_chi2": float(srm.statistic), "srm_p_value": float(srm.pvalue),
        "churn_reduction": reduction, "z_statistic": float(z), "p_value": float(2 * norm.sf(abs(z))),
        "ci_low": float(reduction - np.hypot(p_c - lo_c, hi_t - p_t)),
        "ci_high": float(reduction + np.hypot(hi_c - p_c, p_t - lo_t)),
        "incremental_revenue": inc_revenue, "incremental_cost": inc_cost, "net_value": net,
        "roi": net / inc_cost if inc_cost > 0 else None,
        "assigned_control": assigned_control, "assigned_treatment": assigned_treatment,
        "missing_control": missing_control, "missing_treatment": missing_treatment,
        "return_rate": return_rate, "srm_warning": srm_warning,
        **stratified,
    }


def simulate_returns(
    assignment: pd.DataFrame, seed: int = SEED, control_rate: float = .528, treatment_rate: float = .448,
) -> pd.DataFrame:
    if not 0 <= control_rate <= 1 or not 0 <= treatment_rate <= 1:
        raise ValueError("control_rate and treatment_rate must be between 0 and 1")
    rng = np.random.default_rng(seed)
    treatment = assignment.arm.eq(TREATMENT)
    churned = (rng.random(len(assignment)) < np.where(treatment, treatment_rate, control_rate)).astype(int)
    return pd.DataFrame({
        "customerID": assignment.customerID,
        "churned": churned,
        "retained_revenue": (1 - churned) * rng.integers(180, 300, len(assignment)),
        "contact_cost": np.where(treatment, 30, 0),
    })
