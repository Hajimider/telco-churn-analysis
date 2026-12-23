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


def evaluate_experiment(assignment: pd.DataFrame, results: pd.DataFrame, alpha: float = .05) -> dict:
    if not 0 < alpha < 1:
        raise ValueError("显著性水平必须在 0 和 1 之间")
    missing = set(RESULT_COLUMNS).difference(results)
    if missing:
        raise ValueError(f"回传缺少列：{', '.join(sorted(missing))}")
    if assignment.empty or not assignment.arm.isin(ARMS).all() or assignment.customerID.duplicated().any():
        raise ValueError("分组必须使用唯一客户编号并包含有效组别")
    if results.customerID.duplicated().any() or set(results.customerID) != set(assignment.customerID):
        raise ValueError("ITT 需要每位已分组客户恰好回传一行，请核对客户编号")
    joined = assignment[["customerID", "arm"]].merge(results[RESULT_COLUMNS], on="customerID", validate="one_to_one")
    for column in RESULT_COLUMNS[1:]:
        joined[column] = pd.to_numeric(joined[column], errors="coerce")
        if not np.isfinite(joined[column].to_numpy(dtype=float)).all() or joined[column].lt(0).any():
            raise ValueError(f"{column} 必须为有限非负数")
    if not joined.churned.isin([0, 1]).all():
        raise ValueError("churned 必须为 0 或 1")
    by_arm = joined.groupby("arm").agg(
        n=("churned", "size"), churned=("churned", "sum"),
        revenue=("retained_revenue", "mean"), cost=("contact_cost", "mean"),
    ).reindex(ARMS)
    if by_arm.n.isna().any():
        raise ValueError("实验组和对照组都必须有样本")
    n_c, n_t = (int(n) for n in by_arm.n)
    u_c, u_t = (int(n) for n in by_arm.churned)
    p_c, p_t = u_c / n_c, u_t / n_t
    reduction = p_c - p_t
    pooled = (u_c + u_t) / (n_c + n_t)
    se_pooled = np.sqrt(pooled * (1 - pooled) * (1 / n_c + 1 / n_t))
    z = reduction / se_pooled if se_pooled else 0.0

    # Newcombe-Wilson difference interval remains meaningful at boundary rates.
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
    srm = chisquare([n_c, n_t])
    return {
        "control_n": n_c, "treatment_n": n_t, "control_churn_rate": p_c, "treatment_churn_rate": p_t,
        "srm_chi2": float(srm.statistic), "srm_p_value": float(srm.pvalue),
        "churn_reduction": reduction, "z_statistic": float(z), "p_value": float(2 * norm.sf(abs(z))),
        "ci_low": float(reduction - np.hypot(p_c - lo_c, hi_t - p_t)),
        "ci_high": float(reduction + np.hypot(hi_c - p_c, p_t - lo_t)),
        "incremental_revenue": inc_revenue, "incremental_cost": inc_cost, "net_value": net,
        "roi": net / inc_cost if inc_cost > 0 else None,
    }


def simulate_returns(assignment: pd.DataFrame, seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    treatment = assignment.arm.eq(TREATMENT)
    churned = (rng.random(len(assignment)) < np.where(treatment, .21, .27)).astype(int)
    return pd.DataFrame({
        "customerID": assignment.customerID,
        "churned": churned,
        "retained_revenue": (1 - churned) * rng.integers(180, 300, len(assignment)),
        "contact_cost": np.where(treatment, 30, 0),
    })
