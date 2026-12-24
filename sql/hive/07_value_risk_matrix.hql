-- ============================================================================
-- 07_value_risk_matrix.hql
-- 业务口径：仅使用训练集阈值划分价值风险四象限，同时输出历史总量与当前在网可入组人数；
--           未在训练集出现的组合回退至训练集整体流失率。
-- 迁移说明：与 sql/07_value_risk_matrix.sql 口径 100% 一致
-- 调优提示：
--   1. 使用 CONCAT(...) 替代原双竖线拼接符，避免 Hive 语法不兼容；
--   2. 使用显式 JOIN ON c.Contract = r.Contract AND c.tenure_segment = r.tenure_segment；
--   3. risk 与 overall 均为小表，添加 /*+ MAPJOIN(r, o) */ 消除大表 Shuffle；
--   4. 所有子查询均带 WHERE dt = '${biz_date}'（训练集过滤 is_training = 1 防泄漏）。
-- ============================================================================

WITH risk AS (
    SELECT
        Contract,
        tenure_segment,
        CAST(COALESCE(SUM(churn_flag), 0) AS DOUBLE) / NULLIF(CAST(COUNT(*) AS DOUBLE), 0.0) AS risk_rate
    FROM dwd_telco_customer_wide
    WHERE dt = '${biz_date}'
      AND is_training = 1
    GROUP BY Contract, tenure_segment
),
overall AS (
    SELECT
        CAST(COALESCE(SUM(churn_flag), 0) AS DOUBLE) / NULLIF(CAST(COUNT(*) AS DOUBLE), 0.0) AS churn_rate
    FROM dwd_telco_customer_wide
    WHERE dt = '${biz_date}'
      AND is_training = 1
),
classified AS (
    SELECT /*+ MAPJOIN(r, o) */
        c.churn_flag,
        c.Churn,
        CAST(c.MonthlyCharges AS DOUBLE) AS monthly_charges,
        CONCAT(
            CASE WHEN c.high_value = 1 THEN '高价值' ELSE '低价值' END,
            CASE WHEN COALESCE(r.risk_rate, o.churn_rate) >= o.churn_rate THEN '高风险' ELSE '低风险' END
        ) AS quadrant
    FROM dwd_telco_customer_wide AS c
    LEFT JOIN risk AS r
        ON c.Contract = r.Contract
       AND c.tenure_segment = r.tenure_segment
    CROSS JOIN overall AS o
    WHERE c.dt = '${biz_date}'
)
INSERT OVERWRITE TABLE ads_telco_value_risk_matrix PARTITION (dt = '${biz_date}')
SELECT
    quadrant                                                                             AS quadrant,
    COUNT(*)                                                                             AS customers,
    COALESCE(SUM(churn_flag), 0)                                                         AS churned,
    COALESCE(SUM(CASE WHEN Churn = 'No' THEN 1 ELSE 0 END), 0)                           AS active_customers,
    CAST(COALESCE(SUM(churn_flag), 0) AS DOUBLE) / NULLIF(CAST(COUNT(*) AS DOUBLE), 0.0) AS churn_rate,
    AVG(monthly_charges)                                                                 AS avg_monthly_charge,
    COALESCE(SUM(CASE WHEN churn_flag = 1 THEN monthly_charges ELSE 0.0 END), 0.0)       AS churned_mrr
FROM classified
GROUP BY quadrant
DISTRIBUTE BY quadrant
SORT BY quadrant;
