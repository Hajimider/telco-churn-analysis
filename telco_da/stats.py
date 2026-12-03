import math

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, mannwhitneyu


def wilson_interval(successes: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n <= 0:
        return (float("nan"), float("nan"))
    p = successes / n
    den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return center - half, center + half


def holm_adjust(p_values: list[float]) -> list[float]:
    p = np.asarray(p_values, dtype=float)
    order = np.argsort(p)
    adj = np.empty(len(p), dtype=float)
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, min(1.0, (len(p) - rank) * p[idx]))
        adj[idx] = running
    return adj.tolist()


def sample_size_two_proportions(p1: float, p2: float, alpha: float = 0.05, power: float = 0.8) -> int:
    from scipy.stats import norm

    pbar = (p1 + p2) / 2
    numerator = norm.ppf(1 - alpha / 2) * math.sqrt(2 * pbar * (1 - pbar)) + norm.ppf(power) * math.sqrt(
        p1 * (1 - p1) + p2 * (1 - p2)
    )
    return math.ceil(numerator * numerator / ((p1 - p2) ** 2))


def dimension_tests(df: pd.DataFrame, columns: dict[str, str]) -> pd.DataFrame:
    rows = []
    for dimension, column in columns.items():
        table = pd.crosstab(df[column], df["churn_flag"])
        chi2, pvalue, _, _ = chi2_contingency(table)
        n = table.to_numpy().sum()
        v = math.sqrt(chi2 / (n * max(1, min(table.shape) - 1)))
        rows.append({"dimension": dimension, "cramers_v": v, "p_value": pvalue})
    if rows:
        adjusted = holm_adjust([r["p_value"] for r in rows])
        for row, p_adj in zip(rows, adjusted):
            row["p_holm"] = p_adj
    return pd.DataFrame(rows).sort_values("cramers_v", ascending=False)


def mann_whitney_charges(df: pd.DataFrame) -> dict[str, float]:
    yes = df.loc[df.churn_flag.eq(1), "MonthlyCharges"]
    no = df.loc[df.churn_flag.eq(0), "MonthlyCharges"]
    stat, pvalue = mannwhitneyu(yes, no, alternative="two-sided")
    return {"u_statistic": float(stat), "p_value": float(pvalue)}
