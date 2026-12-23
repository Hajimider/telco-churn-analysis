import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

from .config import CAMPAIGN_COSTS, CAMPAIGN_SUCCESS, RETAIN_MONTHS_OPTIONS, SEED
from .stats import logistic_features

CAPACITIES = (.05, .10, .20, .30)
RULE = "分组规则"
LOGIT = "逻辑回归概率"
EXPECTED_MRR = "期望挽回月费"
EXPERIENCE = "在网不超过12个月"
RANDOM = "随机选择期望"
METHODS = (RULE, LOGIT, EXPECTED_MRR, EXPERIENCE, RANDOM)


def fit_scoring_model(train: pd.DataFrame) -> LogisticRegression:
    if not train.is_training.eq(1).all():
        raise ValueError("打分模型只接受训练集")
    model = LogisticRegression(solver="lbfgs", max_iter=1000, random_state=SEED)
    return model.fit(logistic_features(train), train.churn_flag)


def campaign_analysis(df: pd.DataFrame, model: LogisticRegression | None = None) -> tuple[pd.DataFrame, pd.DataFrame] | tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    legacy = model is None
    source = df.copy()
    if "is_training" in source.columns:
        train = source.loc[source.is_training.eq(1)].copy()
        holdout = source.loc[source.is_training.eq(0)].copy()
    else:
        # Compatibility input without a pre-defined split. Create mutually
        # exclusive, stratified partitions and mark them for model fitting.
        from sklearn.model_selection import train_test_split

        train, holdout = train_test_split(
            source,
            test_size=0.2,
            random_state=SEED,
            stratify=source["churn_flag"],
        )
        train = train.assign(is_training=1)
        holdout = holdout.assign(is_training=0)
    if train.empty or holdout.empty:
        raise ValueError("train and holdout partitions must both contain rows")
    if model is None:
        model = fit_scoring_model(train)
    elif not train.is_training.eq(1).all():
        raise ValueError("scoring model training rows must be marked is_training=1")
    risk_columns = ["Contract", "tenure_segment", "PaymentMethod"]
    risk_rates = train.groupby(risk_columns, observed=True).churn_flag.mean()
    holdout["rule_score"] = pd.MultiIndex.from_frame(holdout[risk_columns]).map(risk_rates).fillna(train.churn_flag.mean())
    holdout["experience_score"] = holdout.tenure.le(12).astype(int)
    holdout["risk_prob"] = model.predict_proba(logistic_features(holdout))[:, 1]
    holdout["expected_mrr"] = holdout.risk_prob * holdout.MonthlyCharges
    holdout["churned_mrr"] = holdout.MonthlyCharges.where(holdout.churn_flag.eq(1), 0.0)

    labels = holdout.churn_flag
    baseline = float(labels.mean())
    total_mrr = float(holdout.churned_mrr.sum())
    arpu = float(train.MonthlyCharges.mean())
    rankings, scenarios = [], []
    for method, score in zip(METHODS, ("rule_score", "risk_prob", "expected_mrr", "experience_score", None)):
        ordered = None if score is None else holdout.sort_values([score, "customerID"], ascending=[False, True])
        auc = .5 if score is None else roc_auc_score(labels, holdout[score])
        # PR-AUC uses the non-interpolated average precision convention.
        pr_auc = baseline if score is None else average_precision_score(labels, holdout[score])
        for capacity in CAPACITIES:
            n = max(1, round(len(holdout) * capacity))
            if ordered is None:
                hits, covered_mrr = n * baseline, n / len(holdout) * total_mrr
                hit_avg_monthly_charge = float(holdout.MonthlyCharges.mean())
            else:
                selected = ordered.head(n)
                hits, covered_mrr = int(selected.churn_flag.sum()), float(selected.churned_mrr.sum())
                hit_avg_monthly_charge = float(selected.MonthlyCharges.mean())
            hit_rate = hits / n
            rankings.append({
                "capacity": capacity, "method": method, "selected": n, "hits": hits,
                "hit_rate": hit_rate, "lift": hit_rate / baseline, "roc_auc": auc, "pr_auc": pr_auc,
                "covered_churn_mrr": covered_mrr, "covered_churn_mrr_share": covered_mrr / total_mrr if total_mrr else 0.0,
                "hit_avg_monthly_charge": hit_avg_monthly_charge,
            })
            if method != RULE:
                continue
            for cost in CAMPAIGN_COSTS:
                for success in CAMPAIGN_SUCCESS:
                    for months in RETAIN_MONTHS_OPTIONS:
                        retained = hits * success
                        revenue = retained * arpu * months
                        reference_revenue = retained * hit_avg_monthly_charge * months
                        reference_net = reference_revenue - n * cost
                        scenarios.append({
                            "capacity": capacity, "contact_cost": cost, "success_rate": success,
                            "retain_months": months, "selected": n, "expected_retained": retained,
                            "expected_value": revenue, "net_value": revenue - n * cost,
                            "hit_avg_monthly_charge": hit_avg_monthly_charge,
                            "reference_expected_value": reference_revenue,
                            "reference_net_value": reference_net,
                            "reference_roi": reference_net / (n * cost) if n * cost > 0 else None,
                        })
    result = (pd.DataFrame(rankings), pd.DataFrame(scenarios))
    return (*result, train) if legacy else result


def build_outbound_call_list(df: pd.DataFrame, model: LogisticRegression) -> pd.DataFrame:
    columns = [
        "priority_rank", "customerID", "risk_prob", "risk_tier", "MonthlyCharges", "expected_mrr_at_risk",
        "Contract", "tenure_segment", "recommended_action",
    ]
    active = df.loc[df.Churn.eq("No")].copy()
    if active.empty:
        return pd.DataFrame(columns=columns)
    active["risk_prob"] = model.predict_proba(logistic_features(active))[:, 1]
    active["risk_tier"] = pd.cut(active.risk_prob, [-1, .30, .60, 1], labels=["低", "中", "高"], right=False)
    active["risk_tier"] = active.risk_tier.astype("string").fillna("高")
    active["expected_mrr_at_risk"] = active.risk_prob * active.MonthlyCharges
    active = active.sort_values(["expected_mrr_at_risk", "risk_prob", "customerID"], ascending=[False, False, True])
    active.insert(0, "priority_rank", range(1, len(active) + 1))
    active["recommended_action"] = "低优先级，保留常规触达"
    active.loc[active.risk_tier.eq("中"), "recommended_action"] = "复核月费与套餐使用情况"
    active.loc[active.risk_tier.eq("高"), "recommended_action"] = "优先外呼，核查账单及服务体验"
    return active[columns].reset_index(drop=True)
