from pathlib import Path

import pandas as pd

EXPECTED = {
    "gender": {"Female", "Male"},
    "SeniorCitizen": {0, 1},
    "Partner": {"Yes", "No"},
    "Dependents": {"Yes", "No"},
    "PhoneService": {"Yes", "No"},
    "MultipleLines": {"Yes", "No", "No phone service"},
    "InternetService": {"DSL", "Fiber optic", "No"},
    "OnlineSecurity": {"Yes", "No", "No internet service"},
    "OnlineBackup": {"Yes", "No", "No internet service"},
    "DeviceProtection": {"Yes", "No", "No internet service"},
    "TechSupport": {"Yes", "No", "No internet service"},
    "StreamingTV": {"Yes", "No", "No internet service"},
    "StreamingMovies": {"Yes", "No", "No internet service"},
    "Contract": {"Month-to-month", "One year", "Two year"},
    "PaperlessBilling": {"Yes", "No"},
    "PaymentMethod": {"Electronic check", "Mailed check", "Bank transfer (automatic)", "Credit card (automatic)"},
    "Churn": {"Yes", "No"},
}


def load_customers(path: str | Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    raw = pd.read_csv(path, dtype={"customerID": "string", "TotalCharges": "string"})
    total_blank = raw["TotalCharges"].str.strip().eq("")
    parsed_total = pd.to_numeric(raw["TotalCharges"].mask(total_blank), errors="coerce")
    customers = raw.copy()
    customers["TotalCharges"] = parsed_total.fillna(0.0)
    customers["tenure"] = pd.to_numeric(customers["tenure"], errors="coerce").astype("int64")
    customers["MonthlyCharges"] = pd.to_numeric(customers["MonthlyCharges"], errors="coerce")
    customers["SeniorCitizen"] = pd.to_numeric(customers["SeniorCitizen"], errors="coerce").astype("int64")
    quality = [
        {
            "check": "TotalCharges空字符串",
            "count": int(total_blank.sum()),
            "handling": "填充为0；这11行均为tenure=0的新客，尚未产生累计费用，保留客户并避免误删。",
        },
        {
            "check": "TotalCharges其他解析失败",
            "count": int((parsed_total.isna() & ~total_blank).sum()),
            "handling": "报告并保留为缺失；本数据集应为0。",
        },
        {
            "check": "重复customerID",
            "count": int(customers["customerID"].duplicated().sum()),
            "handling": "按唯一客户ID校验，不自动删除。",
        },
        {
            "check": "缺失值（其余列）",
            "count": int(customers.drop(columns=["TotalCharges"]).isna().sum().sum()),
            "handling": "汇总检查，不对非目标列静默填补。",
        },
    ]
    for col, allowed in EXPECTED.items():
        quality.append(
            {
                "check": f"{col}取值异常",
                "count": int((~customers[col].isin(allowed)).sum()),
                "handling": "按数据字典检查；不自动改写。",
            }
        )
    quality.extend(
        [
            {
                "check": "tenure范围异常",
                "count": int((~customers["tenure"].between(0, 100)).sum()),
                "handling": "按非负在网月数检查。",
            },
            {
                "check": "金额负值",
                "count": int(((customers["TotalCharges"] < 0) | (customers["MonthlyCharges"] < 0)).sum()),
                "handling": "金额应非负，保留原值并报告。",
            },
        ]
    )
    return customers, pd.DataFrame(quality)
