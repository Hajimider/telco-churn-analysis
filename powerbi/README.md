# Power BI 最低成本直连 ADS 看板包

> **定位与口径说明**：本目录直接复用 Python/SQL 流水线产出的 `outputs/*.csv` 作为 **ADS 聚合宽表**，不在 Power BI 中重做清洗与建模。所有挽留净收益、ROI 与排序 Lift 均为**离线留出集 / 情景测算结果，非真实上线财务回流**。

## 目录内容

- [`power_query_m.pq`](power_query_m.pq)：参数化 Power Query M 脚本，仅需修改 `OutputsFolder` 路径参数即可一键加载全部 12 张核心 ADS CSV（列类型已显式绑定）。
- [`measures.dax`](measures.dax)：10 项核心业务 DAX 度量值（整体流失率、高危月收暴露、高危月收占比、高危在网可入组人数、帕累托累计暴露占比、动态 TopN 暴露贡献、What-if 联动挽留净收益与 ROI、AB 协变量最大绝对 SMD、Top10% 最佳排序 Lift）。

## 数据模型关系（ADS 宽表星型/轻量关联）

无需导入明细分行数据（仅 `outputs/*.csv` 汇总表，总体积 < 50 KB，秒级刷新）：

| 关系（左表 → 右表） | 关联键 | 基数与筛选方向 | 说明 |
| :--- | :--- | :--- | :--- |
| `dimension_tests` → `02_segment_churn` | `dimension` | `1 : *`（单向） | 选择卡方维度排行，联动筛选分群流失明细 |
| `03_cross_contract_tenure` ↔ `06_pareto_exposure` | `contract` + `tenure_segment` | 建议新建唯一复合键列或以 `06_pareto_exposure` 为主驱动表 | 联动热力图与帕累托排名 |
| `01_kpi_overview`、`04_service_bundle`、`05_tenure_curve`、`07_value_risk_matrix`、`driver_odds_ratios`、`ab_balance` | 独立汇总表 | 无关联 | 直接驱动卡片、矩阵、森林图与均衡校验 |
| `campaign_scenarios`、`campaign_capacity` | 共享 `capacity` 切片器 | 可选建立独立 `dim_capacity` 维度表（`1 : *`） | 联动 144 组情景热力图与五种排序 Lift 对比 |

## 2 页高管交互看板设计

### 页 1：流失大盘监控与价值风险矩阵
- **顶部 KPI 卡片区**：客户总数、`[整体流失率]`、总 MRR、`[高危月收暴露]`、`[高危月收占比]`、`[高危在网可入组人数]`。
- **左中（价值风险四象限）**：矩阵/气泡图绑定 `07_value_risk_matrix`（`avg_monthly_charge` × `churn_rate`，气泡大小 `customers`，提示框展示 `active_customers` 与 `churned_mrr`）。
- **右中（帕累托敞口图）**：柱线组合图绑定 `06_pareto_exposure`（X 轴 `exposure_rank`，柱值 `churned_mrr`，折线 `[帕累托累计暴露占比]`），附加 `[动态 TopN 暴露贡献]` 卡片（默认 Top 4 = 81.10%）。
- **底部双栏**：左侧 `03_cross_contract_tenure` 合同 × 在网矩阵热力图；右侧 `05_tenure_curve` 按 `contract` 分色的在网横截面折线图。

### 页 2：归因下钻与 144 组外呼 ROI What-if 模拟
- **左栏（归因下钻）**：上方 `dimension_tests` Cramér's V 横向条形图，点击维度联动下方 `02_segment_churn` 分群流失率与 `churned_mrr` 对比表；左下附 `driver_odds_ratios` OR 与置信区间森林图/表。
- **右上（What-if 模拟参数台）**：4 个切片器分别绑定 `campaign_scenarios` 的 `capacity`、`contact_cost`、`success_rate`、`retain_months`，直接驱动 `[情景挽留净收益]`、`[情景挽留 ROI]` 卡片与净收益敏感性矩阵。
- **右下（策略与实验校验）**：`campaign_capacity` 五种排序 Lift 柱状图（附 `[Top10% 最佳排序 Lift]` 卡片）+ `ab_balance` 协变量均衡表与 `[AB 协变量最大绝对 SMD]` 状态卡（目标 `< 0.1`）。

## 5 分钟 Power BI Desktop 复现步骤

1. 打开 Power BI Desktop → **主页 → 转换数据 → 管理参数 → 新建参数**，名称填 `OutputsFolder`，类型选**文本**，当前值填入本地 `telco-churn-analysis\outputs` 绝对路径。
2. 新建**空查询** → 打开**高级编辑器** → 粘贴 [`power_query_m.pq`](power_query_m.pq)（可将脚本中 `OutputsFolder = ...` 替换为直接引用第 1 步参数，并右键 `AdsBundle` 中每张表选择“添加为新查询”）。
3. 点击**关闭并应用**，等待 12 张汇总表加载完成（通常 < 3 秒）。
4. 在**模型视图**按上表建立 `dimension_tests[dimension]` → `02_segment_churn[dimension]` 关系。
5. 新建一个 `_Measures` 空表，将 [`measures.dax`](measures.dax) 中的 10 项度量值逐条创建并设置百分比/美元显示格式。
6. 按“页 1 / 页 2”布局拖入视觉对象与切片器；在页 2 底部注明口径角标：**“留出集评估 / 离线情景测算，非真实上线财务回流”**。
