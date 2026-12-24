-- ============================================================================
-- 02_segment_churn.hql
-- 业务口径：九维分群流失率、Lift、占流失比、月费敞口与维度内 RANK
-- 迁移说明：与 sql/02_segment_churn.sql 口径 100% 一致
-- 调优提示：
--   1. 所有分支均带 WHERE dt = '${biz_date}' 分区裁剪；
--   2. CAST(service_count AS STRING) 替代原字符类型强转；
--   3. overall 仅 1 行，添加 /*+ MAPJOIN(o) */ 避免 CROSS JOIN 产生 Reduce Shuffle；
--   4. 若表规模达到亿级，建议改写为 LATERAL VIEW EXPLODE(ARRAY(...)) 将 9 次扫描合并为 1 次；
--   5. 使用 DISTRIBUTE BY s.dimension SORT BY ... 避免单 Reducer 全局排序瓶颈。
-- ============================================================================

WITH overall AS (
    SELECT
        CAST(COALESCE(SUM(churn_flag), 0) AS DOUBLE) / NULLIF(CAST(COUNT(*) AS DOUBLE), 0.0) AS overall_rate,
        COALESCE(SUM(churn_flag), 0)                                                         AS total_churn
    FROM dwd_telco_customer_wide
    WHERE dt = '${biz_date}'
),
segments AS (
    SELECT
        '合同类型' AS dimension,
        Contract   AS segment,
        COUNT(*)   AS customers,
        NVL(SUM(churn_flag), 0) AS churned,
        NVL(SUM(CASE WHEN churn_flag = 1 THEN CAST(MonthlyCharges AS DOUBLE) ELSE 0.0 END), 0.0) AS churned_mrr
    FROM dwd_telco_customer_wide
    WHERE dt = '${biz_date}'
    GROUP BY Contract

    UNION ALL

    SELECT
        '在网时长'     AS dimension,
        tenure_segment AS segment,
        COUNT(*)       AS customers,
        NVL(SUM(churn_flag), 0) AS churned,
        NVL(SUM(CASE WHEN churn_flag = 1 THEN CAST(MonthlyCharges AS DOUBLE) ELSE 0.0 END), 0.0) AS churned_mrr
    FROM dwd_telco_customer_wide
    WHERE dt = '${biz_date}'
    GROUP BY tenure_segment

    UNION ALL

    SELECT
        '月费分段'          AS dimension,
        monthly_fee_segment AS segment,
        COUNT(*)            AS customers,
        NVL(SUM(churn_flag), 0) AS churned,
        NVL(SUM(CASE WHEN churn_flag = 1 THEN CAST(MonthlyCharges AS DOUBLE) ELSE 0.0 END), 0.0) AS churned_mrr
    FROM dwd_telco_customer_wide
    WHERE dt = '${biz_date}'
    GROUP BY monthly_fee_segment

    UNION ALL

    SELECT
        '支付方式'    AS dimension,
        PaymentMethod AS segment,
        COUNT(*)      AS customers,
        NVL(SUM(churn_flag), 0) AS churned,
        NVL(SUM(CASE WHEN churn_flag = 1 THEN CAST(MonthlyCharges AS DOUBLE) ELSE 0.0 END), 0.0) AS churned_mrr
    FROM dwd_telco_customer_wide
    WHERE dt = '${biz_date}'
    GROUP BY PaymentMethod

    UNION ALL

    SELECT
        '网络类型'   AS dimension,
        network_type AS segment,
        COUNT(*)     AS customers,
        NVL(SUM(churn_flag), 0) AS churned,
        NVL(SUM(CASE WHEN churn_flag = 1 THEN CAST(MonthlyCharges AS DOUBLE) ELSE 0.0 END), 0.0) AS churned_mrr
    FROM dwd_telco_customer_wide
    WHERE dt = '${biz_date}'
    GROUP BY network_type

    UNION ALL

    SELECT
        '老年客户' AS dimension,
        senior     AS segment,
        COUNT(*)   AS customers,
        NVL(SUM(churn_flag), 0) AS churned,
        NVL(SUM(CASE WHEN churn_flag = 1 THEN CAST(MonthlyCharges AS DOUBLE) ELSE 0.0 END), 0.0) AS churned_mrr
    FROM dwd_telco_customer_wide
    WHERE dt = '${biz_date}'
    GROUP BY senior

    UNION ALL

    SELECT
        '家庭状态'    AS dimension,
        family_status AS segment,
        COUNT(*)      AS customers,
        NVL(SUM(churn_flag), 0) AS churned,
        NVL(SUM(CASE WHEN churn_flag = 1 THEN CAST(MonthlyCharges AS DOUBLE) ELSE 0.0 END), 0.0) AS churned_mrr
    FROM dwd_telco_customer_wide
    WHERE dt = '${biz_date}'
    GROUP BY family_status

    UNION ALL

    SELECT
        '无纸化账单' AS dimension,
        paperless    AS segment,
        COUNT(*)     AS customers,
        NVL(SUM(churn_flag), 0) AS churned,
        NVL(SUM(CASE WHEN churn_flag = 1 THEN CAST(MonthlyCharges AS DOUBLE) ELSE 0.0 END), 0.0) AS churned_mrr
    FROM dwd_telco_customer_wide
    WHERE dt = '${biz_date}'
    GROUP BY paperless

    UNION ALL

    SELECT
        '增值服务数'                 AS dimension,
        CAST(service_count AS STRING) AS segment,
        COUNT(*)                      AS customers,
        NVL(SUM(churn_flag), 0)       AS churned,
        NVL(SUM(CASE WHEN churn_flag = 1 THEN CAST(MonthlyCharges AS DOUBLE) ELSE 0.0 END), 0.0) AS churned_mrr
    FROM dwd_telco_customer_wide
    WHERE dt = '${biz_date}'
    GROUP BY service_count
)
INSERT OVERWRITE TABLE ads_telco_segment_churn PARTITION (dt = '${biz_date}')
SELECT /*+ MAPJOIN(o) */
    s.dimension                                                                             AS dimension,
    s.segment                                                                               AS segment,
    s.customers                                                                             AS customers,
    s.churned                                                                               AS churned,
    CAST(s.churned AS DOUBLE) / NULLIF(CAST(s.customers AS DOUBLE), 0.0)                    AS churn_rate,
    (CAST(s.churned AS DOUBLE) / NULLIF(CAST(s.customers AS DOUBLE), 0.0))
        / NULLIF(o.overall_rate, 0.0)                                                       AS lift,
    CAST(s.churned AS DOUBLE) / NULLIF(CAST(o.total_churn AS DOUBLE), 0.0)                  AS churn_share,
    s.churned_mrr                                                                           AS churned_mrr,
    RANK() OVER (
        PARTITION BY s.dimension
        ORDER BY CAST(s.churned AS DOUBLE) / NULLIF(CAST(s.customers AS DOUBLE), 0.0) DESC
    )                                                                                       AS rate_rank
FROM segments AS s
CROSS JOIN overall AS o
DISTRIBUTE BY s.dimension
SORT BY s.dimension, rate_rank, s.segment;
