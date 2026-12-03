from telco_da.campaign import campaign_analysis
from telco_da.config import DATA, OUTPUTS
from telco_da.db import build_sqlite, run_sql_files
from telco_da.load import load_customers
from telco_da.report import export_results
from telco_da.segments import (
    cross_table,
    network_tech_table,
    pareto_table,
    segment_cube,
    segment_table,
    tenure_curve,
    value_risk_matrix,
)
from telco_da.transform import transform_customers


def main() -> None:
    source, quality = load_customers(DATA)
    df = transform_customers(source)
    conn = build_sqlite(df, OUTPUTS / "telco_analysis.sqlite")
    try:
        results = run_sql_files(conn, DATA.parents[1] / "sql")
    finally:
        conn.close()
    results["02_segment_churn"] = segment_table(df)
    results["segment_cube"] = segment_cube(df)
    results["03_cross_contract_tenure"] = cross_table(df)
    results["network_tech"] = network_tech_table(df)
    results["05_tenure_curve"] = tenure_curve(df)
    results["06_pareto_exposure"] = pareto_table(df)
    results["07_value_risk_matrix"] = value_risk_matrix(df)
    campaign, scenarios = campaign_analysis(df)
    summary = export_results(results, df, quality, campaign, scenarios)
    print(
        f"分析完成：{summary['dataset']['customers']} 位客户，流失率 {summary['kpi']['churn_rate']:.2%}；报告已生成。"
    )


if __name__ == "__main__":
    main()

    import runpy

    runpy.run_path("render_docs.py")

