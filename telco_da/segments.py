import pandas as pd

from .stats import wilson_interval

CUBE_COLUMNS = [
    "Contract", "network_type", "tenure_segment", "monthly_fee_segment",
    "PaymentMethod", "senior", "family_status", "paperless", "service_count",
]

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


def segment_cube(df: pd.DataFrame) -> pd.DataFrame:
    """Build a privacy-safe cube for interactive cross-dimensional filtering."""
    cube = (
        df.groupby(CUBE_COLUMNS, observed=True, dropna=False)
        .agg(
            customers=("churn_flag", "size"),
            churned=("churn_flag", "sum"),
            churned_mrr=("MonthlyCharges", lambda values: float(values[df.loc[values.index, "churn_flag"].eq(1)].sum())),
        )
        .reset_index()
    )
    return cube


def aggregate_cube(
    cube: pd.DataFrame,
    dimension: str,
    filters: dict[str, str] | None = None,
    *,
    min_customers: int = 30,
) -> tuple[pd.DataFrame, int, dict[str, float]]:
    """Aggregate a filtered cube into one analysis dimension and calculate intervals."""
    selected = cube.copy()
    for column, value in (filters or {}).items():
        if value != "全部":
            selected = selected.loc[selected[column].astype(str).eq(str(value))]
    total_customers = int(selected.customers.sum())
    total_churned = int(selected.churned.sum())
    total_exposure = float(selected.churned_mrr.sum())
    overall_rate = total_churned / total_customers if total_customers else 0.0
    grouped = selected.groupby(dimension, observed=True, dropna=False).agg(
        customers=("customers", "sum"),
        churned=("churned", "sum"),
        churned_mrr=("churned_mrr", "sum"),
    ).reset_index().rename(columns={dimension: "segment"})
    grouped["churn_rate"] = grouped.churned.div(grouped.customers.where(grouped.customers.ne(0)))
    intervals = grouped.apply(lambda row: wilson_interval(int(row.churned), int(row.customers)), axis=1)
    grouped["wilson_low"] = [value[0] for value in intervals]
    grouped["wilson_high"] = [value[1] for value in intervals]
    grouped["lift"] = grouped.churn_rate.div(overall_rate) if overall_rate else 0.0
    grouped["exposure_share"] = grouped.churned_mrr.div(total_exposure) if total_exposure else 0.0
    hidden = int(grouped.customers.lt(min_customers).sum())
    grouped = grouped.loc[grouped.customers.ge(min_customers)].sort_values("churn_rate", ascending=False).reset_index(drop=True)
    return grouped, hidden, {"customers": total_customers, "churned": total_churned, "churned_mrr": total_exposure, "churn_rate": overall_rate}


def cross_table(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.groupby(["Contract", "tenure_segment"], observed=True)
        .agg(customers=("customerID", "size"), churned=("churn_flag", "sum"), churn_rate=("churn_flag", "mean"))
        .reset_index()
    )


def network_tech_table(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.groupby(["network_type", "TechSupport"], observed=True)
        .agg(customers=("churn_flag", "size"), churned=("churn_flag", "sum"))
        .reset_index()
        .assign(churn_rate=lambda table: table.churned / table.customers)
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
            avg_monthly_charge=("MonthlyCharges", "mean"),
            churned_mrr=("MonthlyCharges", lambda x: float(x[df.loc[x.index, "churn_flag"].eq(1)].sum())),
        )
        .reset_index()
    )
