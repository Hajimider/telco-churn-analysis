import logging

from telco_da.campaign import build_outbound_call_list, campaign_analysis, fit_scoring_model
from telco_da.config import DATA, SQL_DIR
from telco_da.db import connect_mysql, load_customers_table, run_sql_files
from telco_da.experiment import balance_check, build_ab_assignment
from telco_da.load import load_customers
from telco_da.report import export_results
from telco_da.segments import DIMENSIONS
from telco_da.stats import dimension_tests, driver_odds_ratios, sample_size_two_proportions
from telco_da.transform import transform_customers

logger = logging.getLogger(__name__)


def main() -> None:
    source, quality = load_customers(DATA)
    customers = transform_customers(source)
    model = fit_scoring_model(customers.loc[customers.is_training.eq(1)])
    campaign, scenarios = campaign_analysis(customers, model)
    assignment = build_ab_assignment(customers)

    conn = connect_mysql()
    try:
        load_customers_table(conn, customers)
        sql_results = run_sql_files(conn, SQL_DIR)
    finally:
        conn.close()

    quadrant = sql_results["07_value_risk_matrix"].set_index("quadrant").loc["高价值高风险"]
    rate = float(quadrant.churn_rate)
    historical, eligible = int(quadrant.customers), int(quadrant.active_customers)
    sample_sizes = {
        "baseline_churn_rate": rate,
        "mde_5pp_per_group": sample_size_two_proportions(rate, rate - .05),
        "mde_8pp_per_group": sample_size_two_proportions(rate, rate - .08),
        "historical_customers": historical,
        "historical_per_group": historical // 2,
        "eligible_customers": eligible,
        "eligible_per_group": eligible // 2,
    }
    odds_ratios, vif, pseudo_r2 = driver_odds_ratios(customers, include_pseudo_r2=True)
    extras = {
        "dimension_tests": dimension_tests(customers, DIMENSIONS),
        "driver_odds_ratios": odds_ratios,
        "vif": vif,
        "campaign_capacity": campaign,
        "campaign_scenarios": scenarios,
        "data_quality": quality,
        "outbound_call_list": build_outbound_call_list(customers, model),
        "ab_assignment": assignment,
        "ab_balance": balance_check(customers, assignment),
    }
    summary = export_results(sql_results, extras, customers, sample_sizes, pseudo_r2)
    logger.info(
        "Analysis complete: %s customers, churn rate %.2f%%, 8pp/arm %s, 5pp/arm %s",
        f"{summary['customers']:,}", 100 * summary["churn_rate"],
        f"{sample_sizes['mde_8pp_per_group']:,}", f"{sample_sizes['mde_5pp_per_group']:,}",
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main()
