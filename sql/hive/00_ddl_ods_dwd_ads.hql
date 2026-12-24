-- ============================================================================
-- 电信客户流失分析 Hive 数仓 DDL（ODS -> DWD -> ADS）
-- 存储格式：ORC + SNAPPY 压缩；按业务日期 dt STRING 分区
-- 说明：本脚本为基于本地 SQLite/Python 验证口径完成的 Hive SQL 生产数仓迁移稿，
--       未宣称已在真实 TB 级 Hive 集群上线。
-- ============================================================================

-- 常用 Hive 执行参数（按集群资源按需调整）
SET hive.exec.dynamic.partition = true;
SET hive.exec.dynamic.partition.mode = nonstrict;
SET hive.vectorized.execution.enabled = true;
SET hive.vectorized.execution.reduce.enabled = true;
SET hive.auto.convert.join = true;
SET hive.merge.mapredfiles = true;
SET hive.merge.smallfiles.avgsize = 134217728;

-- ----------------------------------------------------------------------------
-- 1. ODS 层：原始客户快照表（字段与源 CSV 21 列 1:1 对齐，TotalCharges 保留 STRING）
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ods_telco_customer_churn (
    customerID        STRING  COMMENT '客户唯一编号',
    gender            STRING  COMMENT '性别：Female/Male',
    SeniorCitizen     INT     COMMENT '是否老年客户：0/1',
    Partner           STRING  COMMENT '是否有伴侣：Yes/No',
    Dependents        STRING  COMMENT '是否有家属：Yes/No',
    tenure            INT     COMMENT '在网月数',
    PhoneService      STRING  COMMENT '是否开通电话服务：Yes/No',
    MultipleLines     STRING  COMMENT '是否多线电话',
    InternetService   STRING  COMMENT '网络类型：DSL/Fiber optic/No',
    OnlineSecurity    STRING  COMMENT '在线安全服务',
    OnlineBackup      STRING  COMMENT '在线备份服务',
    DeviceProtection  STRING  COMMENT '设备保护服务',
    TechSupport       STRING  COMMENT '技术支持服务',
    StreamingTV       STRING  COMMENT '流媒体电视服务',
    StreamingMovies   STRING  COMMENT '流媒体电影服务',
    Contract          STRING  COMMENT '合同类型：Month-to-month/One year/Two year',
    PaperlessBilling  STRING  COMMENT '是否无纸化账单：Yes/No',
    PaymentMethod     STRING  COMMENT '支付方式',
    MonthlyCharges    DOUBLE  COMMENT '月费（美元）',
    TotalCharges      STRING  COMMENT '累计费用原始文本（tenure=0 时存在空串）',
    Churn             STRING  COMMENT '流失标签：Yes/No'
)
COMMENT 'ODS 电信客户流失原始横截面快照表'
PARTITIONED BY (dt STRING COMMENT '业务快照日期 yyyy-MM-dd')
STORED AS ORC
TBLPROPERTIES (
    'orc.compress' = 'SNAPPY',
    'orc.stripe.size' = '67108864'
);

-- ----------------------------------------------------------------------------
-- 2. DWD 层：清洗与特征派生宽表（严格对齐 telco_da/load.py 与 transform.py 口径）
--    说明：is_training / high_value 需在离线切分阶段写入，high_value 阈值仅取训练集月费中位数
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dwd_telco_customer_wide (
    customerID           STRING  COMMENT '客户唯一编号',
    gender               STRING  COMMENT '性别',
    SeniorCitizen        INT     COMMENT '是否老年客户：0/1',
    Partner              STRING  COMMENT '是否有伴侣',
    Dependents           STRING  COMMENT '是否有家属',
    tenure               INT     COMMENT '在网月数',
    PhoneService         STRING  COMMENT '是否开通电话服务',
    MultipleLines        STRING  COMMENT '是否多线电话',
    InternetService      STRING  COMMENT '网络类型',
    OnlineSecurity       STRING  COMMENT '在线安全服务',
    OnlineBackup         STRING  COMMENT '在线备份服务',
    DeviceProtection     STRING  COMMENT '设备保护服务',
    TechSupport          STRING  COMMENT '技术支持服务',
    StreamingTV          STRING  COMMENT '流媒体电视服务',
    StreamingMovies      STRING  COMMENT '流媒体电影服务',
    Contract             STRING  COMMENT '合同类型',
    PaperlessBilling     STRING  COMMENT '是否无纸化账单',
    PaymentMethod        STRING  COMMENT '支付方式',
    MonthlyCharges       DOUBLE  COMMENT '月费（美元）',
    TotalCharges         DOUBLE  COMMENT '累计费用（仅 tenure=0 空串置 0.0）',
    Churn                STRING  COMMENT '流失标签：Yes/No',
    churn_flag           INT     COMMENT '流失标记：Yes=1, No=0',
    is_training          INT     COMMENT '分层 8:2 训练集标记：1=训练, 0=留出',
    high_value           INT     COMMENT '高价值标记：月费 > 训练集月费中位数($70.50)',
    tenure_segment       STRING  COMMENT '在网时长分段：0-6/7-12/13-24/25-48/49+',
    monthly_fee_segment  STRING  COMMENT '月费分段：低于35/35-65/65-90/90及以上',
    service_count        INT     COMMENT '已开通增值服务数量（0-6）',
    network_type         STRING  COMMENT '网络类型别名（同 InternetService）',
    senior               STRING  COMMENT '老年客户中文标签：是/否',
    family_status        STRING  COMMENT '家庭状态组合标签',
    paperless            STRING  COMMENT '无纸化账单中文标签：是/否'
)
COMMENT 'DWD 电信客户清洗与派生宽表'
PARTITIONED BY (dt STRING COMMENT '业务快照日期 yyyy-MM-dd')
STORED AS ORC
TBLPROPERTIES (
    'orc.compress' = 'SNAPPY',
    'orc.stripe.size' = '67108864'
);

-- ODS -> DWD 关键清洗示例（供 ETL 参考，is_training 由分层抽样作业上游产出并回填）
-- TotalCharges 清洗口径：
--   CASE
--       WHEN TRIM(COALESCE(TotalCharges, '')) = '' AND tenure = 0 THEN 0.0
--       WHEN TRIM(COALESCE(TotalCharges, '')) = '' THEN NULL
--       ELSE CAST(TRIM(TotalCharges) AS DOUBLE)
--   END AS TotalCharges

-- ----------------------------------------------------------------------------
-- 3. ADS 层：7 张分析指标汇总表（列名与 sql/01~07 及 outputs/01~07.csv 1:1 对齐）
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ads_telco_kpi_overview (
    customers          BIGINT  COMMENT '客户总数',
    churned            BIGINT  COMMENT '流失客户数',
    churn_rate         DOUBLE  COMMENT '整体流失率',
    arpu               DOUBLE  COMMENT '月均 ARPU（美元）',
    mrr                DOUBLE  COMMENT '总月收入 MRR（美元）',
    churned_mrr        DOUBLE  COMMENT '流失客户月费敞口（美元）',
    churned_mrr_share  DOUBLE  COMMENT '流失月费敞口占总 MRR 比例'
)
COMMENT 'ADS 整体流失 KPI 与月费敞口'
PARTITIONED BY (dt STRING COMMENT '业务快照日期 yyyy-MM-dd')
STORED AS ORC
TBLPROPERTIES ('orc.compress' = 'SNAPPY');

CREATE TABLE IF NOT EXISTS ads_telco_segment_churn (
    dimension    STRING  COMMENT '分析维度中文名（9 维）',
    segment      STRING  COMMENT '维度分群值',
    customers    BIGINT  COMMENT '客户数',
    churned      BIGINT  COMMENT '流失客户数',
    churn_rate   DOUBLE  COMMENT '分群流失率',
    lift         DOUBLE  COMMENT '相对整体流失率 Lift',
    churn_share  DOUBLE  COMMENT '占全部流失客户比例',
    churned_mrr  DOUBLE  COMMENT '分群流失月费敞口（美元）',
    rate_rank    INT     COMMENT '维度内按流失率降序排名（RANK）'
)
COMMENT 'ADS 九维分群流失与敞口汇总'
PARTITIONED BY (dt STRING COMMENT '业务快照日期 yyyy-MM-dd')
STORED AS ORC
TBLPROPERTIES ('orc.compress' = 'SNAPPY');

CREATE TABLE IF NOT EXISTS ads_telco_cross_contract_tenure (
    contract        STRING  COMMENT '合同类型',
    tenure_segment  STRING  COMMENT '在网时长分段',
    customers       BIGINT  COMMENT '客户数',
    churned         BIGINT  COMMENT '流失客户数',
    churn_rate      DOUBLE  COMMENT '交叉分群流失率'
)
COMMENT 'ADS 合同类型 × 在网时长交叉流失'
PARTITIONED BY (dt STRING COMMENT '业务快照日期 yyyy-MM-dd')
STORED AS ORC
TBLPROPERTIES ('orc.compress' = 'SNAPPY');

CREATE TABLE IF NOT EXISTS ads_telco_service_bundle (
    network_type   STRING  COMMENT '网络类型',
    tech_support   STRING  COMMENT '技术支持状态',
    service_count  INT     COMMENT '增值服务数量',
    customers      BIGINT  COMMENT '客户数',
    churned        BIGINT  COMMENT '流失客户数',
    churn_rate     DOUBLE  COMMENT '流失率'
)
COMMENT 'ADS 网络类型 × 技术支持 × 增值服务数流失'
PARTITIONED BY (dt STRING COMMENT '业务快照日期 yyyy-MM-dd')
STORED AS ORC
TBLPROPERTIES ('orc.compress' = 'SNAPPY');

CREATE TABLE IF NOT EXISTS ads_telco_tenure_curve (
    contract    STRING  COMMENT '合同类型',
    tenure      INT     COMMENT '在网月数',
    customers   BIGINT  COMMENT '客户数',
    churned     BIGINT  COMMENT '流失客户数',
    churn_rate  DOUBLE  COMMENT '横截面流失率'
)
COMMENT 'ADS 合同类型 × 在网月数横截面曲线'
PARTITIONED BY (dt STRING COMMENT '业务快照日期 yyyy-MM-dd')
STORED AS ORC
TBLPROPERTIES ('orc.compress' = 'SNAPPY');

CREATE TABLE IF NOT EXISTS ads_telco_pareto_exposure (
    contract          STRING  COMMENT '合同类型',
    tenure_segment    STRING  COMMENT '在网时长分段',
    customers         BIGINT  COMMENT '客户数',
    churned           BIGINT  COMMENT '流失客户数',
    churned_mrr       DOUBLE  COMMENT '流失月费敞口（美元）',
    exposure_share    DOUBLE  COMMENT '单组占总流失月费敞口比例',
    cumulative_share  DOUBLE  COMMENT '帕累托累计敞口占比',
    exposure_rank     INT     COMMENT '按敞口降序排名（ROW_NUMBER）'
)
COMMENT 'ADS 合同 × 在网时长帕累托流失月费敞口'
PARTITIONED BY (dt STRING COMMENT '业务快照日期 yyyy-MM-dd')
STORED AS ORC
TBLPROPERTIES ('orc.compress' = 'SNAPPY');

CREATE TABLE IF NOT EXISTS ads_telco_value_risk_matrix (
    quadrant            STRING  COMMENT '价值风险四象限标签',
    customers           BIGINT  COMMENT '历史客户总数',
    churned             BIGINT  COMMENT '已流失客户数',
    active_customers    BIGINT  COMMENT '当前在网可入组客户数',
    churn_rate          DOUBLE  COMMENT '象限流失率',
    avg_monthly_charge  DOUBLE  COMMENT '象限平均月费（美元）',
    churned_mrr         DOUBLE  COMMENT '象限流失月费敞口（美元）'
)
COMMENT 'ADS 训练集阈值价值风险四象限（含在网人数）'
PARTITIONED BY (dt STRING COMMENT '业务快照日期 yyyy-MM-dd')
STORED AS ORC
TBLPROPERTIES ('orc.compress' = 'SNAPPY');
