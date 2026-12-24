-- ============================================================================
-- 03_cross_contract_tenure.hql
-- 业务口径：合同类型 × 在网时长交叉分群客户数、流失数与流失率
-- 迁移说明：与 sql/03_cross_contract_tenure.sql 口径 100% 一致
-- 调优提示：低基数聚合可开启 Map-side Aggregation（hive.map.aggr=true）；
--           使用 DISTRIBUTE BY / SORT BY 替代全局 ORDER BY，降低单节点压力
-- ============================================================================

INSERT OVERWRITE TABLE ads_telco_cross_contract_tenure PARTITION (dt = '${biz_date}')
SELECT
    Contract                                                                             AS contract,
    tenure_segment                                                                       AS tenure_segment,
    COUNT(*)                                                                             AS customers,
    COALESCE(SUM(churn_flag), 0)                                                         AS churned,
    CAST(COALESCE(SUM(churn_flag), 0) AS DOUBLE) / NULLIF(CAST(COUNT(*) AS DOUBLE), 0.0) AS churn_rate
FROM dwd_telco_customer_wide
WHERE dt = '${biz_date}'
GROUP BY Contract, tenure_segment
DISTRIBUTE BY contract
SORT BY contract, tenure_segment;
