-- Nine customer dimensions, summarized by churn rate and monthly-fee exposure.
WITH overall AS (
    SELECT 1.0 * SUM(churn_flag) / COUNT(*) AS overall_rate, SUM(churn_flag) AS total_churn
    FROM customers
), segments AS (
    SELECT '合同类型' AS dimension, Contract AS segment, COUNT(*) AS customers, SUM(churn_flag) AS churned,
           SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS churned_mrr
    FROM customers GROUP BY Contract
    UNION ALL
    SELECT '在网时长', tenure_segment, COUNT(*), SUM(churn_flag), SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END)
    FROM customers GROUP BY tenure_segment
    UNION ALL
    SELECT '月费分段', monthly_fee_segment, COUNT(*), SUM(churn_flag), SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END)
    FROM customers GROUP BY monthly_fee_segment
    UNION ALL
    SELECT '支付方式', PaymentMethod, COUNT(*), SUM(churn_flag), SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END)
    FROM customers GROUP BY PaymentMethod
    UNION ALL
    SELECT '网络类型', network_type, COUNT(*), SUM(churn_flag), SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END)
    FROM customers GROUP BY network_type
    UNION ALL
    SELECT '老年客户', senior, COUNT(*), SUM(churn_flag), SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END)
    FROM customers GROUP BY senior
    UNION ALL
    SELECT '家庭状态', family_status, COUNT(*), SUM(churn_flag), SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END)
    FROM customers GROUP BY family_status
    UNION ALL
    SELECT '无纸化账单', paperless, COUNT(*), SUM(churn_flag), SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END)
    FROM customers GROUP BY paperless
    UNION ALL
    SELECT '增值服务数', CAST(service_count AS TEXT), COUNT(*), SUM(churn_flag), SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END)
    FROM customers GROUP BY service_count
)
SELECT s.dimension, s.segment, s.customers, s.churned,
       1.0 * s.churned / s.customers AS churn_rate,
       (1.0 * s.churned / s.customers) / o.overall_rate AS lift,
       1.0 * s.churned / o.total_churn AS churn_share,
       s.churned_mrr,
       RANK() OVER (PARTITION BY s.dimension ORDER BY 1.0 * s.churned / s.customers DESC) AS rate_rank
FROM segments AS s CROSS JOIN overall AS o
ORDER BY s.dimension, rate_rank, s.segment;
