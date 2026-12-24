# Hive SQL 生产数仓迁移包

> **说明**：本目录为基于本地 SQLite / Python 已验证口径完成的 **Hive SQL 生产数仓迁移包**（ODS → DWD → ADS 分层，ORC + SNAPPY 分区表）。**全部 8 份 `.hql`（`00` DDL + `01~07`）已在本地 Docker `hive-metastore`（`apache/hive:4.0.0`）+ `spark-thrift`（`apache/spark:3.5.6`）共享 `hive-warehouse` 卷环境下通过 Beeline 全量实跑验证（8/8 PASS）**；本验证属于本地集群验证与离线口径迁移，非真实生产线上集群或财务回流。

## 文件清单与口径映射

| Hive 脚本 | 对应 SQLite 脚本 | 目标 ADS 表 | 对应本地输出 |
| :--- | :--- | :--- | :--- |
| `00_ddl_ods_dwd_ads.hql` | `telco_da/load.py` + `transform.py` | `ods_*` / `dwd_*` / 7 张 `ads_*` | 全量表结构定义 |
| `01_kpi_overview.hql` | `sql/01_kpi_overview.sql` | `ads_telco_kpi_overview` | `outputs/01_kpi_overview.csv` |
| `02_segment_churn.hql` | `sql/02_segment_churn.sql` | `ads_telco_segment_churn` | `outputs/02_segment_churn.csv` |
| `03_cross_contract_tenure.hql` | `sql/03_cross_contract_tenure.sql` | `ads_telco_cross_contract_tenure` | `outputs/03_cross_contract_tenure.csv` |
| `04_service_bundle.hql` | `sql/04_service_bundle.sql` | `ads_telco_service_bundle` | `outputs/04_service_bundle.csv` |
| `05_tenure_curve.hql` | `sql/05_tenure_curve.sql` | `ads_telco_tenure_curve` | `outputs/05_tenure_curve.csv` |
| `06_pareto_exposure.hql` | `sql/06_pareto_exposure.sql` | `ads_telco_pareto_exposure` | `outputs/06_pareto_exposure.csv` |
| `07_value_risk_matrix.hql` | `sql/07_value_risk_matrix.sql` | `ads_telco_value_risk_matrix` | `outputs/07_value_risk_matrix.csv` |

## SQLite vs Hive 语法差异对照表

| 语法点 | SQLite 原写法（`sql/*.sql`） | Hive 迁移写法（`sql/hive/*.hql`） | 迁移原因 |
| :--- | :--- | :--- | :--- |
| 浮点除法与防除零 | `1.0 * SUM(x) / COUNT(*)` | `CAST(COALESCE(SUM(x), 0) AS DOUBLE) / NULLIF(CAST(COUNT(*) AS DOUBLE), 0.0)` | 显式双精度转换并防止除零异常 |
| 文本类型转换 | `CAST(service_count AS TEXT)` | `CAST(service_count AS STRING)` | Hive 无 `TEXT` 类型 |
| 字符串拼接 | `CASE ... END \|\| CASE ... END` | `CONCAT(CASE ... END, CASE ... END)` | Hive 默认用 `CONCAT` 拼接字符串 |
| `SELECT` 标量子查询 | `x / (SELECT SUM(x) FROM grouped)` | `x / NULLIF(SUM(x) OVER (), 0.0)` | Hive 不支持 `SELECT` 列表标量子查询 |
| 累计占比窗口帧 | `SUM(...) OVER (ORDER BY exposure_rank)` | `SUM(...) OVER (ORDER BY exposure_rank ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)` | 显式声明窗口帧，避免语义歧义 |
| 空值兜底 | 依赖默认值 / `COALESCE` | 统一使用 `COALESCE` / `NVL` | 保证空分组与未匹配维表返回 `0.0` |
| 多列连接 | `LEFT JOIN risk AS r USING (Contract, tenure_segment)` | `LEFT JOIN risk AS r ON c.Contract = r.Contract AND c.tenure_segment = r.tenure_segment` | 提升 Hive 版本兼容性与可读性 |
| 小表关联与分区 | 全表扫描 + `CROSS JOIN` | `WHERE dt = '${biz_date}'` + `/*+ MAPJOIN(o) */` | 分区裁剪 + Broadcast 消除大表 Shuffle |
| 排序执行模型 | 全局 `ORDER BY` | `DISTRIBUTE BY ... SORT BY ...` | 避免大数据量下单 Reducer 全局排序瓶颈 |
| 落表方式 | 直接 `SELECT` 返回 DataFrame | `INSERT OVERWRITE TABLE ads_* PARTITION (dt = '${biz_date}')` | 支持按日重跑幂等覆盖 |

## 执行方式（Hive CLI / Beeline 示例）

```bash
hive -f sql/hive/00_ddl_ods_dwd_ads.hql
hive --hivevar biz_date=2026-12-23 -f sql/hive/01_kpi_overview.hql
hive --hivevar biz_date=2026-12-23 -f sql/hive/02_segment_churn.hql
# ... 依次执行 03 ~ 07
```

> **性能提示**：`02_segment_churn.hql` 为与 `sql/02_segment_churn.sql` 保持 1:1 可读性采用了 9 路 `UNION ALL`；在真实超大规模表上，建议进一步改写为 `LATERAL VIEW EXPLODE(ARRAY(...))` 将 9 次扫描合并为 1 次。
