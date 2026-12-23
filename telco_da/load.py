from pathlib import Path

import numpy as np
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
REQUIRED = {"customerID", "tenure", "MonthlyCharges", "TotalCharges", *EXPECTED}


def load_customers(path: str | Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    customers = pd.read_csv(path, dtype={"customerID": "string", "TotalCharges": "string"}, keep_default_na=False)
    missing = REQUIRED.difference(customers)
    if missing:
        raise ValueError(f"缺少必填列：{', '.join(sorted(missing))}")
    customer_ids = customers.customerID.str.strip()
    if customer_ids.eq("").any() or customer_ids.duplicated().any():
        raise ValueError("customerID 必须非空且唯一")
    customers["customerID"] = customer_ids

    source_blank = customers.TotalCharges.str.strip().eq("")
    customers = customers.replace(r"^\s*$", pd.NA, regex=True)
    for column in ("tenure", "SeniorCitizen", "MonthlyCharges", "TotalCharges"):
        customers[column] = pd.to_numeric(customers[column], errors="coerce").replace([np.inf, -np.inf], np.nan)
    for column in ("tenure", "SeniorCitizen"):
        numbers = customers[column]
        customers[column] = numbers.where(numbers.mod(1).eq(0) & numbers.abs().lt(2**63)).astype("Int64")

    blank_total = customers.TotalCharges.isna()
    # Distinguish empty source cells from nonempty tokens that failed parsing.
    fill_zero = source_blank & customers.tenure.eq(0).fillna(False)
    customers.loc[fill_zero, "TotalCharges"] = 0.0
    quality_rows = [
        {"check": "TotalCharges 空字符串", "count": int(source_blank.sum()), "handling": "仅 tenure=0 填为 0"},
        {"check": "TotalCharges 空字符串且在网月数非零或缺失", "count": int((source_blank & ~fill_zero).sum()),
         "handling": "保留为缺失"},
        {"check": "TotalCharges 其他解析失败", "count": int((blank_total & ~source_blank).sum()), "handling": "保留为缺失"},
        {"check": "重复 customerID", "count": 0, "handling": "校验通过"},
        {"check": "其他字段缺失", "count": int(customers.drop(columns="TotalCharges").isna().to_numpy().sum()),
         "handling": "汇总检查，不静默填补"},
    ]
    for column, allowed in EXPECTED.items():
        quality_rows.append({
            "check": f"{column} 取值异常",
            "count": int((~customers[column].isin(allowed)).sum()),
            "handling": "按数据字典核查并保留原值",
        })
    quality_rows.extend([
        {"check": "tenure 范围异常", "count": int((~customers.tenure.between(0, 100).fillna(False)).sum()),
         "handling": "记录非预期在网月数"},
        {"check": "金额负值", "count": int(((customers.TotalCharges < 0) | (customers.MonthlyCharges < 0)).sum()),
         "handling": "记录负金额并保留原值"},
    ])
    return customers, pd.DataFrame(quality_rows)
