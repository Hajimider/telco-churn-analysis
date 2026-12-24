-- 整体与在网客户规模。未在训练集出现的组合使用训练集整体流失率。
WITH risk AS (
    SELECT
        Contract,
        tenure_segment,
        CAST(SUM(churn_flag) AS DOUBLE) / COUNT(*) AS risk_rate
    FROM customers
    WHERE is_training = 1
    GROUP BY Contract, tenure_segment
),
overall AS (
    SELECT CAST(SUM(churn_flag) AS DOUBLE) / COUNT(*) AS churn_rate
    FROM customers
    WHERE is_training = 1
),
classified AS (
    SELECT
        c.churn_flag,
        c.Churn,
        c.MonthlyCharges,
        CONCAT(
            CASE WHEN c.high_value = 1 THEN '高价值' ELSE '低价值' END,
            CASE WHEN COALESCE(r.risk_rate, o.churn_rate) >= o.churn_rate THEN '高风险' ELSE '低风险' END
        ) AS quadrant
    FROM customers AS c
    LEFT JOIN risk AS r
        ON c.Contract = r.Contract AND c.tenure_segment = r.tenure_segment
    CROSS JOIN overall AS o
)
SELECT
    quadrant,
    COUNT(*) AS customers,
    CAST(SUM(churn_flag) AS SIGNED) AS churned,
    CAST(SUM(CASE WHEN Churn = 'No' THEN 1 ELSE 0 END) AS SIGNED) AS active_customers,
    CAST(SUM(churn_flag) AS DOUBLE) / COUNT(*) AS churn_rate,
    CAST(SUM(MonthlyCharges) AS DOUBLE) / COUNT(*) AS avg_monthly_charge,
    CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE) AS churned_mrr
FROM classified
GROUP BY quadrant
ORDER BY quadrant;
