-- ============================================================================
-- 04_service_bundle.hql
-- 业务口径：网络类型 × 技术支持 × 增值服务数量流失拆解
-- 迁移说明：与 sql/04_service_bundle.sql 口径 100% 一致
-- 调优提示：仅读取分区 dt = '${biz_date}' 且投影 5 列，充分发挥 ORC 列裁剪优势；
--           DISTRIBUTE BY network_type 保证同网络类型在 Reducer 内局部有序
-- ============================================================================

INSERT OVERWRITE TABLE ads_telco_service_bundle PARTITION (dt = '${biz_date}')
SELECT
    network_type                                                                         AS network_type,
    TechSupport                                                                          AS tech_support,
    service_count                                                                        AS service_count,
    COUNT(*)                                                                             AS customers,
    COALESCE(SUM(churn_flag), 0)                                                         AS churned,
    CAST(COALESCE(SUM(churn_flag), 0) AS DOUBLE) / NULLIF(CAST(COUNT(*) AS DOUBLE), 0.0) AS churn_rate
FROM dwd_telco_customer_wide
WHERE dt = '${biz_date}'
GROUP BY network_type, TechSupport, service_count
DISTRIBUTE BY network_type
SORT BY network_type, tech_support, service_count;
