import math

import pandas as pd
from sklearn.model_selection import train_test_split

from .config import CAMPAIGN_COSTS, CAMPAIGN_SUCCESS, RETAIN_MONTHS, SEED


def campaign_analysis(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    holdout_size = max(2, math.ceil(len(df) * 0.2))
    train, holdout = train_test_split(
        df,
        test_size=holdout_size,
        random_state=SEED,
        stratify=df.churn_flag,
    )
    risk_columns = ["Contract", "tenure_segment", "PaymentMethod"]
    risk_rates = train.groupby(risk_columns, observed=True).churn_flag.mean()
    holdout = holdout.copy()
    holdout["rule_score"] = pd.MultiIndex.from_frame(holdout[risk_columns]).map(risk_rates).fillna(train.churn_flag.mean())
    holdout["experience_score"] = holdout.tenure.le(12).astype(int)
    total_churn_rate = float(holdout.churn_flag.mean())
    ranking_rows, scenario_rows = [], []
    for capacity in (0.05, 0.1, 0.2, 0.3):
        selected_count = max(1, round(len(holdout) * capacity))
        ranked = {}
        for method, score in (("分组规则", "rule_score"), ("在网不超过12个月", "experience_score")):
            selected = holdout.sort_values([score, "customerID"], ascending=[False, True], kind="mergesort").head(selected_count)
            hits = int(selected.churn_flag.sum())
            ranked[method] = hits
            ranking_rows.append({
                "capacity": capacity,
                "method": method,
                "selected": selected_count,
                "hits": hits,
                "hit_rate": hits / selected_count,
                "lift": hits / selected_count / total_churn_rate if total_churn_rate else 0,
            })
        expected_hits = selected_count * total_churn_rate
        ranking_rows.append({
            "capacity": capacity,
            "method": "随机选择期望",
            "selected": selected_count,
            "hits": expected_hits,
            "hit_rate": total_churn_rate,
            "lift": 1.0,
        })
        for cost in CAMPAIGN_COSTS:
            for success in CAMPAIGN_SUCCESS:
                retained = ranked["分组规则"] * success
                revenue = retained * float(df.MonthlyCharges.mean()) * RETAIN_MONTHS
                scenario_rows.append({
                    "capacity": capacity,
                    "contact_cost": cost,
                    "success_rate": success,
                    "retain_months": RETAIN_MONTHS,
                    "selected": selected_count,
                    "expected_retained": retained,
                    "expected_value": revenue,
                    "net_value": revenue - selected_count * cost,
                })
    return pd.DataFrame(ranking_rows), pd.DataFrame(scenario_rows), train
