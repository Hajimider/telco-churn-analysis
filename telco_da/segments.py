import pandas as pd

DIMENSIONS = {
    "合同类型": "Contract",
    "在网时长": "tenure_segment",
    "月费分段": "monthly_fee_segment",
    "支付方式": "PaymentMethod",
    "网络类型": "network_type",
    "老年客户": "senior",
    "家庭状态": "family_status",
    "无纸化账单": "paperless",
    "增值服务数": "service_count",
}


def value_risk_matrix(df: pd.DataFrame, risk_reference: pd.DataFrame) -> pd.DataFrame:
    keys = ["Contract", "tenure_segment"]
    risk_rates = risk_reference.groupby(keys, observed=True).churn_flag.mean()
    out = df.join(risk_rates.rename("risk_rate"), on=keys)
    threshold = float(risk_reference.churn_flag.mean())
    out["value_group"] = out.high_value.map({1: "高价值", 0: "低价值"})
    out["risk_group"] = out.risk_rate.ge(threshold).map({True: "高风险", False: "低风险"})
    out["quadrant"] = out.value_group + out.risk_group
    return (
        out.groupby("quadrant", observed=True)
        .agg(
            customers=("customerID", "size"),
            churned=("churn_flag", "sum"),
            churn_rate=("churn_flag", "mean"),
            avg_monthly_charge=("MonthlyCharges", "mean"),
            churned_mrr=("MonthlyCharges", lambda values: float(values[out.loc[values.index, "churn_flag"].eq(1)].sum())),
        )
        .reset_index()
    )
