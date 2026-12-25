<div align="center">

# 电信客户流失分析与挽留排期

横截面流失拆解、五种外呼排序对照与 A/B 样本量规划

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Live Portal](https://img.shields.io/badge/Live%20Portal-GitHub%20Pages-222222?logo=githubpages&logoColor=white)](https://hajimider.github.io/telco-churn-analysis/)
[![Hive SQL](https://img.shields.io/badge/Hive%20SQL-8%2F8%20PASS-FDEE21?logo=apachehive&logoColor=black)](sql/hive/README.md)
[![MySQL](https://img.shields.io/badge/MySQL-8%2B%2F9%2B-4479A1?logo=mysql&logoColor=white)](sql/01_kpi_overview.sql)
[![Power BI](https://img.shields.io/badge/Power%20BI-2%20Pages%20PBIP-F2C811?logo=powerbi&logoColor=black)](powerbi/README.md)
[![Pytest](https://img.shields.io/badge/Pytest-46%20passed-2EA043?logo=pytest&logoColor=white)](tests/test_dashboard.py)
[![Ruff](https://img.shields.io/badge/Ruff-checked-261230?logo=ruff&logoColor=white)](pyproject.toml)

[在线静态门户](https://hajimider.github.io/telco-churn-analysis/) · [结果速览](#结果速览) · [快速运行](#快速运行) · [静态门户与看板视图](#静态门户与看板视图) · [分析流程与防泄漏](#分析流程与防泄漏) · [主要发现](#主要发现) · [目录结构](#目录结构) · [局限](#局限)

</div>

---

挽留团队每天能拨打的外呼名额有限。直接按整体流失率抽人，预算容易落在低月费或长约客户上；挑分析维度时如果只比较组间极差，分档越细的字段又往往排在前面。

本项目基于 Kaggle 公开的 7,043 名电信客户横截面数据，完成了清洗校验、汇总建模、统计检验、五种外呼排序对比以及 A/B 分层分组。对外展示统一采用零后端的 Apache ECharts 静态交互门户（[`portal/index.html`](portal/index.html)，由 [`scripts/build_portal.py`](scripts/build_portal.py) 编译，已发布至 GitHub Pages）与 **Power BI** 双页成品看板（[`telco_churn.pbip`](powerbi/telco_churn.pbip)），均直读 `outputs/` 静态产物，无需连接数据库即可打开。分析核对链路采用 MySQL 关系库（`pymysql` 分批写入 31 列强类型 InnoDB 表、`utf8mb4_bin` 排序与复合索引，CI 接入 `mysql:8.4` service 容器），同时配套经 Beeline 实跑验证的 **Hive SQL** 数仓迁移包。统计部分涵盖九维 Pearson 卡方（附 Cramér's V 与 BH-FDR 校正）、双侧 Mann–Whitney U 和去共线 `statsmodels.Logit`（含 95% CI 与辅助回归 VIF）；策略部分涵盖分层 8:2 留出集五种排序对照、5,174 名在网客户外呼名单导出以及 955 名在网高价值高风险客户的分层随机分组。

![电信客户流失静态交互门户总览（Apache ECharts）：核心指标、九维流失差异排行、高风险分群与月费中位数检验](docs/portal_overview.png)

静态门户（[`portal/index.html`](portal/index.html)）采用编辑简报风格，首页展示核心指标、九维排行（可切流失率极差或 Cramér's V）、月费中位数检验和高风险分群表；其余视图覆盖分群与交叉热力、敞口帕累托与象限、挽留排序与 A/B 规划。下面展示其余 3 个门户视图以及 Power BI 双页成品截图，完整交互门户可通过顶部 GitHub Pages 徽章或 [在线静态门户](https://hajimider.github.io/telco-churn-analysis/) 直接访问。

## 结果速览

| 指标 | 结果 | 口径 |
| :--- | ---: | :--- |
| 客户总数 / 已流失 / 在网 | 7,043 / 1,869 / 5,174 | 全量快照（11 条 `tenure = 0` 的空 `TotalCharges` 置 `0`） |
| 整体流失率 | 26.54% | 横截面比例，不当成留存曲线或因果结论 |
| 总月收入（MRR） / ARPU | $456,116.60 / $64.76 | 全量 `MonthlyCharges` 合计与均值；情景估值改用训练集 ARPU $64.93 |
| 流失月费敞口占比 | $139,130.85（30.50%） | 已流失客户月费占总 MRR 比例 |
| 关联最强维度（Cramér's V） | 合同类型（V = 0.410） | BH-FDR p = 5.28e-257；按极差排则在网时长居首（43.42 pp） |
| 敞口最大交叉组 | 月付 × 0-6 月 | 单组占全部流失月费敞口 35.71%（$49,681.30） |
| 10% 留出集命中（141 人） | 104 / 98 / 101 人 | 逻辑回归概率 73.76% / 分组规则 69.50% / 期望挽回月费 71.63% |
| 高价值高风险象限 | 历史 2,025 / 在网 955 人 | 流失率 52.84%；1:1 分组在网每组上限 477 人（历史每组 1,012 人） |

- 流失客户月费中位数 $79.65，留存客户 $64.43（Mann–Whitney U = 6,003,126，p = 3.31e-54）。
- 80% 训练集（n = 5,634）拟合去共线 Logit，伪 R² = 0.278，15 个特征里 11 项 p < 0.05；不含截距最大 VIF 是月费的 9.20。
- 前 4 个“合同 × 在网时长”组合全是月付，合起来占了 81.10% 的流失月费敞口。

> [!NOTE]
> 数据是静态横截面。组间对比、卡方效应量和逻辑回归 OR 都只说明关联，不能推因果。在网时长曲线比较的是同一时点下不同老新客户，不是追踪同一批人第 N 个月的留存率。挽留净收益里用到的成本、成功率和留存月数是情景假设，真效果得靠随机对照实验回传。

## 快速运行

在线查看可直接访问 [GitHub Pages 静态交互门户](https://hajimider.github.io/telco-churn-analysis/)，或下载后用 Power BI Desktop 打开 [`powerbi/telco_churn.pbip`](powerbi/telco_churn.pbip)。仓库内置原始 CSV 与已生成的 `outputs/`，安装依赖后即可在本地编译并打开静态交互门户（无需连接 MySQL）。如需重跑 `run_analysis.py` 重新生成 16 份 CSV、16 表 Excel（`outputs/telco_analysis.xlsx`）与 `outputs/summary.json`，请先在环境变量或本地 `.env` 中配置 `MYSQL_URL`（兼容 `DATABASE_URL`，或分别配置 `MYSQL_HOST` / `MYSQL_PORT` / `MYSQL_USER` / `MYSQL_PASSWORD` / `MYSQL_DATABASE`，占位示例见 [`.env.example`](.env.example)）：

```powershell
python -m pip install -r requirements.txt

# 编译零后端 Apache ECharts 静态交互门户（完成后在浏览器打开 portal/index.html）
python scripts/build_portal.py
Start-Process portal/index.html

# 如需重跑完整分析流水线，先填入实际可用的 MySQL 连接串（以下为占位符）
$env:MYSQL_URL = "mysql://user:password@127.0.0.1:3306/telco_churn"
python run_analysis.py
```

<details>
<summary>Notebook、静态检查与测试</summary>

<br>

```powershell
python -m jupyter nbconvert --to notebook --execute --inplace notebooks/01_telco_churn_eda_and_ab_test.ipynb
python -m ruff check .
python -m pytest -q
```

46 条测试覆盖数据加载校验、卡方/VIF 与输入合法性校验、真实 MySQL 下 7 份脚本全列对齐（含 `02_segment_churn`、`06_pareto_exposure`、`07_value_risk_matrix`）、`customers` 表隔离与复合索引校验、`MYSQL_URL`/离散环境变量与缺失配置报错校验、`tests/test_hive_and_powerbi.py` 的 3 项 Hive/Power BI 迁移包校验、Notebook 代码单元语法校验、分层留出集防泄漏（含默认路径一致、无标记互斥分层切分与外呼名单排序）、A/B 随机分组与分层 Neyman 方差推断/模拟基线校验/部分回传缺失与 SRM 告警、AI 离线摘要与在线降级显性提示，以及 7 页看板渲染、动态指标口径、基线联动与控件交互。本地执行 `pytest` 涉及 SQL 测试时同样需配置可连通的 MySQL 实例。CI 见 [`.github/workflows/ci.yml`](.github/workflows/ci.yml)，每次 push 和 PR 启动 `mysql:8.4` service 容器并注入 `MYSQL_URL`，自动跑 `ruff check --no-cache .`、`python -m compileall -q telco_da run_analysis.py` 和 `pytest -q -p no:cacheprovider`。

</details>

## 静态门户与看板视图

静态门户（[`portal/index.html`](portal/index.html)）由 [`scripts/build_portal.py`](scripts/build_portal.py) 编译，直接读取 `outputs/` 下的静态汇总产物，基于 Apache ECharts 在浏览器端完成交互，共 4 个视图：经营总览（见页首主图）、分群与交叉热力、敞口帕累托与象限、挽留排序与 A/B 规划。

<table width="100%">
  <tr>
    <td width="100%" valign="top">
      <img src="docs/portal_segments.png" alt="静态门户：分群与交叉热力（Apache ECharts）" width="100%" style="height: auto;" />
      <p align="center"><b>02 分群与交叉热力</b><br>支持在 9 个业务维度间切换（默认支付方式），同步更新分组流失率（含 26.5% 全体均值虚线）、月费敞口双图与明细表；下方集成合同 × 在网时长交叉热力图（N &lt; 30 标 *）、增值服务包组合图（可切网络 × 技术支持）与在网月数流失率曲线（默认 3 月滑动均值）。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/portal_pareto.png" alt="静态门户：敞口帕累托与价值风险矩阵（Apache ECharts）" width="100%" style="height: auto;" />
      <p align="center"><b>03 敞口帕累托与象限</b><br>按训练集月费中位数（$70.50）与基线流失率（26.5%）划定四象限并展示在网可入组规模；并排呈现流失月费敞口帕累托图（含 80% 累计阈值线）与价值 × 风险气泡矩阵（可切体量与敞口柱图），底部明细表支持帕累托与四象限切换。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/portal_campaign.png" alt="静态门户：挽留排序、收益与 A/B 规划（Apache ECharts）" width="100%" style="height: auto;" />
      <p align="center"><b>04 挽留排序与 A/B 规划</b><br>对比分层 8:2 留出集（n = 1,409）上五种排序策略在 5%–30% 容量下的表现（命中率、召回率、覆盖月费、Lift）；集成 4 参数联动的 ROI 情景测算与成本 × 成功率热力矩阵（并列训练集 ARPU 主口径与命中客群均月费参考口径），底部包含 MDE 样本量规划曲线（标注在网池上限 477 人/组）与协变量均衡性检验表。</p>
    </td>
  </tr>
</table>

> [!NOTE]
> 对外展示统一采用 GitHub Pages 静态交互门户（[`hajimider.github.io/telco-churn-analysis`](https://hajimider.github.io/telco-churn-analysis/)）与 Power BI 双页成品看板（[`powerbi/telco_churn.pbip`](powerbi/telco_churn.pbip)）。仓库内分析模块另保留以下两项能力：
> - **实验回传评估（`telco_da/experiment.py`）**：支持按“高价值高风险（52.8%）”或“整体（26.5%）”联动在网池容量上限，内置模拟（默认对照 52.8% / 实验 44.8%）或读取 CSV 的 ITT 回传复盘评估器，输出回传完整率、各组缺失、SRM 告警，并在有效分层 ≥ 2 时并列报告分层加权 ITT 降幅、分层 Z 检验 p 值与 95% CI。
> - **AI 流失诊断（`telco_da/ai_assistant.py`）**：通过 `.env.example` 中的 `AI_BASE_URL`、`AI_MODEL`、`AI_API_KEY`、`AI_TIMEOUT_SECONDS` 配置（兼容 `CHURN_AI_*` 与 `OPENAI_*` 前缀），基于脱敏汇总发起诊断请求，并显性区分在线诊断、未配置接口时的本地离线摘要以及调用失败/校验未通过后的降级提示。

## 分析流程与防泄漏

写这类横截面流失分析最容易踩两个坑：一是把 `TotalCharges` 的空串删掉或用均值填，二是先用全量数据算阈值再看留出集得分。流水线按下面顺序把训练集和留出集拆开：

```text
原始 CSV（7,043 行 × 21 列）
├── 质量核查（telco_da/load.py）──> 只把 tenure=0 的 11 条空 TotalCharges 置 0，写出 data_quality.csv
├── 派生与切分（telco_da/transform.py）──> 先做分层 8:2 划分，再只用训练集月费中位数 $70.50 定义 high_value
├── MySQL 聚合（telco_da/db.py + sql/01–07）──> 建 31 列 InnoDB 表（utf8mb4_bin + 复合索引）并分批导入，算分群、交叉、帕累托、四象限
├── 统计检验（telco_da/stats.py）──> 九维卡方（Cramér's V + BH-FDR / Bonferroni）、Mann–Whitney U、训练集 Logit OR 与 VIF
├── 排序与外呼（telco_da/campaign.py）──> 留出集五种排序对照、144 组情景网格、5,174 人外呼名单
└── 实验工具（telco_da/experiment.py）──> 955 名在网高价值高风险客户分层分组、均衡检验、ITT 回传评估
```

### SQL 聚合示例

SQL 文件都在 [`sql/`](sql/)，面向标准 MySQL 8+/9+ 编写。[`telco_da/db.py`](telco_da/db.py) 基于 `pymysql` 连接 MySQL（配套 `cryptography` 与 `python-dotenv`），重跑时先 `DROP TABLE IF EXISTS customers`，再创建 31 列强类型 InnoDB 表（`utf8mb4_bin` 排序），设置 `PRIMARY KEY (customerID)` 与复合索引 `(is_training, Contract, tenure_segment)`，并通过 `executemany` 分批导入（默认 `batch_size=1000`）；[`run_analysis.py`](run_analysis.py) 用 `try...finally` 关连接。

整体 KPI 与月费敞口（[`sql/01_kpi_overview.sql`](sql/01_kpi_overview.sql) 源码）：

```sql
-- Overall customer, churn, and monthly-fee exposure metrics.
SELECT
    COUNT(*) AS customers,
    CAST(SUM(churn_flag) AS SIGNED) AS churned,
    CAST(SUM(churn_flag) AS DOUBLE) / COUNT(*) AS churn_rate,
    CAST(SUM(MonthlyCharges) AS DOUBLE) / COUNT(*) AS arpu,
    CAST(SUM(MonthlyCharges) AS DOUBLE) AS mrr,
    CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE) AS churned_mrr,
    CAST(SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS DOUBLE)
        / NULLIF(CAST(SUM(MonthlyCharges) AS DOUBLE), 0) AS churned_mrr_share
FROM customers;
```

多维分群、Lift 与组内排名（摘自 [`sql/02_segment_churn.sql`](sql/02_segment_churn.sql) 末尾主查询）：

```sql
SELECT
    s.dimension,
    s.segment,
    s.customers,
    s.churned,
    CAST(s.churned AS DOUBLE) / s.customers AS churn_rate,
    (CAST(s.churned AS DOUBLE) / s.customers) / NULLIF(o.overall_rate, 0) AS lift,
    CAST(s.churned AS DOUBLE) / NULLIF(o.total_churn, 0) AS churn_share,
    s.churned_mrr,
    RANK() OVER (PARTITION BY s.dimension ORDER BY CAST(s.churned AS DOUBLE) / s.customers DESC) AS rate_rank
FROM segments AS s
CROSS JOIN overall AS o
ORDER BY s.dimension, rate_rank, s.segment;
```

## 主要发现

### 1. 九维卡方：极差 vs Cramér's V

九维都用未加 Yates 校正的 Pearson 卡方（`correction=False`），同时做 BH-FDR 和 Bonferroni 校正。分档一多，组间极差很容易被拉高，所以排序看 Cramér's V：

| 业务维度 | Cramér's V | 流失率极差（pp） | 原始 p 值 | BH-FDR 校正 p 值 |
| :--- | ---: | ---: | ---: | ---: |
| 合同类型（3 档） | 0.410 | 39.88 | 5.86e-258 | 5.28e-257 |
| 在网时长（5 档） | 0.363 | 43.42 | 2.00e-199 | 8.98e-199 |
| 网络类型（3 档） | 0.322 | 34.49 | 9.57e-160 | 2.87e-159 |
| 支付方式（4 档） | 0.303 | 30.04 | 3.68e-140 | 8.29e-140 |
| 增值服务数（7 档） | 0.236 | 40.47 | 2.47e-81 | 4.45e-81 |
| 月费分段（4 档） | 0.228 | 25.34 | 5.88e-79 | 8.81e-79 |
| 无纸化账单（2 档） | 0.192 | 17.24 | 2.61e-58 | 3.36e-58 |
| 家庭状态（4 档） | 0.185 | 20.00 | 4.26e-52 | 4.79e-52 |
| 老年客户（2 档） | 0.151 | 18.08 | 9.48e-37 | 9.48e-37 |

按极差算，在网时长（43.42 pp）第一，切了 7 档的增值服务数（40.47 pp）第二。换成 Cramér's V，合同类型（0.410）升到第一，增值服务数掉回第五（0.236）。校正后 9 个维度仍全部显著。

相对整体流失率（26.54%）Lift 最高的 6 个细分群（每组都不低于 966 人）：

| 维度 · 分群 | 客户数 | 流失人数 | 流失率 | Lift | 流失月费敞口 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 在网时长 · 0-6 | 1,481 | 784 | 52.94% | 1.99× | $49,896.10 |
| 增值服务数 · 1 | 966 | 442 | 45.76% | 1.72× | $30,805.55 |
| 支付方式 · 电子支票 | 2,365 | 1,071 | 45.29% | 1.71× | $84,288.75 |
| 合同类型 · 月付 | 3,875 | 1,655 | 42.71% | 1.61× | $120,847.10 |
| 网络类型 · 光纤 | 3,096 | 1,297 | 41.89% | 1.58× | $114,300.05 |
| 老年客户 · 是 | 1,142 | 476 | 41.68% | 1.57× | $38,419.60 |

### 2. 去共线逻辑回归与 VIF

月费对比上，流失组中位数 $79.65，高于留存组的 $64.43（双侧 Mann–Whitney U = 6,003,126，p = 3.31e-54）。

之前版本直接给 `OnlineSecurity` 和 `TechSupport` 展开哑变量，结果这两列的“无网络服务”和 `InternetService_No` 重合在同一批 1,526 人上，算出三个 `VIF = ∞`。[`telco_da/stats.py`](telco_da/stats.py) 合并冗余列、只留 `InternetService_No`，拟合前先验满秩，再在 80% 训练集（n = 5,634）上用无正则 `statsmodels.Logit` 做统计推断（伪 R² = 0.278）。注意项目中两套回归分工不同：推断与驱动因子解释走无正则 `statsmodels.Logit`，而留出集排序打分与在网外呼排期走默认 L2 正则的 `sklearn.LogisticRegression(solver="lbfgs", max_iter=1000)`，两者共用同一训练集与去共线特征集。基准组为月付、DSL、银行自动转账、未开通对应服务；在网时长按每 12 个月、月费按每 $10 计：

| 特征 | 系数 | Odds Ratio | 95% CI | Wald p 值 | 显著（p < 0.05） |
| :--- | ---: | ---: | :---: | ---: | :---: |
| 网络类型：光纤 | +0.514 | 1.672 | [1.226, 2.280] | 1.16e-03 | 是 |
| 支付方式：电子支票 | +0.432 | 1.540 | [1.254, 1.892] | 3.90e-05 | 是 |
| 无纸化账单：是 | +0.408 | 1.504 | [1.280, 1.768] | 7.39e-07 | 是 |
| 老年客户 | +0.182 | 1.200 | [0.998, 1.443] | 5.30e-02 | 否 |
| 月费（每增 $10） | +0.115 | 1.122 | [1.044, 1.206] | 1.76e-03 | 是 |
| 支付方式：邮寄支票 | +0.089 | 1.093 | [0.852, 1.403] | 4.82e-01 | 否 |
| 伴侣：是 | +0.036 | 1.037 | [0.876, 1.228] | 6.72e-01 | 否 |
| 支付方式：信用卡（自动） | -0.038 | 0.963 | [0.750, 1.236] | 7.65e-01 | 否 |
| 家属：是 | -0.246 | 0.782 | [0.643, 0.951] | 1.37e-02 | 是 |
| 在网时长（每增 12 月） | -0.359 | 0.698 | [0.659, 0.740] | 3.49e-34 | 是 |
| 技术支持：是 | -0.389 | 0.678 | [0.558, 0.823] | 8.30e-05 | 是 |
| 在线安全：是 | -0.486 | 0.615 | [0.510, 0.742] | 3.77e-07 | 是 |
| 合同：一年 | -0.697 | 0.498 | [0.394, 0.629] | 5.06e-09 | 是 |
| 网络类型：无网络 | -0.771 | 0.463 | [0.329, 0.650] | 8.57e-06 | 是 |
| 合同：两年 | -1.352 | 0.259 | [0.177, 0.378] | 2.60e-12 | 是 |

去共线后没有无穷大 VIF，不含截距最大的是月费 9.20（低于阈值 10），其次是光纤 4.87、无宽带 3.56。无宽带网络的 OR 恢复成 0.463（p = 8.57e-06）。比较有意思的是老年客户：单维度看它流失率有 41.68%，但控住合同、月费和服务后 p 退到了 0.053，擦边不显著；邮寄支票、有伴侣和信用卡自动扣款也不显著。完整数据在 [`outputs/driver_odds_ratios.csv`](outputs/driver_odds_ratios.csv) 和 [`outputs/vif.csv`](outputs/vif.csv)。

### 3. 月费敞口、四象限与 A/B 样本量

按“合同 × 在网时长”累计流失月费敞口，前 4 项全是月付，占掉 81.10%；加上第 5、6 项达到 92.50%：

| 排名 | 交叉分群（合同 × 在网分段） | 客户数 | 流失人数 | 流失月费敞口 | 单组占总敞口 | 累计敞口占比 |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 1 | 月付 × 0-6 | 1,413 | 780 | $49,681.30 | 35.71% | 35.71% |
| 2 | 月付 × 25-48 | 802 | 264 | $22,557.00 | 16.21% | 51.92% |
| 3 | 月付 × 13-24 | 737 | 278 | $21,980.30 | 15.80% | 67.72% |
| 4 | 月付 × 7-12 | 581 | 244 | $18,620.15 | 13.38% | 81.10% |
| 5 | 月付 × 49+ | 342 | 89 | $8,008.35 | 5.76% | 86.86% |
| 6 | 一年 × 49+ | 634 | 82 | $7,842.95 | 5.64% | 92.50% |

四象限只用 80% 训练集阈值切：月费中位数 $70.50、流失率 26.54%。历史总数和当前在网可入组人数分开列：

| 价值风险象限 | 历史客户数 | 已流失 | 在网可入组 | 象限流失率 | 平均月费 | 流失月费敞口 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 高价值高风险 | 2,025 | 1,070 | 955 | 52.84% | $88.13 | $94,117.95 |
| 低价值高风险 | 1,850 | 585 | 1,265 | 31.62% | $42.61 | $26,729.15 |
| 高价值低风险 | 1,466 | 157 | 1,309 | 10.71% | $94.39 | $15,563.15 |
| 低价值低风险 | 1,702 | 57 | 1,645 | 3.35% | $35.52 | $2,720.60 |

高价值高风险按实测流失率 52.84% 算样本量。双侧 α = 0.05、功效 0.80 下，测 5 pp 下降要 1,569 人/组（共 3,138 人），测 8 pp 要 612 人/组（共 1,224 人）。按历史总数（每组 1,012 人）看似足够检验 8 pp，但已流失的 1,070 人无法入组，实际可入组的在网客户仅 955 人（477 人/组），单期检验 5 pp 尚缺 1,092 人/组，检验 8 pp 亦缺 135 人/组。实际开展实验需跨期滚动拉新或放宽入组条件。

[`telco_da/experiment.py`](telco_da/experiment.py) 已按 `Contract × tenure_segment`（种子 42）把 955 名在网客户拆成对照 478 人和实验 477 人（5 层都在月付下）。均衡表 [`outputs/ab_balance.csv`](outputs/ab_balance.csv) 里，月费 SMD = 0.0257、在网时长 SMD = 0.0096、网络类型卡方 p = 0.8997；合同类型全是月付，卡方 p 值留空。回传评估器同时保留非分层 ITT 结果并在有效分层 ≥ 2 时输出按原始分配层占比加权的 Neyman 分层推断（`stratified_churn_reduction`、`stratified_se`、`stratified_p_value`、`stratified_ci_low`、`stratified_ci_high`、`strata_used`）；内置模拟默认使用高危池基线（对照组 52.8% / 实验组 44.8%，对应 8 pp MDE 目标）。详见 [`docs/挽留实验设计.md`](docs/挽留实验设计.md)。

### 4. 五种排序对照、情景假设与外呼名单

在分层 8:2 留出集（n = 1,409，流失率 26.54%）上对比五种排序。`期望挽回月费` 按 `risk_prob × MonthlyCharges` 降序；PR-AUC 取平均精确率（AP）。10% 容量（141 人）结果如下：

| 排序方法 | 10% 命中数 | 命中率 | Lift | 覆盖流失月费（占比） | ROC-AUC | PR-AUC |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 逻辑回归概率 | 104 | 73.76% | 2.78× | $8,603.30（31.61%） | 0.836 | 0.630 |
| 期望挽回月费 | 101 | 71.63% | 2.70× | $9,085.75（33.39%） | 0.813 | 0.596 |
| 分组规则 | 98 | 69.50% | 2.62× | $6,692.35（24.59%） | 0.804 | 0.557 |
| 在网不超过12个月 | 67 | 47.52% | 1.79× | $4,283.80（15.74%） | 0.674 | 0.388 |
| 随机选择期望 | 37.4 | 26.54% | 1.00× | $2,723.42（10.01%） | 0.500 | 0.265 |

想多命中人头，选逻辑回归概率（104 人）；想护住更多月费，期望挽回月费少命中 3 人，却多覆盖了 $482.45 的流失月费（33.39% 对 31.61%）。5%–30% 全档见 [`outputs/campaign_capacity.csv`](outputs/campaign_capacity.csv)。

情景网格按分组规则命中数与训练集 ARPU（$64.93）算，共 144 组（4 容量 × 3 成本 × 3 成功率 × 4 留存月数），见 [`outputs/campaign_scenarios.csv`](outputs/campaign_scenarios.csv)。默认 10% 容量（141 人）、单客成本 $50、成功率 30%、多留 12 个月，主口径净收益 $15,857.29（毛收益 $22,907.29、成本 $7,050.00，ROI 224.9%）；留存切到 6 / 18 / 24 月时，净收益是 $4,403.65 / $27,310.94 / $38,764.58。表内同步附命中客群实际平均月费（`hit_avg_monthly_charge`）与参考估值对照（默认场景命中均月费 $65.87，参考净收益 $16,190.64、参考 ROI 229.7%），看板第 5 页 KPI 也已明确标注“分组规则”。

5,174 名在网客户的打分排期导出在 [`outputs/outbound_call_list.csv`](outputs/outbound_call_list.csv)（高风险 295 人、中风险 930 人、低风险 3,949 人），按期望月费敞口降序并带建议动作，看板第 5 页“在网外呼排期”Tab 可直接预览和下载。口径见 [`docs/指标口径.md`](docs/指标口径.md)，简报见 [`docs/业务分析报告.md`](docs/业务分析报告.md)。

## 目录结构

```text
telco-churn-analysis/
├── .github/workflows/ci.yml  # CI：mysql:8.4 service、ruff 检查、compileall 与 pytest
├── .streamlit/               # 本地兼容主题配置（供回归测试）
├── data/                     # 原始电信客户 CSV（7,043 行）
├── telco_da/
│   ├── config.py             # 路径、种子与情景参数（含 6/12/18/24 月）
│   ├── load.py               # 数据质量检查与 TotalCharges 空值清洗
│   ├── transform.py          # 先分层 8:2 划分，再算训练集月费中位数
│   ├── db.py                 # MySQL 连接配置、31 列 InnoDB 建表索引、分批写入与查询封装
│   ├── segments.py           # 九维清单与训练集四象限
│   ├── stats.py              # 卡方（Cramér's V + BH-FDR）、Mann–Whitney、Logit OR 与 VIF
│   ├── campaign.py           # 五种排序留出集评估、144 组情景、5,174 人外呼名单
│   ├── experiment.py         # 分层 1:1 随机分组、均衡检验与部分回传/SRM 告警 ITT 评估器
│   ├── ai_assistant.py       # 脱敏汇总驱动的 AI 诊断与离线回退
│   └── report.py             # 16 份 CSV、16 表 Excel 与 summary.json 导出
├── sql/                      # 01–07 MySQL 8+/9+ 聚合脚本
│   └── hive/                 # 00 DDL + 01–07 Hive SQL 迁移脚本与对照文档
├── portal/                   # GitHub Pages 静态交互门户（Apache ECharts）
├── scripts/                  # 静态门户编译脚本（build_portal.py）
├── powerbi/                  # 参数化 Power Query M、10 项 DAX 与直连复现说明
├── notebooks/                # 无 matplotlib 依赖、已执行的 6 代码单元分析 Notebook
├── outputs/                  # summary.json、16 份 CSV 与 16 表 Excel
├── docs/                     # 口径、业务报告、实验设计与展示截图（4 张静态门户、2 张 Power BI）
├── tests/                    # 46 项测试（加载、MySQL SQL 全对齐/索引/配置校验、Hive/Power BI、统计、防泄漏、分层实验、Notebook 语法、看板）
├── .env.example              # MySQL 连接与 AI 诊断环境变量示例
├── pyproject.toml            # 依赖、Python 版本与 ruff/pytest 配置
├── requirements.txt          # 依赖清单
├── dashboard.py              # 本地兼容保留（供回归测试）
└── run_analysis.py           # 一键重跑脚本
```

<details>
<summary>sql/ 脚本与 outputs/ 文件清单</summary>

<br>

| 文件 | 用途 |
| :--- | :--- |
| [`sql/01_kpi_overview.sql`](sql/01_kpi_overview.sql) – [`07_value_risk_matrix.sql`](sql/07_value_risk_matrix.sql) | 整体 KPI、九维分群、合同×在网交叉、增值服务包、在网曲线、帕累托、含在网人数的四象限 |
| [`outputs/summary.json`](outputs/summary.json) | 核心汇总指标（看板与文档共用，含 `training_arpu`、`sample_sizes`、`logit` 伪 R²） |
| `outputs/telco_analysis.xlsx` | 16 张工作表的 Excel（冻结首行、自动筛选、列宽约束与百分比/美元格式） |
| `outputs/02_segment_churn.csv` / `03_cross_contract_tenure.csv` / `06_pareto_exposure.csv` / `07_value_risk_matrix.csv` | 分群、交叉、帕累托、含在网人数的四象限 |
| `outputs/dimension_tests.csv` / `driver_odds_ratios.csv` / `vif.csv` | 九维检验、去共线 Logit OR（含 95% CI 与 p 值）、VIF |
| `outputs/campaign_capacity.csv` / `campaign_scenarios.csv` / `outbound_call_list.csv` | 5%–30% 容量排序对比、144 组情景网格、5,174 人外呼名单 |
| `outputs/ab_assignment.csv` / `ab_balance.csv` | 955 名在网高价值高风险客户随机分组与均衡检验 |
| `outputs/data_quality.csv` | 空字符串、重复编号与取值异常检查记录 |

</details>

## 局限

- 只有一份静态横截面，缺入网时间、流失日期和历史外呼记录，做不了时间外回测、生存分析或真实因果估计。
- 8:2 留出集排序测的是静态区分度，不代表线上挽留率；情景净收益强依赖单客成本、成功率和留存月数三个假设。
- 逻辑回归分两套口径：驱动因子推断用无正则 `statsmodels.Logit`，排序打分与外呼排期用默认 L2 的 `sklearn.LogisticRegression`；均未做正则化调参或非线性特征。
- 在网高价值高风险池单期只有 955 人（477 人/组），按现基线撑不起 5 pp 或 8 pp 的单期 80% 功效检验；拿到真实回传之前，实验部分只能算方案和模拟试算。

## 参考与数据来源

- 数据集：[Kaggle — Telco Customer Churn](https://www.kaggle.com/datasets/blastchar/telco-customer-churn)（7,043 行）
- 工具栈：[Pandas](https://pandas.pydata.org/) · [SciPy](https://scipy.org/) · [scikit-learn](https://scikit-learn.org/) · [statsmodels](https://www.statsmodels.org/) · [Apache ECharts](https://echarts.apache.org/) · [Power BI](https://powerbi.microsoft.com/)
- 文档：[`docs/指标口径.md`](docs/指标口径.md)、[`docs/业务分析报告.md`](docs/业务分析报告.md)、[`docs/挽留实验设计.md`](docs/挽留实验设计.md)

## Hive SQL 迁移与 Power BI 直连 ADS 看板

### Hive SQL 迁移（[`sql/hive/`](sql/hive/)）

为便于对接生产数仓，已将 `sql/01–07.sql` 按 Hive 规范整理为迁移脚本包。**全部 8 份 `.hql`（`00` DDL + `01~07`）已在本地 Docker `hive-metastore`（`apache/hive:4.0.0`）+ `spark-thrift`（`apache/spark:3.5.6`）共享 `hive-warehouse` 卷环境下通过 Beeline 全量实跑验证（8/8 PASS）**；该验证属于本地集群实跑与离线口径迁移，非真实生产线上集群或财务回流：

- [`sql/hive/00_ddl_ods_dwd_ads.hql`](sql/hive/00_ddl_ods_dwd_ads.hql)：ODS 原始快照、DWD 清洗派生宽表与 7 张 ADS 指标表的分层 DDL（`PARTITIONED BY (dt STRING) STORED AS ORC`，SNAPPY 压缩）。
- `sql/hive/01_kpi_overview.hql` – `07_value_risk_matrix.hql`：1:1 迁移 MySQL 验证口径，统一采用 `WHERE dt = '${biz_date}'` 分区裁剪、`CAST(... AS DOUBLE)`、`COALESCE`/`NVL`、`CONCAT`、窗口函数替代标量子查询、`/*+ MAPJOIN */` 及 `DISTRIBUTE BY / SORT BY`。
- 语法差异对照与执行示例见 [`sql/hive/README.md`](sql/hive/README.md)。

### Power BI 直连 ADS 看板（[`powerbi/`](powerbi/)）

工程入口：[`powerbi/telco_churn.pbip`](powerbi/telco_churn.pbip)。直接复用 `outputs/*.csv` 聚合结果作为 ADS 宽表，不在 Power BI 中重做 Python 清洗：

- [`powerbi/power_query_m.pq`](powerbi/power_query_m.pq)：参数化 Power Query M 脚本，仅修改 `OutputsFolder` 路径即可加载 12 张核心 ADS CSV（列类型已显式绑定）。
- [`powerbi/measures.dax`](powerbi/measures.dax)：10 项核心 DAX 度量值（整体流失率、高危月收暴露与占比、帕累托累计与动态 TopN 暴露贡献、What-if 联动挽留净收益与 ROI、AB 协变量最大绝对 SMD、Top10% 最佳排序 Lift）。
- 模型关系、2 页高管看板布局与 5 分钟复现步骤见 [`powerbi/README.md`](powerbi/README.md)。

<table>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/powerbi_dashboard_p1.png" alt="Power BI 页 1：大盘监控与价值风险敞口（1920×1101）" width="100%" style="height: auto;" />
      <p align="center"><b>Power BI 页 1：大盘监控与价值风险敞口</b>（1920×1101）<br><code>7,043</code> 名客户 · 整体流失率 <code>26.54%</code> · 高危月收暴露 <code>$94.12 千</code>（占比 <code>67.65%</code>）· 在网可入组 <code>955</code> 人，配套帕累托敞口柱线图、四象限明细与合同在网曲线。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/powerbi_dashboard_p2.png" alt="Power BI 页 2：归因下钻与 144 组外呼 ROI What-if 模拟（1920×1101）" width="100%" style="height: auto;" />
      <p align="center"><b>Power BI 页 2：归因下钻与 144 组外呼 ROI What-if 模拟</b>（1920×1101）<br>支持容量 / 成本 / 成功率 / 留存月数四切片器联动，默认档位净收益 <code>$15.86 千</code> · ROI <code>224.9%</code> · Top 10% Lift <code>2.78×</code> · A/B 最大绝对 SMD <code>0.0257</code>。</p>
    </td>
  </tr>
</table>

> [!NOTE]
> 上述 Power BI 看板中的挽留净收益、ROI 与排序 Lift 均为**留出集 / 离线情景测算，非真实上线财务回流**。
