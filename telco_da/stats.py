import math

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import chi2_contingency, mannwhitneyu, norm
from statsmodels.stats.multitest import multipletests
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
        "TechSupport_Yes": "技术支持：是",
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
        churn_rates = df.groupby(column, observed=True)["churn_flag"].mean()
        effect_degrees = min(table.shape) - 1
        if effect_degrees > 0:
            chi2, p_value, _, _ = chi2_contingency(table, correction=False)
            cramers_v = math.sqrt(chi2 / (table.to_numpy().sum() * effect_degrees))
        else:
            p_value, cramers_v = np.nan, np.nan
        rows.append({
            "dimension": dimension,
            "p_value": p_value,
            "cramers_v": cramers_v,
            "churn_rate_range": float(churn_rates.max() - churn_rates.min()),
        })
    result = pd.DataFrame(rows)
    valid = result.p_value.notna()
    for column, method in (("p_adj_fdr", "fdr_bh"), ("p_adj_bonferroni", "bonferroni")):
        result[column] = np.nan
        if valid.any():
            result.loc[valid, column] = multipletests(result.loc[valid, "p_value"], method=method)[1]
    return result.sort_values(["churn_rate_range", "p_value"], ascending=[False, True]).reset_index(drop=True)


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


def logistic_features(df: pd.DataFrame) -> pd.DataFrame:
    levels = {
        "Contract": ["One year", "Two year"],
        "InternetService": ["Fiber optic", "No"],
        "PaymentMethod": ["Credit card (automatic)", "Electronic check", "Mailed check"],
        "Partner": ["Yes"],
        "Dependents": ["Yes"],
        "OnlineSecurity": ["Yes"],
        "TechSupport": ["Yes"],
        "PaperlessBilling": ["Yes"],
    }
    allowed = {
        "Contract": {"Month-to-month", "One year", "Two year"},
        "InternetService": {"DSL", "Fiber optic", "No"},
        "PaymentMethod": {"Bank transfer (automatic)", "Credit card (automatic)", "Electronic check", "Mailed check"},
        "Partner": {"Yes", "No"},
        "Dependents": {"Yes", "No"},
        "OnlineSecurity": {"Yes", "No", "No internet service"},
        "TechSupport": {"Yes", "No", "No internet service"},
        "PaperlessBilling": {"Yes", "No"},
    }
    for column, values in allowed.items():
        if column not in df:
            raise ValueError(f"missing categorical column: {column}")
        if df[column].isna().any() or not df[column].isin(values).all():
            raise ValueError(f"{column} must contain non-null valid categories")
    features = pd.DataFrame(
        {
            f"{column}_{level}": df[column].eq(level).fillna(False).astype(float)
            for column, values in levels.items()
            for level in values
        },
        index=df.index,
    )
    features["Tenure per 12 months"] = df.tenure.astype(float) / 12
    features["Monthly charge per $10"] = df.MonthlyCharges.astype(float) / 10
    features["Senior citizen"] = df.SeniorCitizen.astype(float)
    return features


def driver_odds_ratios(df: pd.DataFrame, include_pseudo_r2: bool = False) -> tuple[pd.DataFrame, pd.DataFrame] | tuple[pd.DataFrame, pd.DataFrame, float]:
    train = df.loc[df.is_training.eq(1)]
    features = logistic_features(train)
    design = sm.add_constant(features, has_constant="add")
    matrix = design.to_numpy()
    if np.linalg.matrix_rank(matrix) != matrix.shape[1]:
        raise ValueError("训练集逻辑回归存在完全共线或常量特征")
    model = sm.Logit(train.churn_flag, design)
    result = model.fit(method="newton", maxiter=100, disp=False, warn_convergence=False)
    if not result.mle_retvals["converged"]:
        result = model.fit(method="bfgs", maxiter=500, disp=False)
        if not result.mle_retvals["converged"]:
            raise ValueError("训练集逻辑回归未收敛")
    interval = np.exp(result.conf_int())
    odds_ratios = pd.DataFrame({
        "feature": design.columns,
        "coefficient": result.params.to_numpy(),
        "odds_ratio": np.exp(result.params.to_numpy()),
        "ci_low": interval.iloc[:, 0].to_numpy(),
        "ci_high": interval.iloc[:, 1].to_numpy(),
        "p_value": result.pvalues.to_numpy(),
        "significant": result.pvalues.lt(.05).to_numpy(),
    })
    odds_ratios = odds_ratios.loc[odds_ratios.feature.ne("const")].sort_values(
        "odds_ratio", ascending=False, ignore_index=True,
    )
    vif = pd.DataFrame({
        "feature": design.columns,
        "vif": [variance_inflation_factor(matrix, index) for index in range(matrix.shape[1])],
    })
    if include_pseudo_r2:
        return odds_ratios, vif, float(result.prsquared)
    return odds_ratios, vif
