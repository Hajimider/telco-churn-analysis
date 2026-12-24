-- ============================================================================
-- 01_kpi_overview.hql
-- 业务口径：整体客户数、流失数、流失率、ARPU、MRR 及流失月费敞口占比
-- 迁移说明：与 sql/01_kpi_overview.sql 口径 100% 一致
-- 调优提示：严格指定 dt 分区裁剪，利用 ORC 列式存储与向量化扫描；
--           显式 CAST AS DOUBLE 与 NULLIF 防止除零与整除截断
-- ============================================================================

INSERT OVERWRITE TABLE ads_telco_kpi_overview PARTITION (dt = '${biz_date}')
SELECT
    COUNT(*)                                                                             AS customers,
    COALESCE(SUM(churn_flag), 0)                                                         AS churned,
    CAST(COALESCE(SUM(churn_flag), 0) AS DOUBLE) / NULLIF(CAST(COUNT(*) AS DOUBLE), 0.0) AS churn_rate,
    AVG(CAST(MonthlyCharges AS DOUBLE))                                                  AS arpu,
    COALESCE(SUM(CAST(MonthlyCharges AS DOUBLE)), 0.0)                                   AS mrr,
    COALESCE(SUM(CASE WHEN churn_flag = 1 THEN CAST(MonthlyCharges AS DOUBLE) ELSE 0.0 END), 0.0)
                                                                                         AS churned_mrr,
    COALESCE(SUM(CASE WHEN churn_flag = 1 THEN CAST(MonthlyCharges AS DOUBLE) ELSE 0.0 END), 0.0)
        / NULLIF(COALESCE(SUM(CAST(MonthlyCharges AS DOUBLE)), 0.0), 0.0)                AS churned_mrr_share
FROM dwd_telco_customer_wide
WHERE dt = '${biz_date}';
