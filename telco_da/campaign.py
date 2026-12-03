import pandas as pd

from .config import CAMPAIGN_COSTS, CAMPAIGN_SUCCESS, RETAIN_MONTHS, SEED
from .stats import wilson_interval


def campaign_analysis(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    risk_col = ["Contract", "tenure_segment", "PaymentMethod"]
    shuffled = df.sample(frac=1, random_state=SEED).copy()
    split = int(len(shuffled) * 0.8)
    train, holdout = shuffled.iloc[:split], shuffled.iloc[split:].copy()
    rates = train.groupby(risk_col).churn_flag.mean()
    holdout["rule_score"] = pd.MultiIndex.from_frame(holdout[risk_col]).map(rates).fillna(train.churn_flag.mean())
    holdout["experience_score"] = holdout.tenure.le(12).astype(int)
    total_churn = int(holdout.churn_flag.sum())
    rows, scenarios = [], []
    for capacity in (0.05, 0.1, 0.2, 0.3):
        n = max(1, round(len(holdout) * capacity))
        for method, score in (("规则分组打分", "rule_score"), ("经验规则：在网不超过12个月", "experience_score")):
            selected = holdout.sort_values(score, ascending=False).head(n)
            hits = int(selected.churn_flag.sum())
            rate = hits / n
            lo, hi = wilson_interval(hits, n)
            rows.append(
                {
                    "capacity": capacity,
                    "method": method,
                    "selected": n,
                    "hits": hits,
                    "hit_rate": rate,
                    "wilson_low": lo,
                    "wilson_high": hi,
                    "lift": rate / (total_churn / len(holdout)) if total_churn else 0,
                }
            )
        random_hits = n * total_churn / len(holdout)
        random_low, random_high = wilson_interval(round(random_hits), n)
        rows.append(
            {
                "capacity": capacity,
                "method": "随机选择期望",
                "selected": n,
                "hits": random_hits,
                "hit_rate": total_churn / len(holdout),
                "wilson_low": random_low,
                "wilson_high": random_high,
                "lift": 1.0,
            }
        )
        rule_hits = rows[-3]["hits"]
        for cost in CAMPAIGN_COSTS:
            for success in CAMPAIGN_SUCCESS:
                scenarios.append(
                    {
                        "capacity": capacity,
                        "contact_cost": cost,
                        "success_rate": success,
                        "retain_months": RETAIN_MONTHS,
                        "selected": n,
                        "expected_retained": rule_hits * success,
                        "expected_value": rule_hits * success * df.MonthlyCharges.mean() * RETAIN_MONTHS,
                        "net_value": rule_hits * success * df.MonthlyCharges.mean() * RETAIN_MONTHS - n * cost,
                        "label": "情景假设/假设值，非实测",
                    }
                )
    return pd.DataFrame(rows), pd.DataFrame(scenarios)
