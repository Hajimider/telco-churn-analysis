import numpy as np
import pandas as pd
import pytest

from telco_da.transform import transform_customers

CATEGORIES = {
    "gender": ["Female", "Male"],
    "Partner": ["Yes", "No"],
    "Dependents": ["Yes", "No"],
    "PhoneService": ["Yes", "No"],
    "MultipleLines": ["Yes", "No", "No phone service"],
    "InternetService": ["DSL", "Fiber optic", "No"],
    "OnlineSecurity": ["Yes", "No", "No internet service"],
    "OnlineBackup": ["Yes", "No", "No internet service"],
    "DeviceProtection": ["Yes", "No", "No internet service"],
    "TechSupport": ["Yes", "No", "No internet service"],
    "StreamingTV": ["Yes", "No", "No internet service"],
    "StreamingMovies": ["Yes", "No", "No internet service"],
    "Contract": ["Month-to-month", "One year", "Two year"],
    "PaperlessBilling": ["Yes", "No"],
    "PaymentMethod": ["Electronic check", "Mailed check", "Bank transfer (automatic)", "Credit card (automatic)"],
    "Churn": ["Yes", "No"],
}


@pytest.fixture(scope="session")
def raw_customers():
    rows = 80
    frame = pd.DataFrame({
        "customerID": [f"TEST-{index:03}" for index in range(rows)],
        "SeniorCitizen": [index % 2 for index in range(rows)],
        "MonthlyCharges": [20.0 + (index * 7 % 100) for index in range(rows)],
        "TotalCharges": ["" if index % 16 == 0 else str(20.0 + (index % 30) * 15) for index in range(rows)],
        "tenure": [0 if index % 16 == 0 else index % 72 + 1 for index in range(rows)],
    })
    for column, values in CATEGORIES.items():
        frame[column] = [values[index % len(values)] for index in range(rows)]
    for internet, values in (("No", "No internet service"),):
        mask = frame.InternetService.eq(internet)
        for column in ("OnlineSecurity", "OnlineBackup", "DeviceProtection", "TechSupport", "StreamingTV", "StreamingMovies"):
            frame.loc[mask, column] = values
    frame["MultipleLines"] = np.where(frame.PhoneService.eq("No"), "No phone service", frame.MultipleLines)
    return frame


@pytest.fixture(scope="session")
def customers(raw_customers):
    frame = raw_customers.copy()
    frame["TotalCharges"] = pd.to_numeric(frame.TotalCharges.replace("", "0"))
    return transform_customers(frame)
