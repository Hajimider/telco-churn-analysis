-- Nine customer dimensions, summarized by churn rate and monthly-fee exposure.
WITH overall AS (
    SELECT
        CAST(SUM(churn_flag) AS DOUBLE) / COUNT(*) AS overall_rate,
        CAST(SUM(churn_flag) AS SIGNED) AS total_churn
    FROM customers
),
segments AS (
    SELECT '合同类型' AS dimension, Contract AS segment, COUNT(*) AS customers,
           CAST(SUM(churn_flag) AS SIGNED) AS churned,
           CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE) AS churned_mrr
    FROM customers GROUP BY Contract
    UNION ALL
    SELECT '在网时长', tenure_segment, COUNT(*),
           CAST(SUM(churn_flag) AS SIGNED),
           CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE)
    FROM customers GROUP BY tenure_segment
    UNION ALL
    SELECT '月费分段', monthly_fee_segment, COUNT(*),
           CAST(SUM(churn_flag) AS SIGNED),
           CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE)
    FROM customers GROUP BY monthly_fee_segment
    UNION ALL
    SELECT '支付方式', PaymentMethod, COUNT(*),
           CAST(SUM(churn_flag) AS SIGNED),
           CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE)
    FROM customers GROUP BY PaymentMethod
    UNION ALL
    SELECT '网络类型', network_type, COUNT(*),
           CAST(SUM(churn_flag) AS SIGNED),
           CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE)
    FROM customers GROUP BY network_type
    UNION ALL
    SELECT '老年客户', senior, COUNT(*),
           CAST(SUM(churn_flag) AS SIGNED),
           CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE)
    FROM customers GROUP BY senior
    UNION ALL
    SELECT '家庭状态', family_status, COUNT(*),
           CAST(SUM(churn_flag) AS SIGNED),
           CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE)
    FROM customers GROUP BY family_status
    UNION ALL
    SELECT '无纸化账单', paperless, COUNT(*),
           CAST(SUM(churn_flag) AS SIGNED),
           CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE)
    FROM customers GROUP BY paperless
    UNION ALL
    SELECT '增值服务数', CAST(service_count AS CHAR), COUNT(*),
           CAST(SUM(churn_flag) AS SIGNED),
           CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE)
    FROM customers GROUP BY service_count
)
SELECT
    s.dimension,
    s.segment,
    s.customers,
    s.churned,
    CAST(s.churned AS DOUBLE) / s.customers AS churn_rate,
    (CAST(s.churned AS DOUBLE) / s.customers) / NULLIF(o.overall_rate, 0) AS lift,
    CAST(s.churned AS DOUBLE) / NULLIF(o.total_churn, 0) AS churn_share,
    s.churned_mrr,
    RANK() OVER (PARTITION BY s.dimension ORDER BY CAST(s.churned AS DOUBLE) / s.customers DESC) AS rate_rank
FROM segments AS s
CROSS JOIN overall AS o
ORDER BY s.dimension, rate_rank, s.segment;
