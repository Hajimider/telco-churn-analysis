import math

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import chi2_contingency, mannwhitneyu, norm
from sklearn.linear_model import LogisticRegression
from statsmodels.stats.outliers_influence import variance_inflation_factor


def localize_feature(name: str) -> str:
    labels = {
        "const": "截距项（基准参考，不判共线）",
        "InternetService_Fiber optic": "网络类型：光纤",
        "InternetService_No": "网络类型：无网络",
        "Contract_One year": "合同：一年",
        "Contract_Two year": "合同：两年",
        "Partner_Yes": "伴侣：是",
        "Dependents_Yes": "家属：是",
        "OnlineSecurity_Yes": "在线安全：是",
        "OnlineSecurity_No internet service": "在线安全：无网络服务",
        "TechSupport_Yes": "技术支持：是",
        "TechSupport_No internet service": "技术支持：无网络服务",
        "PaperlessBilling_Yes": "无纸化账单：是",
        "PaymentMethod_Credit card (automatic)": "支付方式：信用卡（自动）",
        "PaymentMethod_Electronic check": "支付方式：电子支票",
        "PaymentMethod_Mailed check": "支付方式：邮寄支票",
        "Tenure per 12 months": "在网时长（每增 12 月）",
        "Monthly charge per $10": "月费（每增 $10）",
        "Senior citizen": "老年客户",
    }
    return labels.get(name, name)


def sample_size_two_proportions(p1: float, p2: float, alpha: float = 0.05, power: float = 0.8) -> int:
    if not 0 < p1 < 1 or not 0 < p2 < 1 or p1 == p2:
        raise ValueError("p1 and p2 must be distinct probabilities between 0 and 1")
    pbar = (p1 + p2) / 2
    first = norm.ppf(1 - alpha / 2) * math.sqrt(2 * pbar * (1 - pbar))
    second = norm.ppf(power) * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    return math.ceil((first + second) ** 2 / (p1 - p2) ** 2)


def dimension_tests(df: pd.DataFrame, columns: dict[str, str]) -> pd.DataFrame:
    rows = []
    for dimension, column in columns.items():
        table = pd.crosstab(df[column], df["churn_flag"])
        _chi2, p_value, _, _ = chi2_contingency(table)
        churn_rates = df.groupby(column, observed=True)["churn_flag"].mean()
        rate_range = float(churn_rates.max() - churn_rates.min())
        rows.append({"dimension": dimension, "p_value": p_value, "churn_rate_range": rate_range})
    return pd.DataFrame(rows).sort_values(["churn_rate_range", "p_value"], ascending=[False, True]).reset_index(drop=True)


def mann_whitney_charges(df: pd.DataFrame) -> dict[str, float]:
    churned = df.loc[df.churn_flag.eq(1), "MonthlyCharges"]
    retained = df.loc[df.churn_flag.eq(0), "MonthlyCharges"]
    statistic, p_value = mannwhitneyu(churned, retained, alternative="two-sided")
    return {
        "churned_median": float(churned.median()),
        "retained_median": float(retained.median()),
        "u_statistic": float(statistic),
        "p_value": float(p_value),
    }


def driver_odds_ratios(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    categorical = ["Contract", "Partner", "Dependents", "InternetService", "OnlineSecurity", "TechSupport", "PaperlessBilling", "PaymentMethod"]
    features = pd.get_dummies(df[categorical], drop_first=True, dtype=float)
    features["Tenure per 12 months"] = df.tenure / 12
    features["Monthly charge per $10"] = df.MonthlyCharges / 10
    features["Senior citizen"] = df.SeniorCitizen.astype(float)
    model = LogisticRegression(penalty="l2", solver="lbfgs", max_iter=1000, random_state=42)
    model.fit(features, df.churn_flag)
    odds_ratios = pd.DataFrame({
        "feature": features.columns,
        "coefficient": model.coef_[0],
        "odds_ratio": np.exp(model.coef_[0]),
    }).sort_values("odds_ratio", ascending=False).reset_index(drop=True)

    design = sm.add_constant(features, has_constant="add")
    vif = pd.DataFrame({
        "feature": design.columns,
        "vif": [variance_inflation_factor(design.to_numpy(), index) for index in range(design.shape[1])],
    })
    return odds_ratios, vif
