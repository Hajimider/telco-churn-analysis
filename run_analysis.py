from telco_da.campaign import campaign_analysis
from telco_da.config import DATA, OUTPUTS, SQL_DIR
from telco_da.db import build_sqlite, run_sql_files
from telco_da.load import load_customers
from telco_da.report import export_results
from telco_da.segments import DIMENSIONS
from telco_da.stats import dimension_tests, driver_odds_ratios, sample_size_two_proportions
from telco_da.transform import transform_customers


def main() -> None:
    source, quality = load_customers(DATA)
    customers = transform_customers(source)
    campaign, scenarios, train = campaign_analysis(customers)
    customers["is_training"] = customers.customerID.isin(train.customerID).astype("int64")

    conn = build_sqlite(customers, OUTPUTS / "telco_analysis.sqlite")
    try:
        sql_results = run_sql_files(conn, SQL_DIR)
    finally:
        conn.close()

    tests = dimension_tests(customers, DIMENSIONS)
    odds_ratios, vif = driver_odds_ratios(customers)
    sample_sizes = {
        "mde_5pp_per_group": sample_size_two_proportions(0.565, 0.515),
        "mde_8pp_per_group": sample_size_two_proportions(0.565, 0.485),
    }
    extras = {
        "dimension_tests": tests,
        "driver_odds_ratios": odds_ratios,
        "vif": vif,
        "campaign_capacity": campaign,
        "campaign_scenarios": scenarios,
        "data_quality": quality,
    }
    summary = export_results(sql_results, extras, customers, sample_sizes)
    print(
        "Analysis complete: {:,} customers, churn rate {:.2%}, 8pp/arm {:,}, 5pp/arm {:,}".format(
            summary["customers"],
            summary["churn_rate"],
            sample_sizes["mde_8pp_per_group"],
            sample_sizes["mde_5pp_per_group"],
        )
    )


if __name__ == "__main__":
    main()
