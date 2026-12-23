import pandas as pd
import pytest

from telco_da.load import load_customers


def test_load_fills_only_blank_zero_tenure_and_preserves_parse_failures(tmp_path, raw_customers):
    path = tmp_path / "customers.csv"
    raw = raw_customers.copy()
    raw.loc[0, "TotalCharges"] = ""
    raw.loc[0, "tenure"] = 0
    raw.loc[1, "TotalCharges"] = "bad-value"
    raw.loc[1, "tenure"] = 3
    raw.to_csv(path, index=False)
    customers, quality = load_customers(path)
    assert customers.loc[0, "TotalCharges"] == 0
    assert pd.isna(customers.loc[1, "TotalCharges"])
    assert quality.loc[quality.check.eq("TotalCharges 其他解析失败"), "count"].item() == 1


def test_load_rejects_missing_columns_and_duplicate_customer_ids(tmp_path, raw_customers):
    missing = tmp_path / "missing.csv"
    raw_customers.drop(columns="Contract").to_csv(missing, index=False)
    with pytest.raises(ValueError, match="必填列"):
        load_customers(missing)

    duplicate = tmp_path / "duplicate.csv"
    raw = raw_customers.copy()
    raw.loc[1, "customerID"] = raw.loc[0, "customerID"]
    raw.to_csv(duplicate, index=False)
    with pytest.raises(ValueError, match="唯一"):
        load_customers(duplicate)
