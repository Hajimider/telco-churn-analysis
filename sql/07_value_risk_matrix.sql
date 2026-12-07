-- Customer value-risk quadrants using only the stratified training split for risk rates and threshold.
WITH risk AS (
    SELECT Contract, tenure_segment, 1.0 * SUM(churn_flag) / COUNT(*) AS risk_rate
    FROM customers
    WHERE is_training = 1
    GROUP BY Contract, tenure_segment
), overall AS (
    SELECT 1.0 * SUM(churn_flag) / COUNT(*) AS churn_rate
    FROM customers
    WHERE is_training = 1
), classified AS (
    SELECT c.*,
           CASE
               WHEN c.high_value = 1 AND r.risk_rate >= o.churn_rate THEN '高价值高风险'
               WHEN c.high_value = 1 THEN '高价值低风险'
               WHEN r.risk_rate >= o.churn_rate THEN '低价值高风险'
               ELSE '低价值低风险'
           END AS quadrant
    FROM customers AS c
    JOIN risk AS r USING (Contract, tenure_segment)
    CROSS JOIN overall AS o
)
SELECT quadrant, COUNT(*) AS customers, SUM(churn_flag) AS churned,
       1.0 * SUM(churn_flag) / COUNT(*) AS churn_rate,
       AVG(MonthlyCharges) AS avg_monthly_charge,
       SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS churned_mrr
FROM classified
GROUP BY quadrant
ORDER BY quadrant;
