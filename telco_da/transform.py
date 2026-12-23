import pandas as pd
from sklearn.model_selection import train_test_split

from .config import SEED

SERVICE_COLUMNS = [
    "OnlineSecurity", "OnlineBackup", "DeviceProtection", "TechSupport", "StreamingTV", "StreamingMovies",
]
CATEGORY_LEVELS = {
    "Contract": {"Month-to-month", "One year", "Two year"},
    "InternetService": {"DSL", "Fiber optic", "No"},
    "PaymentMethod": {"Bank transfer (automatic)", "Credit card (automatic)", "Electronic check", "Mailed check"},
}


def training_monthly_fee_median(df: pd.DataFrame) -> float:
    return float(df.loc[df.is_training.eq(1), "MonthlyCharges"].median())


def transform_customers(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for column, levels in CATEGORY_LEVELS.items():
        if column not in out:
            raise ValueError(f"缺少分类列 {column}")
        if out[column].isna().any() or not out[column].isin(levels).all():
            raise ValueError(f"{column} 必须非空且取合法值")
    if not out.Churn.isin(["Yes", "No"]).all():
        raise ValueError("Churn 必须为 Yes 或 No，才能分层抽样")
    if out[["tenure", "MonthlyCharges", "SeniorCitizen"]].isna().any().any():
        raise ValueError("tenure、MonthlyCharges 和 SeniorCitizen 必须为有效数值，才能分析")
    out["churn_flag"] = out["Churn"].eq("Yes").astype("int64")
    holdout_size = max(2, round(len(out) * 0.2))
    if len(out) <= 10:
        train_ids = out.customerID.iloc[: max(2, len(out) - holdout_size)]
    else:
        train_ids, _ = train_test_split(out.customerID, test_size=holdout_size, random_state=SEED, stratify=out.churn_flag)
    out["is_training"] = out.customerID.isin(train_ids).astype("int64")
    out["high_value"] = out.MonthlyCharges.gt(training_monthly_fee_median(out)).astype("int64")
    out["tenure_segment"] = pd.cut(
        out["tenure"], [-1, 6, 12, 24, 48, float("inf")],
        labels=["0-6", "7-12", "13-24", "25-48", "49+"], ordered=True,
    ).astype("string")
    out["monthly_fee_segment"] = pd.cut(
        out["MonthlyCharges"], [-float("inf"), 35, 65, 90, float("inf")],
        labels=["低于35", "35-65", "65-90", "90及以上"], right=False,
    ).astype("string")
    out["service_count"] = out[SERVICE_COLUMNS].eq("Yes").sum(axis=1).astype("int64")
    out["network_type"] = out["InternetService"]
    out["senior"] = out["SeniorCitizen"].map({0: "否", 1: "是"})
    out["family_status"] = "无伴侣且无家属"
    out.loc[out.Partner.eq("Yes"), "family_status"] = "有伴侣"
    out.loc[out.Dependents.eq("Yes"), "family_status"] = "有家属"
    out.loc[out.Partner.eq("Yes") & out.Dependents.eq("Yes"), "family_status"] = "有伴侣及家属"
    out["paperless"] = out["PaperlessBilling"].map({"Yes": "是", "No": "否"})
    return out
