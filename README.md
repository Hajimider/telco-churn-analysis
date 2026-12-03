# 电信客户流失分析项目

业务问题：外呼名额有限时，应先评估哪些客户群？分析提供横截面分群、月费敞口、情景测算与实验设计，不把关联解释为因果。

## 关键结论

- 数据包含 7043 位客户，其中 1869 位已流失；整体流失率 26.5%，ARPU 64.76。
- 关联度最高的维度是合同类型，Cramér's V=0.410，Holm 校正 p=5.277e-257。
- 最大月费敞口分群为合同 × 在网分段的Month-to-month × 0-6，敞口 49681.30。

分群只报告样本量不少于 30 的结果，并给出 Wilson 95.0% 区间；多重比较采用 Holm 校正。

## 指标口径与流程

详见[指标口径](docs/指标口径.md)。流程：CSV 质量检查、Python 派生字段、SQLite SQL 聚合、统计检验与情景测算、CSV/JSON/Excel 输出、Streamlit 看板。

## 看板与运行

页面包含总览、分群诊断、交叉与曲线、价值风险矩阵、挽留测算、实验设计。`python -m pip install -r requirements.txt` 安装依赖，`python run_analysis.py` 运行分析，`python -m streamlit run dashboard.py` 启动看板。

## SQL 亮点

整体查询汇总客户数、流失人数、ARPU 和月收入：

```sql
SELECT COUNT(*) AS customers, SUM(churn_flag) AS churned,
       AVG(MonthlyCharges) AS arpu, SUM(MonthlyCharges) AS mrr
FROM dwd_customers;
```

分群结果按维度排序，SQL 文件还包含流失率及贡献度计算：

```sql
SELECT dimension, segment, customers, churned, churn_rate,
       RANK() OVER (PARTITION BY dimension ORDER BY churn_rate DESC) AS rate_rank
FROM segment_summary;
```

## 局限

数据为横截面快照，不能推断因果；在网曲线不是同期群留存。挽留收益属于情景假设/假设值，非实测。