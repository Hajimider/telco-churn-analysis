import pandas as pd

SERVICE_COLUMNS = [
    "OnlineSecurity", "OnlineBackup", "DeviceProtection", "TechSupport", "StreamingTV", "StreamingMovies",
]


def transform_customers(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["churn_flag"] = out["Churn"].eq("Yes").astype("int64")
    out["tenure_segment"] = pd.cut(
        out["tenure"], [-1, 6, 12, 24, 48, float("inf")],
        labels=["0-6", "7-12", "13-24", "25-48", "49+"], ordered=True,
    ).astype(str)
    out["monthly_fee_segment"] = pd.cut(
        out["MonthlyCharges"], [-float("inf"), 35, 65, 90, float("inf")],
        labels=["低于35", "35-65", "65-90", "90及以上"], right=False,
    ).astype(str)
    out["service_count"] = out[SERVICE_COLUMNS].eq("Yes").sum(axis=1).astype("int64")
    out["network_type"] = out["InternetService"]
    out["senior"] = out["SeniorCitizen"].map({0: "否", 1: "是"})
    out["family_status"] = "无伴侣且无家属"
    out.loc[out.Partner.eq("Yes"), "family_status"] = "有伴侣"
    out.loc[out.Dependents.eq("Yes"), "family_status"] = "有家属"
    out.loc[out.Partner.eq("Yes") & out.Dependents.eq("Yes"), "family_status"] = "有伴侣及家属"
    out["paperless"] = out["PaperlessBilling"].map({"Yes": "是", "No": "否"})
    out["high_value"] = (out["MonthlyCharges"] > out["MonthlyCharges"].median()).astype("int64")
    return out
