import pandas as pd
import pytest

from telco_da.transform import transform_customers


@pytest.fixture(scope="session")
def customers():
    frame = pd.DataFrame(
        {
            "customerID": ["a", "b", "c", "d"],
            "gender": ["F", "M", "F", "M"],
            "SeniorCitizen": [0, 1, 0, 0],
            "Partner": ["No", "Yes", "No", "Yes"],
            "Dependents": ["No", "No", "Yes", "Yes"],
            "PhoneService": ["Yes"] * 4,
            "MultipleLines": ["No"] * 4,
            "InternetService": ["DSL", "Fiber optic", "No", "DSL"],
            "OnlineSecurity": ["No", "Yes", "No internet service", "Yes"],
            "OnlineBackup": ["No"] * 4,
            "DeviceProtection": ["No"] * 4,
            "TechSupport": ["No", "Yes", "No internet service", "No"],
            "StreamingTV": ["No"] * 4,
            "StreamingMovies": ["No"] * 4,
            "Contract": ["Month-to-month", "One year", "Two year", "Month-to-month"],
            "PaperlessBilling": ["Yes", "No", "No", "Yes"],
            "PaymentMethod": ["Electronic check", "Mailed check", "Credit card (automatic)", "Electronic check"],
            "MonthlyCharges": [70.0, 50.0, 20.0, 80.0],
            "TotalCharges": ["", "50", "40", "80"],
            "tenure": [0, 1, 2, 3],
            "Churn": ["Yes", "No", "No", "Yes"],
        }
    )
    frame["TotalCharges"] = pd.to_numeric(frame["TotalCharges"].replace("", "0"))
    return transform_customers(frame)
