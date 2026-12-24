-- ============================================================================
-- 05_tenure_curve.hql
-- 业务口径：合同类型 × 在网月数横截面流失曲线（非队列留存率）
-- 迁移说明：与 sql/05_tenure_curve.sql 口径 100% 一致
-- 调优提示：按 dt 分区裁剪，按 contract 分发并在组内按 tenure 升序排列，
--           便于下游看板直接读取有序曲线
-- ============================================================================

INSERT OVERWRITE TABLE ads_telco_tenure_curve PARTITION (dt = '${biz_date}')
SELECT
    Contract                                                                             AS contract,
    tenure                                                                               AS tenure,
    COUNT(*)                                                                             AS customers,
    COALESCE(SUM(churn_flag), 0)                                                         AS churned,
    CAST(COALESCE(SUM(churn_flag), 0) AS DOUBLE) / NULLIF(CAST(COUNT(*) AS DOUBLE), 0.0) AS churn_rate
FROM dwd_telco_customer_wide
WHERE dt = '${biz_date}'
GROUP BY Contract, tenure
DISTRIBUTE BY contract
SORT BY contract, tenure;
