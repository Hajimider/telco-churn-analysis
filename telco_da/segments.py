import pandas as pd

from .stats import wilson_interval

DIMENSIONS = {
    "合同类型": "Contract",
    "在网时长": "tenure_segment",
    "月费分段": "monthly_fee_segment",
    "支付方式": "PaymentMethod",
    "网络类型": "network_type",
    "是否老年": "senior",
    "家庭状态": "family_status",
    "无纸化账单": "paperless",
    "增值服务数": "service_count",
}


def segment_table(df: pd.DataFrame) -> pd.DataFrame:
    total_churn = int(df.churn_flag.sum())
    overall_rate = float(df.churn_flag.mean())
    rows = []
    for dimension, column in DIMENSIONS.items():
        for segment, group in df.groupby(column, observed=True):
            n = len(group)
            churned = int(group.churn_flag.sum())
            lo, hi = wilson_interval(churned, n)
            rows.append(
                {
                    "dimension": dimension,
                    "segment": str(segment),
                    "customers": n,
                    "churned": churned,
                    "churn_rate": churned / n,
                    "wilson_low": lo,
                    "wilson_high": hi,
                    "lift": (churned / n / overall_rate) if overall_rate else 0,
                    "churn_share": churned / total_churn if total_churn else 0,
                    "churned_mrr": float(group.loc[group.churn_flag.eq(1), "MonthlyCharges"].sum()),
                }
            )
    return pd.DataFrame(rows)


def cross_table(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.groupby(["Contract", "tenure_segment"], observed=True)
        .agg(customers=("customerID", "size"), churned=("churn_flag", "sum"), churn_rate=("churn_flag", "mean"))
        .reset_index()
    )


def tenure_curve(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.groupby(["Contract", "tenure"], observed=True)
        .agg(customers=("customerID", "size"), churn_rate=("churn_flag", "mean"))
        .reset_index()
    )


def pareto_table(df: pd.DataFrame) -> pd.DataFrame:
    out = (
        df.groupby(["Contract", "tenure_segment"], observed=True)
        .agg(
            churned_mrr=("MonthlyCharges", lambda x: float(x[df.loc[x.index, "churn_flag"].eq(1)].sum())),
            churned=("churn_flag", "sum"),
            customers=("customerID", "size"),
        )
        .reset_index()
    )
    out = out.rename(columns={"Contract": "contract", "tenure_segment": "tenure_segment"}).sort_values(
        "churned_mrr", ascending=False
    )
    out["segment"] = out.contract.astype(str) + " × " + out.tenure_segment.astype(str)
    out["dimension"] = "合同 × 在网分段"
    total = out.churned_mrr.sum()
    out["exposure_share"] = out.churned_mrr / total if total else 0
    out["cumulative_share"] = out.exposure_share.cumsum()
    out["exposure_rank"] = range(1, len(out) + 1)
    return out


def value_risk_matrix(df: pd.DataFrame) -> pd.DataFrame:
    risk = df.groupby(["Contract", "tenure_segment"], observed=True).churn_flag.mean().rename("risk_rate")
    out = df.join(risk, on=["Contract", "tenure_segment"])
    out["value_group"] = out.high_value.map({1: "高价值", 0: "低价值"})
    out["risk_group"] = out.risk_rate.ge(out.churn_flag.mean()).map({True: "高风险", False: "低风险"})
    out["quadrant"] = out.value_group + out.risk_group
    return (
        out.groupby("quadrant")
        .agg(
            customers=("customerID", "size"),
            churned=("churn_flag", "sum"),
            churn_rate=("churn_flag", "mean"),
            churned_mrr=("MonthlyCharges", lambda x: float(x[df.loc[x.index, "churn_flag"].eq(1)].sum())),
        )
        .reset_index()
    )
