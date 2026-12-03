import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

OUT = Path(__file__).resolve().parent / "outputs"
PAGES = ["总览", "分群诊断", "交叉与曲线", "价值风险矩阵", "挽留测算", "实验设计"]

st.set_page_config(page_title="电信客户流失分析", layout="wide")
if not OUT.exists() or not (OUT / "summary.json").exists():
    st.info("请先运行 python run_analysis.py 生成 outputs/。")
    st.stop()
summary = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
page = st.sidebar.radio("分析页面", PAGES)


def data(name: str) -> pd.DataFrame:
    return pd.read_csv(OUT / f"{name}.csv")


st.title(page)
if page == "总览":
    a, b, c, d = st.columns(4)
    a.metric("客户数", f"{summary['dataset']['customers']:,}")
    b.metric("流失率", f"{summary['kpi']['churn_rate']:.1%}")
    c.metric("平均月费", f"{summary['kpi']['arpu']:.2f}")
    d.metric("流失月费敞口占比", f"{summary['kpi']['churned_mrr_share']:.1%}")
    st.altair_chart(
        alt.Chart(data("dimension_tests"))
        .mark_bar()
        .encode(x="cramers_v:Q", y=alt.Y("dimension:N", sort="-x"), tooltip=["dimension", "cramers_v", "p_holm"]),
        use_container_width=True,
    )
elif page == "分群诊断":
    segments = data("segment_churn")
    contract = st.sidebar.selectbox(
        "合同筛选", ["全部", *sorted(segments.loc[segments.dimension.eq("合同类型"), "segment"].unique())]
    )
    network = st.sidebar.selectbox("网络类型筛选", ["全部", "DSL", "Fiber optic", "No"])
    tenure = st.sidebar.selectbox("在网分段筛选", ["全部", "0-6", "7-12", "13-24", "25-48", "49+"])
    dimension = st.selectbox("分析维度", sorted(segments.dimension.unique()))
    view = segments.loc[segments.dimension.eq(dimension) & segments.customers.ge(30)].copy()
    if dimension == "合同类型" and contract != "全部":
        view = view.loc[view.segment.eq(contract)]
    if dimension == "网络类型" and network != "全部":
        view = view.loc[view.segment.eq(network)]
    if dimension == "在网时长" and tenure != "全部":
        view = view.loc[view.segment.eq(tenure)]
    chart = (
        alt.Chart(view)
        .mark_bar()
        .encode(
            x=alt.X("churn_rate:Q", axis=alt.Axis(format="%")),
            y=alt.Y("segment:N", sort="-x"),
            tooltip=["segment", "customers", "churn_rate", "wilson_low", "wilson_high", "lift"],
        )
    )
    errors = alt.Chart(view).mark_errorbar().encode(y="segment:N", x="wilson_low:Q", x2="wilson_high:Q")
    st.altair_chart(chart + errors, use_container_width=True)
    st.dataframe(view, use_container_width=True)
elif page == "交叉与曲线":
    cross = data("cross_contract_tenure")
    st.altair_chart(
        alt.Chart(cross)
        .mark_rect()
        .encode(x="tenure_segment:N", y="Contract:N", color="churn_rate:Q", tooltip=list(cross.columns)),
        use_container_width=True,
    )
    curve = data("tenure_curve")
    st.altair_chart(
        alt.Chart(curve)
        .mark_line(point=True)
        .encode(x="tenure:Q", y=alt.Y("churn_rate:Q", axis=alt.Axis(format="%")), color="Contract:N"),
        use_container_width=True,
    )
    service = (
        data("service_bundle")
        .groupby("service_count", as_index=False)
        .agg(customers=("customers", "sum"), churned=("churned", "sum"))
    )
    service["churn_rate"] = service.churned / service.customers
    st.altair_chart(
        alt.Chart(service)
        .mark_line(point=True)
        .encode(x="service_count:Q", y=alt.Y("churn_rate:Q", axis=alt.Axis(format="%"))),
        use_container_width=True,
    )
    st.caption("在网时长曲线为横截面快照，不是同期群留存，也不是月度流失概率。")
elif page == "价值风险矩阵":
    matrix = data("value_risk_matrix")
    st.altair_chart(
        alt.Chart(matrix)
        .mark_square(size=500)
        .encode(
            x="customers:Q", y="churn_rate:Q", color="quadrant:N", size="churned_mrr:Q", tooltip=list(matrix.columns)
        ),
        use_container_width=True,
    )
    st.altair_chart(
        alt.Chart(data("pareto_exposure"))
        .mark_line(point=True)
        .encode(
            x="exposure_rank:Q",
            y="cumulative_share:Q",
            color="dimension:N",
            tooltip=list(data("pareto_exposure").columns),
        ),
        use_container_width=True,
    )
    st.dataframe(matrix, use_container_width=True)
elif page == "挽留测算":
    capacity = st.sidebar.slider("名额比例", 5, 30, 10, 5) / 100
    cost = st.sidebar.slider("单次触达成本", 30, 80, 50, 10)
    success = st.sidebar.slider("挽留成功率", 20, 40, 30, 5) / 100
    campaigns = data("campaign_capacity")
    row = campaigns.loc[campaigns.method.eq("规则分组打分") & (campaigns.capacity.sub(capacity).abs() < 0.001)].iloc[0]
    cases = data("campaign_scenarios")
    case = cases.loc[
        (cases.capacity.sub(capacity).abs() < 0.001)
        & cases.contact_cost.eq(cost)
        & (cases.success_rate.sub(success).abs() < 0.001)
    ].iloc[0]
    st.metric("预计命中流失客户", f"{row.hits:.0f}")
    st.metric("命中率 Lift", f"{row.lift:.2f}")
    st.metric("情景净收益", f"{case.net_value:,.2f}")
    st.caption("情景假设/假设值，非实测；不能解释为已实现收益或挽留率提升。")
elif page == "实验设计":
    baseline = st.number_input(
        "基线流失率",
        min_value=0.01,
        max_value=0.99,
        value=float(summary["high_value_high_risk"]["churn_rate"]),
        step=0.01,
    )
    effect = st.selectbox("最小可检测效应（百分点）", [5, 8]) / 100
    n = summary["high_value_high_risk"][f"sample_size_mde_{5 if effect == 0.05 else 8}pp_each_arm"]
    st.metric("每组所需人数", f"{n:,}")
    st.write(f"当前输入基线为 {baseline:.1%}；按双比例检验、双侧显著性水平 0.05、检验效能 0.8 计算。")
    st.caption(
        "实验设计假设：客户随机分组、对照组与外呼组等比例；主指标为九十天流失率，护栏指标为投诉率和单客触达成本。"
    )
