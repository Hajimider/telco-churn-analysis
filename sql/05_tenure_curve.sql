-- Cross-sectional churn by contract and current tenure month.
SELECT
    Contract AS contract,
    tenure,
    COUNT(*) AS customers,
    CAST(SUM(churn_flag) AS SIGNED) AS churned,
    CAST(SUM(churn_flag) AS DOUBLE) / COUNT(*) AS churn_rate
FROM customers
GROUP BY Contract, tenure
ORDER BY Contract, tenure;
