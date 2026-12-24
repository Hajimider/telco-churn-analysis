-- Overall customer, churn, and monthly-fee exposure metrics.
SELECT
    COUNT(*) AS customers,
    CAST(SUM(churn_flag) AS SIGNED) AS churned,
    CAST(SUM(churn_flag) AS DOUBLE) / COUNT(*) AS churn_rate,
    CAST(SUM(MonthlyCharges) AS DOUBLE) / COUNT(*) AS arpu,
    CAST(SUM(MonthlyCharges) AS DOUBLE) AS mrr,
    CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE) AS churned_mrr,
    CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE)
        / NULLIF(CAST(SUM(MonthlyCharges) AS DOUBLE), 0) AS churned_mrr_share
FROM customers;
