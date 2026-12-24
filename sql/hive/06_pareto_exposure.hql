-- ============================================================================
-- 06_pareto_exposure.hql
-- 业务口径：合同 × 在网时长流失月费敞口帕累托排序与累计占比
-- 迁移说明：与 sql/06_pareto_exposure.sql 口径 100% 一致
-- 调优提示：
--   1. Hive 不支持在 SELECT 列表中写标量子查询，已用窗口函数 SUM(churned_mrr) OVER () 替代；
--   2. 显式指定 ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW 语义清晰且避免同值累计歧义；
--   3. exposure_rank 聚合后仅 15 行，若集群需严格单文件全局排序也可改用 ORDER BY exposure_rank。
-- ============================================================================

WITH grouped AS (
    SELECT
        Contract                                                                                  AS contract,
        tenure_segment                                                                            AS tenure_segment,
        COUNT(*)                                                                                  AS customers,
        NVL(SUM(churn_flag), 0)                                                                   AS churned,
        NVL(SUM(CASE WHEN churn_flag = 1 THEN CAST(MonthlyCharges AS DOUBLE) ELSE 0.0 END), 0.0) AS churned_mrr
    FROM dwd_telco_customer_wide
    WHERE dt = '${biz_date}'
    GROUP BY Contract, tenure_segment
),
ranked AS (
    SELECT
        contract,
        tenure_segment,
        customers,
        churned,
        churned_mrr,
        ROW_NUMBER() OVER (ORDER BY churned_mrr DESC, contract ASC, tenure_segment ASC) AS exposure_rank,
        SUM(churned_mrr) OVER ()                                                       AS total_churned_mrr
    FROM grouped
)
INSERT OVERWRITE TABLE ads_telco_pareto_exposure PARTITION (dt = '${biz_date}')
SELECT
    contract,
    tenure_segment,
    customers,
    churned,
    churned_mrr,
    churned_mrr / NULLIF(total_churned_mrr, 0.0) AS exposure_share,
    SUM(churned_mrr) OVER (
        ORDER BY exposure_rank ASC
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) / NULLIF(total_churned_mrr, 0.0)           AS cumulative_share,
    exposure_rank
FROM ranked
DISTRIBUTE BY 1
SORT BY exposure_rank ASC;
