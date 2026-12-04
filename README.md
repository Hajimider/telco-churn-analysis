# 电信客户流失分析与挽留资源测算

客服每天能拨出的挽留外呼名额有限，仅靠全体平均流失率去排期，很容易把人工成本耗在客单价不高或者合同约束本就很强的客群上。这个项目基于 7043 名电信客户的横截面快照，把分群统计检验、月费敞口集中度、留出集规则排序和高价值客群实验设计串成一套可直接复核的分析工作台。

[核心结论](#核心结论) · [看板与运行](#看板与运行) · [指标口径与分析链路](#指标口径与分析链路) · [SQL 实现亮点](#sql-实现亮点) · [边界与局限](#边界与局限) · [目录结构](#目录结构)

## 核心结论

全体 7043 位客户中已流失 1869 人，整体流失率 26.54%，月费合计（MRR）¥456,116.60，其中流失客户带走的月费敞口为 ¥139,130.85（占 MRR 的 30.50%）。在 9 个单维检验中，合同类型与流失关联最强（Cramér's V = 0.410，Holm 校正 p = 5.28e-257）；按合同与在网分段交叉统计，仅 `Month-to-month × 0-6` 一组就占了全部流失月费敞口的 35.71%（¥49,681.30）。

月费水平与流失同样呈明显正相关。流失客户月费中位数达到 ¥79.65，高出未流失客户的 ¥64.43（双侧 Mann–Whitney U = 6,003,126，p = 3.31e-54）；单模型 L2 逻辑回归中，月费（OR = 1.382）和合同：月付（OR = 1.342）对应更高的流失几率，而在网月数（OR = 0.462）与合同：两年（OR = 0.729）对应更低的风险。

把数据按 8:2 切分并在留出集检验 10% 外呼容量（141 人），分组规则打分可命中 92 名历史流失客户，命中率 65.25%，相对随机抽样提升 2.58 倍。若针对“高价值高风险”象限（现有 1772 人，基准流失率 56.49%）开展 1:1 外呼 A/B 实验，按 α=0.05、功效 0.80 计算，现有客群容量足以支持 8 个百分点的最小可检测效应（每组需 611 人），但单期样本量还撑不起 5 个百分点的细微检测（每组需 1559 人）。

分群统计统一过滤样本量不足 30 人的分组，比例均附带 Wilson 95.0% 置信区间，多重假设检验采用 Holm 校正。

## 看板与运行

![电信客户流失分析看板总览](docs/dashboard_overview.png)

看板包含总览、分群诊断（支持基于预聚合立方体的真实跨维度筛选与 Wilson 区间重算）、交叉与曲线、价值风险矩阵、挽留测算以及实验样本量计算器六页，运行期间只读取 `outputs/` 中的聚合文件。

```powershell
python -m pip install -r requirements.txt
python run_analysis.py
python -m streamlit run dashboard.py
```

如需验证可选的 MySQL 8.0+ 兼容路径，可复制 `.env.example` 为 `.env` 填入数据库连接信息后运行 `python -m pytest -q -m mysql`。

## 指标口径与分析链路

各字段和指标口径详见 [指标口径](docs/指标口径.md)，完整结论见 [业务分析报告](docs/业务分析报告.md)，实验策划见 [挽留实验设计](docs/挽留实验设计.md)，面试陈述参考 [面试讲稿](docs/面试讲稿.md)。

```mermaid
flowchart LR
    A[原始 CSV 7,043 行] --> B[质量核查与空值处理<br/>TotalCharges 填 0]
    B --> C[DWD 派生字段与 SQLite 入库]
    C --> D[7 组 SQL 聚合与统计检验<br/>Wilson / Holm / Mann-Whitney / L2 OR]
    D --> E[留出集容量测算与样本量规划]
    E --> F[outputs/ 聚合 CSV · JSON · Excel]
    F --> G[Streamlit 看板与 Jinja2 报告]
```

## SQL 实现亮点

所有 SQL 查询均使用 SQLite 3.25+ 与 MySQL 8.0 共同支持的语法子集，派生分箱提前在 Python 中算好，保证跨引擎结果一致。

整体 KPI 与月费敞口汇总（摘自 [`sql/01_kpi_overview.sql`](sql/01_kpi_overview.sql)）：

```sql
SELECT COUNT(*) AS customers, SUM(churn_flag) AS churned,
       1.0 * SUM(churn_flag) / COUNT(*) AS churn_rate,
       AVG(MonthlyCharges) AS arpu, SUM(MonthlyCharges) AS mrr,
       SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS churned_mrr,
       1.0 * SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) / SUM(MonthlyCharges) AS churned_mrr_share
FROM dwd_customers;
```

多维分组指标、Lift 与组内排名（摘自 [`sql/02_segment_churn.sql`](sql/02_segment_churn.sql)）：

```sql
SELECT s.dimension, s.segment, s.customers, s.churned, s.churned_mrr,
  1.0 * s.churned / s.customers AS churn_rate,
  (1.0 * s.churned / s.customers) / o.overall_rate AS lift,
  1.0 * s.churned / o.total_churn AS churn_share,
  RANK() OVER (PARTITION BY s.dimension ORDER BY 1.0 * s.churned / s.customers DESC) AS rate_rank
FROM seg s CROSS JOIN overall o;
```

## 边界与局限

这份公开数据反映的是某一时点的横截面快照，所有分群差异、Cramér's V 检验和逻辑回归 Odds Ratio 都只能说明统计相关，不能把高流失属性直接当成流失原因。按在网月数画出的曲线是不同老客与新客在同一时点的横截面切片，不等同于同一批用户的同期群留存轨迹，也不能解读为第 N 个月的单月流失概率。此外，挽留测算中的触达成本、30% 成功率与 12 个月留存周期均属于情景假设值，未经真实外呼实验验证。

## 目录结构

```text
telco-churn-analysis/
├── .streamlit/               # 暖白与深青绿主题配置
├── data/                     # 原始电信客户数据 CSV
├── telco_da/                 # 加载、派生转换、SQL 执行、统计检验、分群与模板渲染
├── sql/                      # 01–07 跨引擎兼容业务查询
├── outputs/                  # summary.json、聚合 CSV 与 telco_analysis.xlsx
├── docs/                     # 口径、报告、实验设计、面试讲稿及看板截图
├── tests/                    # 口径、SQL 一致性、统计、策略测算及看板 AppTest
├── dashboard.py              # 6 页 Streamlit + Altair 分析看板
├── run_analysis.py           # 分析与产物导出主入口
└── render_docs.py            # 从 summary.json 重新渲染 Markdown 文档
```