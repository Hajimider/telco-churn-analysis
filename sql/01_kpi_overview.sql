-- Overall customer, churn, and monthly-fee exposure metrics.
SELECT
    COUNT(*) AS customers,
    SUM(churn_flag) AS churned,
    1.0 * SUM(churn_flag) / COUNT(*) AS churn_rate,
    AVG(MonthlyCharges) AS arpu,
    SUM(MonthlyCharges) AS mrr,
    SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS churned_mrr,
    1.0 * SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END)
        / SUM(MonthlyCharges) AS churned_mrr_share
FROM customers;
