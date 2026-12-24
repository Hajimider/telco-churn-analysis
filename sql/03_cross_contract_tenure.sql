-- Churn by contract type and tenure segment.
SELECT
    Contract AS contract,
    tenure_segment,
    COUNT(*) AS customers,
    CAST(SUM(churn_flag) AS SIGNED) AS churned,
    CAST(SUM(churn_flag) AS DOUBLE) / COUNT(*) AS churn_rate
FROM customers
GROUP BY Contract, tenure_segment
ORDER BY Contract, tenure_segment;
