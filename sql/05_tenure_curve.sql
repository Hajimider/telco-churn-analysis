-- Cross-sectional churn by contract and current tenure month.
SELECT Contract AS contract, tenure, COUNT(*) AS customers, SUM(churn_flag) AS churned,
       1.0 * SUM(churn_flag) / COUNT(*) AS churn_rate
FROM customers
GROUP BY Contract, tenure
ORDER BY Contract, tenure;
