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


def classify_value_risk(df: pd.DataFrame) -> pd.DataFrame:
    train = df.loc[df.is_training.eq(1)]
    keys = ["Contract", "tenure_segment"]
    risk_rates = train.groupby(keys, observed=True).churn_flag.mean()
    out = df.join(risk_rates.rename("risk_rate"), on=keys)
    threshold = float(train.churn_flag.mean())
    out["risk_rate"] = out.risk_rate.fillna(threshold)
    out["high_risk"] = out.risk_rate.ge(threshold)
    value_group = out.high_value.map({1: "高价值", 0: "低价值"})
    risk_group = out.high_risk.map({True: "高风险", False: "低风险"})
    out["quadrant"] = value_group + risk_group
    return out
