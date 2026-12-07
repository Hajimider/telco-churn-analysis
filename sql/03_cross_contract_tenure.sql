-- Churn by contract type and tenure segment.
SELECT Contract AS contract, tenure_segment, COUNT(*) AS customers, SUM(churn_flag) AS churned,
       1.0 * SUM(churn_flag) / COUNT(*) AS churn_rate
FROM customers
GROUP BY Contract, tenure_segment
ORDER BY Contract, tenure_segment;
