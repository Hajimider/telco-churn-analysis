<div align="center">

# 电信客户流失分析与挽留排期工作台

面向存量留存运营的横截面诊断、月费敞口集中度、外呼名单排序与实验样本量规划

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.58%2B-FF4B4B?logo=streamlit&logoColor=white)](dashboard.py)
[![SQLite / MySQL](https://img.shields.io/badge/SQL-SQLite%20%7C%20MySQL%208.0%2B-4479A1?logo=mysql&logoColor=white)](sql/01_kpi_overview.sql)
[![Pytest](https://img.shields.io/badge/Pytest-15%20passed%20%7C%201%20skipped-2EA043?logo=pytest&logoColor=white)](tests/test_dashboard.py)
[![Ruff](https://img.shields.io/badge/Ruff-checked-261230?logo=ruff&logoColor=white)](pyproject.toml)

[结果速览](#结果速览) · [快速运行](#快速运行) · [看板页面](#看板页面) · [分析流程与隔离](#分析流程与隔离) · [核心发现与统计明细](#核心发现与统计明细) · [目录结构](#目录结构) · [局限说明](#局限说明)

</div>

---

客服每天能拨出的挽留电话名额有限。只按全体平均流失率去拉名单，很容易把坐席工时耗在月费较低或者本来就有长约约束的用户身上；而单看某一维的比例高低，又容易把小样本波动当成业务规律。

这个项目围绕 7043 名电信客户的横截面快照，打通从原始字段质量核查、SQLite/MySQL 兼容聚合查询、统计检验（Wilson 置信区间、Holm 多重校正、Mann–Whitney U 与单模型 L2 Odds Ratio）、月费敞口帕累托、8:2 留出集规则排序测算到 90 天 A/B 实验可行性规划的完整链路，并配有一套 6 页亮色 Streamlit 分析看板。

![电信客户流失分析看板总览：核心 KPI、9 维 Cramér's V 排行、高风险分群与月费中位数检验](docs/dashboard_overview.png)

总览页展示大盘样本规模、横截面流失率、月费敞口占比、9 个业务维度的 Cramér's V 关联排行与高风险分群速览，并折叠收纳多变量 Odds Ratio 交叉印证与数据质量审计明细。

## 结果速览

| 核心指标 | 观测结果 | 口径与统计边界 |
| :--- | ---: | :--- |
| 客户总数 / 已流失 | **7043 / 1869** | 全量横截面快照（含 11 名 `tenure = 0` 空值填 `0`） |
| 整体流失率 | **26.54%** | 横截面比例，不作同期群留存或因果解读 |
| 总月收入（MRR） / ARPU | **¥456,116.60 / ¥64.76** | `MonthlyCharges` 合计及单客均值 |
| 流失月费敞口占比 | **¥139,130.85（30.50%）** | 已流失客户 `MonthlyCharges` 占总体 MRR 比例 |
| 关联最强维度 | **合同类型（V = 0.410）** | 9 维卡方检验经 Holm 校正（p = 5.28e-257） |
| 头号月费敞口交叉组 | **Month-to-month × 0-6** | 单组占全部流失月费敞口的 35.71%（¥49,681.30） |
| 10% 留出集规则命中 | **92 / 141（65.25%）** | `8:2` 留出集测试（Lift = 2.58×），经验规则为 45.39% |
| 高价值高风险池子 | **1772 人（56.49%）** | 支持 8 个百分点 MDE（每组 611 人），不足 5 个百分点（1559 人） |

- 流失客户月费中位数为 **¥79.65**，高出未流失客户的 **¥64.43**（双侧 Mann–Whitney U = 6,003,126，p = 3.31e-54）。
- L2 逻辑回归多变量交叉印证显示，月费（OR = 1.382）和合同：月付（OR = 1.342）伴随更高流失几率，而在网月数（OR = 0.462）与合同：两年（OR = 0.729）对应较低的横截面流失几率。
- 帕累托集中度分析表明，前 4 个“合同类型 × 在网时长”组合（全部落在月付合同下）合计贡献了 **81.10%** 的流失月费敞口，外呼策略若能优先覆盖月付早期新客，单位工时的敞口覆盖效率最高。

> [!NOTE]
> 这份公开数据集是静态横截面快照。分群对比、Cramér's V 排行与 L2 Odds Ratio 只说明变量之间的统计关联，不能推断因果关系；按在网时长画出的曲线反映不同客群在同一时刻的状态差异，不代表单个客户第 N 个月的存活曲线。看板和测算表里给出的挽留净收益基于单客触达成本 ¥50、30% 成功率与 12 个月留存的情景假设，实际收益必须以随机对照实验为准。

## 快速运行

仓库已附带原始数据、分析脚本输出（`outputs/`）与渲染文档，可直接启动看板；如需全量重跑指标、Excel 工作簿和 Markdown 报告，按顺序执行以下三行即可：

```powershell
python -m pip install -r requirements.txt
python run_analysis.py
python -m streamlit run dashboard.py
```

<details>
<summary>展开查看：仅更新文档模板、MySQL 8.0+ 双引擎对齐测试与完整验证命令</summary>

<br>

**1. 仅重渲 Markdown 文档**

若只调整了 `README.md.j2` 或 `docs/*.j2` 模板，无需重新计算统计表，运行下面命令即可基于 [`outputs/summary.json`](outputs/summary.json) 重新生成所有文档：

```powershell
python render_docs.py
```

**2. 校验可选的 MySQL 8.0+ 兼容路径**

项目默认通过 SQLite 执行 [`sql/01_kpi_overview.sql`](sql/01_kpi_overview.sql)–[`sql/07_value_risk_matrix.sql`](sql/07_value_risk_matrix.sql)。若要验证 MySQL 8.0+ 与 SQLite 查询逐行一致，复制 [`.env.example`](.env.example) 为 `.env` 填入数据库配置后执行：

```powershell
python -m pytest -q -m mysql
```

**3. 静态检查与自动化测试**

```powershell
python -m ruff check .
python -m pytest -q
```

默认测试包含 15 项本地必跑用例（指标与 Wilson 区间、Holm 单调性与 Mann–Whitney U 检验、Odds Ratio 中文标注、SQL 与 Python 数值对齐、8:2 留出集防泄漏、看板文本占位符与 6 页 Streamlit AppTest），以及 1 项依赖本地 MySQL 实例的可选跳过用例。

</details>

## 看板页面

除总览页外，看板其余 5 个分页覆盖细粒度下钻、交叉热力图、价值象限、情景敏感性与实验规划，运行过程中仅读取 `outputs/` 中的聚合 CSV 与 `summary.json`：

<table>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_segments.png" alt="分群诊断：跨维度实时筛选与 Wilson 区间重算" width="100%" style="height: auto;" />
      <p align="center"><b>分群诊断</b><br>基于预聚合立方体（<code>segment_cube.csv</code>）支持合同、网络类型与在网分段联动筛选，实时重算分组流失率、Wilson 95% 区间及月费敞口，自动隐藏样本量不足 30 人的分组。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_cross_curve.png" alt="交叉与曲线：合同 × 在网热力图与服务包趋势" width="100%" style="height: auto;" />
      <p align="center"><b>交叉与曲线</b><br>展示“合同类型 × 在网时长”交叉热力图，并在下方切换“增值服务数量趋势”或“网络类型 × 技术支持”组合，清晰标注横截面曲线与低样本格子（<code>N &lt; 30</code>）。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_matrix.png" alt="价值风险矩阵：月费中位数与整体流失率四象限定位" width="100%" style="height: auto;" />
      <p align="center"><b>价值风险矩阵</b><br>以月费中位数（¥70.35）和整体流失率（26.5%）为参照线切分四个客群象限，气泡面积映射流失月费敞口，同时附带各维度帕累托累积占比表。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_campaign.png" alt="挽留测算：留出集容量对比与 36 组情景收益热力图" width="100%" style="height: auto;" />
      <p align="center"><b>挽留测算</b><br>在 8:2 留出集上对比分组打分、短在网经验规则与随机期望在不同触达容量下的命中率（附 Wilson 区间），并提供单客触达成本、成功率与留存月数的情景净收益矩阵。</p>
    </td>
  </tr>
</table>

<details>
<summary>展开查看：第 6 页 A/B 实验样本量计算器截图</summary>

<br>

![实验设计：基于高价值高风险象限基线的双比例检验样本量估算](docs/dashboard_experiment.png)

围绕“高价值高风险”象限（现有 1772 人，基线 56.5%）交互测算不同 MDE、显著性水平 α 与检验功效下的每组所需样本，直接对照可用客群上限提示单期实验池子是否够用。

</details>

## 分析流程与隔离

常规表格分析最容易踩的两个坑，一是拿 `TotalCharges` 空字符直接丢行或用全体均值回填，二是拿全量数据既算规则分数又报外呼命中率。这个项目在代码里按如下顺序拆开数据流：

```text
原始 CSV（7,043 行 × 21 列）
├── 质量核查（telco_da/load.py）──> 记录 11 条 tenure=0 空 TotalCharges 并置 0，导出 data_quality.csv
├── 派生特征（telco_da/transform.py）──> 在网分段、月费分段、增值服务计数（供 SQLite / MySQL 统一口径）
├── SQL 聚合立方体（sql/01–07 + segments.py）──> 7 组业务表 + Wilson 95% 区间 + 跨维筛选立方体
├── 统计检验（telco_da/stats.py）──> 9 维卡方 + Holm 校正 / Mann-Whitney U / L2 Odds Ratio
└── 8:2 留出集排序测算（telco_da/campaign.py）──> 仅用 80% 训练集统计分组流失率，映射至 20% 留出集评估 5%–30% 容量
```

### SQL 跨引擎兼容设计

所有 SQL 查询写在 [`sql/`](sql/) 目录下，只使用 SQLite 3.25+ 与 MySQL 8.0 共同支持的标准窗口函数和 CTE 语法；分箱边界提前在 Python 派生层落地为确定字段，保证两个数据库引擎的产出完全对齐。

整体 KPI 与月费敞口汇总（摘自 [`sql/01_kpi_overview.sql`](sql/01_kpi_overview.sql)）：

```sql
SELECT COUNT(*) AS customers, SUM(churn_flag) AS churned,
       1.0 * SUM(churn_flag) / COUNT(*) AS churn_rate,
       AVG(MonthlyCharges) AS arpu, SUM(MonthlyCharges) AS mrr,
       SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS churned_mrr,
       1.0 * SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) / SUM(MonthlyCharges) AS churned_mrr_share
FROM dwd_customers;
```

多维分组指标、相对整体倍数（Lift）与组内排名（摘自 [`sql/02_segment_churn.sql`](sql/02_segment_churn.sql)）：

```sql
SELECT s.dimension, s.segment, s.customers, s.churned, s.churned_mrr,
  1.0 * s.churned / s.customers AS churn_rate,
  (1.0 * s.churned / s.customers) / o.overall_rate AS lift,
  1.0 * s.churned / o.total_churn AS churn_share,
  RANK() OVER (PARTITION BY s.dimension ORDER BY 1.0 * s.churned / s.customers DESC) AS rate_rank
FROM seg s CROSS JOIN overall o;
```

## 核心发现与统计明细

### 1. 9 维关联强度与高风险分群

按 Cramér's V 排序并施加 Holm 多重比较校正，全部 9 个业务维度均统计显著，但关联强度拉开明显梯度：

| 业务维度 | Cramér's V | 原始 p 值 | Holm 校正 p 值 |
| :--- | ---: | ---: | ---: |
| 合同类型 | 0.410 | 5.86e-258 | 5.28e-257 |
| 在网时长 | 0.363 | 2.00e-199 | 1.60e-198 |
| 网络类型 | 0.322 | 9.57e-160 | 6.70e-159 |
| 支付方式 | 0.303 | 3.68e-140 | 2.21e-139 |
| 增值服务数 | 0.236 | 2.47e-81 | 1.24e-80 |
| 月费分段 | 0.228 | 5.88e-79 | 2.35e-78 |
| 无纸化账单 | 0.191 | 4.07e-58 | 1.22e-57 |
| 家庭状态 | 0.185 | 4.26e-52 | 8.52e-52 |
| 是否老年 | 0.150 | 1.51e-36 | 1.51e-36 |


过滤掉样本量不足 30 人的小组后，相对整体基线（26.54%）Lift 居前的高风险分群如下：

| 维度 · 分群 | 客户数 | 流失人数 | 流失率（Wilson 95% 区间） | Lift | 流失月费敞口 |
| :--- | ---: | ---: | :--- | ---: | ---: |
| 在网时长 · 0-6 | 1481 | 784 | 52.94%（50.4%–55.5%） | 1.99× | ¥49,896.10 |
| 增值服务数 · 1 | 966 | 442 | 45.76%（42.6%–48.9%） | 1.72× | ¥30,805.55 |
| 支付方式 · Electronic check | 2365 | 1071 | 45.29%（43.3%–47.3%） | 1.71× | ¥84,288.75 |
| 合同类型 · Month-to-month | 3875 | 1655 | 42.71%（41.2%–44.3%） | 1.61× | ¥120,847.10 |
| 网络类型 · Fiber optic | 3096 | 1297 | 41.89%（40.2%–43.6%） | 1.58× | ¥114,300.05 |
| 是否老年 · 是 | 1142 | 476 | 41.68%（38.9%–44.6%） | 1.57× | ¥38,419.60 |


### 2. 月费中位数差异与 L2 Odds Ratio 多变量印证

单维看，流失客户的月费中位数达到 **¥79.65**，未流失客户为 **¥64.43**（Mann–Whitney U = 6,003,126，p = 3.31e-54）。为排查维度共线干扰，用标准化后的单模型 L2 逻辑回归同步检验正负相关方向：

| 正向风险因子（OR &gt; 1） | 标准化系数 | Odds Ratio | 负向保护因子（OR &lt; 1） | 标准化系数 | Odds Ratio |
| :--- | ---: | ---: | :--- | ---: | ---: |
| 月费 | +0.324 | 1.382 | 在网月数 | -0.771 | 0.462 |
| 合同：月付 | +0.294 | 1.342 | 合同：两年 | -0.316 | 0.729 |
| 网络类型：光纤 | +0.151 | 1.163 | 网络类型：DSL | -0.100 | 0.905 |
| 在线安全：否 | +0.132 | 1.142 | 无纸化账单：否 | -0.091 | 0.913 |
| 支付方式：电子支票 | +0.130 | 1.139 | 在线安全：是 | -0.086 | 0.918 |


多变量方向与单维统计高度吻合：合同期长短与在网积淀对应明显更低的流失几率，而高月费、月付合同、光纤及电子支票则伴随更高的流失风险。完整系数见 [`outputs/driver_odds_ratios.csv`](outputs/driver_odds_ratios.csv)。

### 3. 月费敞口帕累托与价值风险象限

把“合同类型 × 在网时长”交叉统计后按流失月费敞口降序累计，前 6 个交叉组即可解释超过九成的流失收入损失：

| 排名 | 交叉分群（合同 × 在网分段） | 客户数 | 流失人数 | 流失月费敞口 | 单组占总敞口 | 累计敞口占比 |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 1 | Month-to-month × 0-6 | 1413 | 780 | ¥49,681.30 | 35.71% | 35.71% |
| 2 | Month-to-month × 25-48 | 802 | 264 | ¥22,557.00 | 16.21% | 51.92% |
| 3 | Month-to-month × 13-24 | 737 | 278 | ¥21,980.30 | 15.80% | 67.72% |
| 4 | Month-to-month × 7-12 | 581 | 244 | ¥18,620.15 | 13.38% | 81.10% |
| 5 | Month-to-month × 49+ | 342 | 89 | ¥8,008.35 | 5.76% | 86.86% |
| 6 | One year × 49+ | 634 | 82 | ¥7,842.95 | 5.64% | 92.50% |


以全体月费中位数（¥70.35）和整体流失率划分四象限，不同象限的人数与敞口重心如下：

| 价值风险象限 | 客户数 | 流失人数 | 象限流失率 | 平均月费 | 流失月费敞口 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 高价值高风险 | 1772 | 1001 | 56.49% | ¥86.95 | ¥87,257.05 |
| 低价值高风险 | 1761 | 565 | 32.08% | ¥42.02 | ¥25,581.70 |
| 高价值低风险 | 1743 | 236 | 13.54% | ¥94.36 | ¥23,128.35 |
| 低价值低风险 | 1767 | 67 | 3.79% | ¥35.98 | ¥3,163.75 |


“高价值高风险”象限聚集了 1772 人，基准流失率 **56.49%**，贡献了 **¥87,257.05** 的流失月费敞口。若按 1:1 均分做 90 天外呼对照实验（α=0.05、功效 0.80），检测 8 个百分点的绝对下降每组需 611 人（总计 1,222 人，当前池子充足）；若目标是检测 5 个百分点的小幅度改进，每组需 1559 人（总计 3,118 人，单期客户量不足，需要拉长入组窗口或合并相邻高危群）。详细落地方案见 [`docs/挽留实验设计.md`](docs/挽留实验设计.md)。

### 4. 留出集多容量外呼排序与情景假设

按 8:2 划分后在 20% 留出集上固定 5%–30% 外呼名额，以“合同 × 在网分段 × 支付方式”在 80% 训练段学出的分组流失率排序，显著高于“在网不超过 12 个月”经验规则与随机基线：

| 触达容量（人数） | 分组打分命中数 / 命中率 | 分组打分 Lift | 经验规则命中率（≤12月） | 随机期望命中率 |
| :--- | ---: | ---: | ---: | ---: |
| 5%（70 人） | 43 人 / 61.43% | 2.42× | 41.43% | 25.34% |
| 10%（141 人） | 92 人 / 65.25% | 2.58× | 45.39% | 25.34% |
| 20%（282 人） | 162 人 / 57.45% | 2.27× | 43.62% | 25.34% |
| 30%（423 人） | 221 人 / 52.25% | 2.06× | 45.63% | 25.34% |


在 10% 容量（141 人）、单客触达成本 ¥50、假设挽留成功率 30% 且多留存 12 个月下，情景毛价值与净收益可在 [`outputs/campaign_scenarios.csv`](outputs/campaign_scenarios.csv) 中查看全部 36 组敏感性测算。所有业务指标定义见 [`docs/指标口径.md`](docs/指标口径.md)，完整结论报告见 [`docs/业务分析报告.md`](docs/业务分析报告.md)，项目陈述与高频追问准备见 [`docs/面试讲稿.md`](docs/面试讲稿.md)。

## 目录结构

```text
telco-churn-analysis/
├── .streamlit/               # 暖白与深青绿主题配置
├── data/                     # 原始电信客户数据 CSV（7,043 行）
├── telco_da/
│   ├── config.py             # 全局路径、随机种子与情景参数常量
│   ├── load.py               # 数据质量核查与 TotalCharges 空值清洗
│   ├── transform.py          # 在网、月费分段与增值服务数量派生
│   ├── db.py                 # SQLite 建表与 SQLite/MySQL 查询执行器
│   ├── segments.py           # 分群统计、跨维立方体、四象限与帕累托计算
│   ├── stats.py              # Wilson 区间、Holm 校正、Mann-Whitney 与 L2 OR
│   ├── campaign.py           # 8:2 留出集排序测算与 36 组情景收益网格
│   ├── report.py             # outputs/*.csv、Excel、summary.json 与报告导出
│   └── templates/            # 业务分析报告 Jinja2 模板
├── sql/                      # 01–07 SQLite / MySQL 兼容业务聚合脚本
├── outputs/                  # summary.json、18 份聚合 CSV、SQLite 库与 Excel
├── docs/                     # 口径、报告、实验设计、面试讲稿与 6 页看板截图
├── tests/                    # 口径、SQL 一致性、统计、策略防泄漏与看板 AppTest
├── dashboard.py              # 6 页 Streamlit + Altair 交互看板
├── run_analysis.py           # 全链路分析执行入口
└── render_docs.py            # 从 summary.json 重渲 Markdown 文档
```

<details>
<summary>展开查看：sql/ 查询脚本与 outputs/ 核心导出清单</summary>

<br>

| 文件 | 用途 |
| :--- | :--- |
| [`sql/01_kpi_overview.sql`](sql/01_kpi_overview.sql) – [`07_value_risk_matrix.sql`](sql/07_value_risk_matrix.sql) | 整体 KPI、9 维分群、合同×在网交叉、增值服务包、在网曲线、敞口帕累托、四象限 |
| [`outputs/summary.json`](outputs/summary.json) | README 与文档模板渲染的唯一统计数据源 |
| `outputs/telco_analysis.xlsx` | 10 个工作表的自动化排版分析工作簿（含百分比/数字格式冻结首行） |
| `outputs/segment_churn.csv` / `segment_cube.csv` | 9 维单指标与 3 维联动立方体，支撑看板现场过滤与 Wilson 区间重算 |
| `outputs/dimension_tests.csv` / `driver_odds_ratios.csv` | 9 维 Cramér's V + Holm 校正明细、L2 逻辑回归全部特征标准化系数与 Odds Ratio |
| `outputs/campaign_capacity.csv` / `campaign_scenarios.csv` | 5%–30% 容量三策略对照表与 36 组成本/成功率情景敏感性表 |

</details>

## 局限说明

- 公开数据为静态单次横截面，缺少客户入网时间戳、真实流失发生日和历史外呼记录，无法做时间外前瞻回测或估计真实干预增量（Uplift），因此不适用生存分析。
- 8:2 留出集规则排序证明的是静态横截面区分度，并非线上触达转化率；所有涉及人民币净收益的数字均依赖“触达成本 50 元、成功率 30%、留存 12 个月”的外生情景参数。
- 逻辑回归 Odds Ratio 仅用作多变量方向交叉印证，未做特征筛选与超参寻优，系数大小反映固定正则化下的相关性，不能作为单一干预抓手。

## 参考与数据来源

- 数据集：[Kaggle — Telco Customer Churn](https://www.kaggle.com/datasets/blastchar/telco-customer-churn)（7,043 行原始记录）
- 统计与界面栈：[Pandas](https://pandas.pydata.org/) · [SciPy](https://scipy.org/) · [scikit-learn](https://scikit-learn.org/) · [Altair](https://altair-viz.github.io/) · [Streamlit](https://streamlit.io/)
- 方法参照：Wilson (1927) *Probable Inference* 区间估计；Holm (1979) 逐步多重假设校正