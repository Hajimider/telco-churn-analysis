<div align="center">

# 电信客户流失分析与挽留排期工作台

面向存量留存运营的横截面诊断、月费敞口集中度、外呼名单排序与实验样本量规划

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.58%2B-FF4B4B?logo=streamlit&logoColor=white)](dashboard.py)
[![SQLite](https://img.shields.io/badge/SQL-SQLite-4479A1?logo=sqlite&logoColor=white)](sql/01_kpi_overview.sql)
[![Pytest](https://img.shields.io/badge/Pytest-13%20passed-2EA043?logo=pytest&logoColor=white)](tests/test_dashboard.py)
[![Ruff](https://img.shields.io/badge/Ruff-checked-261230?logo=ruff&logoColor=white)](pyproject.toml)

[结果速览](#结果速览) · [快速运行](#快速运行) · [看板页面](#看板页面) · [分析流程与隔离](#分析流程与隔离) · [核心发现与统计明细](#核心发现与统计明细) · [目录结构](#目录结构) · [局限说明](#局限说明)

</div>

---

客服每天能拨出的挽留电话名额有限。只按全体平均流失率拉名单，容易把坐席工时耗在月费较低或本来就有长约约束的客户身上；单看某一个维度的比例高低，又容易把小样本波动当成业务规律。

这个项目围绕 7,043 名电信客户的横截面快照，走通了字段质量核查、SQLite 聚合查询、卡方检验、Mann–Whitney U 检验、逻辑回归 Odds Ratio 与带截距项 VIF、月费敞口帕累托、分层 8:2 留出集排序测算以及 A/B 实验样本量规划，并配有 7 页 Streamlit + Altair 交互看板。

![电信客户流失分析看板总览：核心指标、九维流失率极差、高风险分群与月费中位数检验](docs/dashboard_overview.png)

总览页展示样本规模、横截面流失率、月费敞口占比、九个业务维度的流失率极差、高风险分群，以及折叠收纳的多变量 Odds Ratio、VIF 与数据质量明细。

## 结果速览

| 核心指标 | 观测结果 | 口径与统计边界 |
| :--- | ---: | :--- |
| 客户总数 / 已流失 | **7,043 / 1,869** | 全量横截面快照（含 11 名 `tenure = 0` 空值填 `0`） |
| 整体流失率 | **26.54%** | 横截面比例，不作同期群留存或因果解读 |
| 总月收入（MRR） / ARPU | **$456,116.60 / $64.76** | `MonthlyCharges` 合计及单客均值 |
| 流失月费敞口占比 | **$139,130.85（30.50%）** | 已流失客户 `MonthlyCharges` 占总体 MRR 比例 |
| 流失率极差最大维度 | **在网时长（43.42 个百分点）** | 九维卡方检验均显著，p 值范围为 5.86e-258 至 1.51e-36 |
| 头号月费敞口交叉组 | **月付 × 0-6 月** | 单组占全部流失月费敞口的 35.71%（$49,681.30） |
| 10% 留出集规则命中 | **98 / 141（69.50%）** | 分层 `8:2` 留出集测试（Lift = 2.62×），经验规则为 47.52% |
| 高价值高风险池子 | **2,043 人（52.81%）** | 按 1:1 分组，每组可用上限为 1,021 人 |

- 流失客户月费中位数为 **$79.65**，高于未流失客户的 **$64.43**（双侧 Mann–Whitney U = 6,003,126，p = 3.31e-54）。
- 参照组设定下的 L2 逻辑回归显示，光纤网络（OR = 1.646）、无纸化账单（OR = 1.448）与电子支票（OR = 1.421）对应更高流失几率，两年合同（OR = 0.272）、一年合同（OR = 0.522）与在网每增加 12 个月（OR = 0.684）对应更低流失几率。
- 前 4 个“合同 × 在网时长”组合（全部落在月付合同下）合计贡献 **81.10%** 的流失月费敞口，外呼优先覆盖月付早期新客时单位工时的敞口覆盖效率最高。

> [!NOTE]
> 这份公开数据集是静态横截面快照。分群对比、卡方极差排行与 L2 Odds Ratio 只反映统计关联，不能推断因果；按在网时长画出的曲线反映不同客群在同一时刻的状态差异，不代表单个客户第 N 个月的留存曲线。挽留净收益基于单客触达成本 $50、30% 成功率与 12 个月留存的情景假设，真实收益必须由随机对照实验验证。

## 快速运行

仓库已附带原始数据和分析脚本输出（`outputs/`），装完依赖即可启动看板；如需全量重算统计表、Excel 工作簿和 `summary.json`，按顺序执行下面三行：

```powershell
python -m pip install -r requirements.txt
python run_analysis.py
python -m streamlit run dashboard.py
```

<details>
<summary>展开查看：Notebook、静态检查与自动化测试</summary>

<br>

```powershell
python -m jupyter nbconvert --to notebook --execute --inplace notebooks/01_telco_churn_eda_and_ab_test.ipynb
python -m ruff check .
python -m pytest -q
```

13 项自动化测试覆盖数据清洗、统计与 VIF 计算、SQLite 查询对齐、留出集隔离、样本量计算、AI 配置兼容与降级，以及 7 页看板的无异常渲染与交互联动。

</details>

## 看板页面

看板读取 `outputs/` 中的汇总 CSV 与 `summary.json`，共 7 页：总览、分群诊断、交叉与曲线、价值风险矩阵、挽留测算、实验设计和 AI 流失诊断。

<table>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_segments.png" alt="分群诊断：分组流失率与月费敞口" width="100%" style="height: auto;" />
      <p align="center"><b>分群诊断</b><br>默认从支付方式切入，左右双图按流失率同行对齐展示分组流失率与美元月费敞口，下方附全中文明细表。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_cross_curve.png" alt="交叉与曲线：合同 × 在网热力图与服务包趋势" width="100%" style="height: auto;" />
      <p align="center"><b>交叉与曲线</b><br>展示合同 × 在网分段热力图（小样本 N &lt; 30 标 *）、增值服务数与网络×技术支持视图，以及默认 3 月滑动平滑的在网时长曲线。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_matrix.png" alt="价值风险矩阵：月费中位数与训练集流失率四象限定位" width="100%" style="height: auto;" />
      <p align="center"><b>价值风险矩阵</b><br>以月费中位数（$70.35）和训练集流失率（26.5%）划出四象限，气泡面积对应流失月费敞口，下方配帕累托双轴累计图。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_campaign.png" alt="挽留测算：留出集容量对比与 36 组情景收益热力图" width="100%" style="height: auto;" />
      <p align="center"><b>挽留测算</b><br>比较三种策略在同容量下的留出集命中率，并联动触达容量、单次成本、成功率与留存月数实时重算情景净收益热力图。</p>
    </td>
  </tr>
</table>

<details>
<summary>展开查看：第 6 页 A/B 实验样本量计算器截图</summary>

<br>

![实验设计：基于高价值高风险象限基线的双比例检验样本量估算](docs/dashboard_experiment.png)

默认取“高价值高风险”象限实测基线 52.8%（同时支持切换整体基线或自定义），联动 MDE、显著性水平与检验功效估算每组样本量，并标出象限每组 1,021 人的可用上限。

</details>

<details>
<summary>展开查看：第 7 页 AI 流失诊断截图</summary>

<br>

![AI 流失诊断：基于脱敏汇总的离线摘要与精炼回答卡片](docs/dashboard_ai.png)

AI 配置使用 `.env.example` 中的 `AI_BASE_URL`、`AI_MODEL`、`AI_API_KEY` 和 `AI_TIMEOUT_SECONDS`，并兼容 `OPENAI_*` 环境变量；未配置密钥时显示本地结构化摘要。

</details>

## 分析流程与隔离

表格流失分析常见的两个问题：一是把 `TotalCharges` 空字符直接丢行或用均值回填，二是拿全量数据既算分组得分又报外呼命中率。项目代码按下面顺序隔离数据流：

```text
原始 CSV（7,043 行 × 21 列）
├── 质量核查（telco_da/load.py）──> 记录 11 条 tenure=0 空 TotalCharges 并置 0，导出 data_quality.csv
├── 派生特征（telco_da/transform.py）──> 在网分段、月费分段、增值服务计数与分层 8:2 划分标志
├── SQLite 聚合层（sql/01–07 + segments.py）──> 分群、合同交叉、服务组合、在网曲线、帕累托与四象限
├── 统计检验（telco_da/stats.py）──> 九维卡方 / Mann–Whitney U / drop_first L2 Odds Ratio / 带截距项 VIF
└── 分层 8:2 留出集排序测算（telco_da/campaign.py）──> 仅用 80% 训练集统计分组流失率，映射至 20% 留出集评估 5%–30% 容量
```

### SQL 汇总示例

所有查询写在 [`sql/`](sql/) 目录下，由内置 SQLite 执行，分箱边界由 Python 派生层统一生成。

整体 KPI 与月费敞口汇总（摘自 [`sql/01_kpi_overview.sql`](sql/01_kpi_overview.sql)）：

```sql
SELECT COUNT(*) AS customers, SUM(churn_flag) AS churned,
       1.0 * SUM(churn_flag) / COUNT(*) AS churn_rate,
       AVG(MonthlyCharges) AS arpu, SUM(MonthlyCharges) AS mrr,
       SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS churned_mrr,
       1.0 * SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) / SUM(MonthlyCharges) AS churned_mrr_share
FROM customers;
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

### 1. 九维流失率极差与高风险分群

九个业务维度的卡方检验均显著，按组间流失率极差排序如下（仅反映样本组间差异，不作因果解读）：

| 业务维度 | 流失率极差（百分点） | 卡方检验 p 值 |
| :--- | ---: | ---: |
| 在网时长 | 43.42 | 2.00e-199 |
| 增值服务数 | 40.47 | 2.47e-81 |
| 合同类型 | 39.88 | 5.86e-258 |
| 网络类型 | 34.49 | 9.57e-160 |
| 支付方式 | 30.04 | 3.68e-140 |
| 月费分段 | 25.34 | 5.88e-79 |
| 家庭状态 | 20.00 | 4.26e-52 |
| 老年客户 | 18.08 | 1.51e-36 |
| 无纸化账单 | 17.24 | 4.07e-58 |

相对整体基线（26.54%）Lift 靠前的高风险分群（各组样本均 ≥ 284 人）：

| 维度 · 分群 | 客户数 | 流失人数 | 流失率 | Lift | 流失月费敞口 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 在网时长 · 0-6 | 1,481 | 784 | 52.94% | 1.99× | $49,896.10 |
| 增值服务数 · 1 | 966 | 442 | 45.76% | 1.72× | $30,805.55 |
| 支付方式 · 电子支票 | 2,365 | 1,071 | 45.29% | 1.71× | $84,288.75 |
| 合同类型 · 月付 | 3,875 | 1,655 | 42.71% | 1.61× | $120,847.10 |
| 网络类型 · 光纤 | 3,096 | 1,297 | 41.89% | 1.58× | $114,300.05 |
| 老年客户 · 是 | 1,142 | 476 | 41.68% | 1.57× | $38,419.60 |

### 2. 月费中位数差异、L2 Odds Ratio 与 VIF 检查

流失客户月费中位数达到 **$79.65**，未流失客户为 **$64.43**（Mann–Whitney U = 6,003,126，p = 3.31e-54）。为检查多变量控制后的方向一致性，使用 `drop_first=True` 编码（参照组为月付合同、DSL 网络、自动银行转账、未开通对应增值服务；连续变量按业务刻度换算为每 12 月在网、每 $10 月费）拟合 L2 逻辑回归，并用含截距项的设计矩阵计算 VIF：

| 正向风险因子（OR > 1） | 回归系数 | Odds Ratio | 负向保护因子（OR < 1） | 回归系数 | Odds Ratio |
| :--- | ---: | ---: | :--- | ---: | ---: |
| 网络类型：光纤 | +0.498 | 1.646 | 合同：两年 | -1.302 | 0.272 |
| 无纸化账单：是 | +0.370 | 1.448 | 合同：一年 | -0.650 | 0.522 |
| 支付方式：电子支票 | +0.351 | 1.421 | 在线安全：是 | -0.455 | 0.634 |
| 老年客户 | +0.249 | 1.283 | 技术支持：是 | -0.390 | 0.677 |
| 月费（每增 $10） | +0.111 | 1.117 | 在网时长（每增 12 月） | -0.380 | 0.684 |

共线性诊断（[`outputs/vif.csv`](outputs/vif.csv)）检出 3 个“无宽带服务”哑变量（`网络类型：无网络`、`在线安全：无网络服务`、`技术支持：无网络服务`）指向同一批 1,526 名客户，存在结构性完全共线（VIF = ∞），L2 正则将效应均分；其余自变量 VIF 均低于 10（最高为月费 9.20）。完整系数见 [`outputs/driver_odds_ratios.csv`](outputs/driver_odds_ratios.csv)。

### 3. 月费敞口帕累托与价值风险象限

按“合同 × 在网时长”交叉累计流失月费敞口，前 4 个月付组合占总敞口的 **81.10%**，前 6 组占 **92.50%**：

| 排名 | 交叉分群（合同 × 在网分段） | 客户数 | 流失人数 | 流失月费敞口 | 单组占总敞口 | 累计敞口占比 |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 1 | 月付 × 0-6 | 1,413 | 780 | $49,681.30 | 35.71% | 35.71% |
| 2 | 月付 × 25-48 | 802 | 264 | $22,557.00 | 16.21% | 51.92% |
| 3 | 月付 × 13-24 | 737 | 278 | $21,980.30 | 15.80% | 67.72% |
| 4 | 月付 × 7-12 | 581 | 244 | $18,620.15 | 13.38% | 81.10% |
| 5 | 月付 × 49+ | 342 | 89 | $8,008.35 | 5.76% | 86.86% |
| 6 | 一年 × 49+ | 634 | 82 | $7,842.95 | 5.64% | 92.50% |

以全体月费中位数（$70.35）和 80% 训练集流失率（26.54%）划分四象限：

| 价值风险象限 | 客户数 | 流失人数 | 象限流失率 | 平均月费 | 流失月费敞口 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 高价值高风险 | 2,043 | 1,079 | 52.81% | $87.98 | $94,751.80 |
| 低价值高风险 | 1,832 | 576 | 31.44% | $42.34 | $26,095.30 |
| 高价值低风险 | 1,472 | 158 | 10.73% | $94.29 | $15,633.60 |
| 低价值低风险 | 1,696 | 56 | 3.30% | $35.39 | $2,650.15 |

“高价值高风险”象限共 2,043 人（1:1 分组每组上限 1,021 人），实测流失率 52.81%。在 α = 0.05、功效 80% 下，检测 5 个百分点差异每组需要 1,569 人（超出上限），检测 8 个百分点差异每组需要 612 人（落在上限内）；与 [`docs/挽留实验设计.md`](docs/挽留实验设计.md) 中 56.5% 保守规划口径（每组 1,559 / 611 人）结论一致。

### 4. 分层留出集多容量外呼排序与情景假设

按分层 8:2 切分，仅在 80% 训练集统计“合同 × 在网分段 × 支付方式”流失率排序，再在 20% 留出集固定 5%–30% 容量评估：

| 触达容量（人数） | 分组打分命中数 / 命中率 | 分组打分 Lift | 经验规则命中率（≤12月） | 随机期望命中率 |
| :--- | ---: | ---: | ---: | ---: |
| 5%（70 人） | 52 人 / 74.29% | 2.80× | 51.43% | 26.54% |
| 10%（141 人） | 98 人 / 69.50% | 2.62× | 47.52% | 26.54% |
| 20%（282 人） | 165 人 / 58.51% | 2.20× | 48.94% | 26.54% |
| 30%（423 人） | 224 人 / 52.96% | 2.00× | 47.75% | 26.54% |

10% 容量（141 人）、单客触达成本 $50、假设成功率 30% 且多留存 12 个月时，按全体 ARPU（$64.76）保守估算情景净收益为 **$15,797.93**（ROI 224.1%）。全部 36 组情景见 [`outputs/campaign_scenarios.csv`](outputs/campaign_scenarios.csv)，口径定义见 [`docs/指标口径.md`](docs/指标口径.md)，书面分析见 [`docs/业务分析报告.md`](docs/业务分析报告.md)。

## 目录结构

```text
telco-churn-analysis/
├── .streamlit/               # 暖纸与沉稳钢蓝主题配置
├── data/                     # 原始电信客户数据 CSV（7,043 行）
├── telco_da/
│   ├── config.py             # 全局路径、随机种子与情景参数常量
│   ├── load.py               # 数据质量核查与 TotalCharges 空值清洗
│   ├── transform.py          # 在网、月费分段、增值服务计数与分层划分
│   ├── db.py                 # SQLite 建表与查询执行器
│   ├── segments.py           # 分群汇总与报表整合
│   ├── stats.py              # 卡方检验、Mann–Whitney、drop_first L2 OR 与 VIF
│   ├── campaign.py           # 8:2 留出集排序测算与 36 组情景收益网格
│   ├── ai_assistant.py       # 脱敏汇总驱动的 AI 诊断与离线摘要回退
│   └── report.py             # outputs/*.csv、13 表 Excel 与 summary.json 导出
├── sql/                      # 01–07 SQLite 业务聚合脚本
├── notebooks/                # 探索分析与 A/B 样本量 Notebook（含运行输出）
├── outputs/                  # summary.json、13 份聚合 CSV、SQLite 库与 13 表 Excel
├── docs/                     # 口径、业务报告、实验设计与 7 页看板截图
├── tests/                    # 口径、SQL 一致性、统计、策略防泄漏与看板测试
├── .env.example              # AI 诊断连接配置示例
├── dashboard.py              # 7 页 Streamlit + Altair 交互看板
└── run_analysis.py           # 全链路分析执行入口
```

<details>
<summary>展开查看：sql/ 查询脚本与 outputs/ 核心导出清单</summary>

<br>

| 文件 | 用途 |
| :--- | :--- |
| [`sql/01_kpi_overview.sql`](sql/01_kpi_overview.sql) – [`07_value_risk_matrix.sql`](sql/07_value_risk_matrix.sql) | 整体 KPI、9 维分群、合同×在网交叉、增值服务包、在网曲线、敞口帕累托、四象限 |
| [`outputs/summary.json`](outputs/summary.json) | 看板与报告复核的核心指标汇总 |
| `outputs/telco_analysis.xlsx` | 13 张工作表的自动化排版分析工作簿（含格式与首行冻结） |
| `outputs/02_segment_churn.csv` / `outputs/03_cross_contract_tenure.csv` | 九维分群及合同与在网分段的交叉汇总 |
| `outputs/dimension_tests.csv` / `driver_odds_ratios.csv` / `vif.csv` | 九维卡方与极差、drop_first L2 逻辑回归 OR 与带截距项 VIF |
| `outputs/campaign_capacity.csv` / `campaign_scenarios.csv` | 5%–30% 容量三策略对照表与 36 组成本/成功率情景敏感性表 |

</details>

## 局限说明

- 公开数据为静态单次横截面，缺少客户入网日期、真实流失发生时刻和历史外呼记录，不能做时间外前瞻回测或估计真实干预增量，也不适用生存分析。
- 8:2 留出集规则排序反映静态横截面区分度，不等于线上挽留转化率；净收益测算依赖触达成本、成功率与留存月数假设。
- 逻辑回归 Odds Ratio 仅用于多变量方向交叉印证，未做特征筛选与超参调优，不能把单个系数直接当成干预手段。

## 参考与数据来源

- 数据集：[Kaggle — Telco Customer Churn](https://www.kaggle.com/datasets/blastchar/telco-customer-churn)（7,043 行原始记录）
- 统计与界面栈：[Pandas](https://pandas.pydata.org/) · [SciPy](https://scipy.org/) · [scikit-learn](https://scikit-learn.org/) · [statsmodels](https://www.statsmodels.org/) · [Altair](https://altair-viz.github.io/) · [Streamlit](https://streamlit.io/)
- 方法说明：见 [`docs/指标口径.md`](docs/指标口径.md) 与 [`docs/业务分析报告.md`](docs/业务分析报告.md)。
