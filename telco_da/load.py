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
    blank_total = raw["TotalCharges"].str.strip().eq("")
    parsed_total = pd.to_numeric(raw["TotalCharges"].mask(blank_total), errors="coerce")
    customers = raw.copy()
    customers["TotalCharges"] = parsed_total.fillna(0.0)
    customers["tenure"] = pd.to_numeric(customers["tenure"], errors="coerce").astype("int64")
    customers["MonthlyCharges"] = pd.to_numeric(customers["MonthlyCharges"], errors="coerce")
    customers["SeniorCitizen"] = pd.to_numeric(customers["SeniorCitizen"], errors="coerce").astype("int64")
    quality_rows = [
        {"check": "TotalCharges 空字符串", "count": int(blank_total.sum()), "handling": "填为0，空值均对应 tenure=0 的新客户并予以保留"},
        {"check": "TotalCharges 其他解析失败", "count": int((parsed_total.isna() & ~blank_total).sum()), "handling": "记录并保留为缺失"},
        {"check": "重复 customerID", "count": int(customers.customerID.duplicated().sum()), "handling": "记录重复数，不自动删除"},
        {"check": "其他字段缺失", "count": int(customers.drop(columns=["TotalCharges"]).isna().sum().sum()), "handling": "汇总检查，不静默填补"},
    ]
    for column, allowed in EXPECTED.items():
        quality_rows.append({
            "check": f"{column} 取值异常",
            "count": int((~customers[column].isin(allowed)).sum()),
            "handling": "按数据字典核查并保留原值",
        })
    quality_rows.extend([
        {"check": "tenure 范围异常", "count": int((~customers.tenure.between(0, 100)).sum()), "handling": "记录非预期在网月数"},
        {"check": "金额负值", "count": int(((customers.TotalCharges < 0) | (customers.MonthlyCharges < 0)).sum()), "handling": "记录负金额并保留原值"},
    ])
    return customers, pd.DataFrame(quality_rows)
