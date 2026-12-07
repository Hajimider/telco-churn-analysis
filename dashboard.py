from __future__ import annotations

import json
from html import escape
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from telco_da.ai_assistant import QUESTIONS, diagnose, load_settings
from telco_da.stats import localize_feature, sample_size_two_proportions

OUT = Path(__file__).resolve().parent / "outputs"
PAGES = ["总览", "分群诊断", "交叉与曲线", "价值风险矩阵", "挽留测算", "实验设计", "AI 流失诊断"]
BLUE, INDIGO, SKY, AMBER, ROSE = "#2E6DA4", "#6B5CA5", "#3B7CB8", "#D4882A", "#D95F43"
INK, MUTED, GRID, AXIS, BASELINE = "#263238", "#57534e", "#EBE3D7", "#ded6cb", "#78716c"
st.set_page_config(page_title="电信客户流失分析", page_icon=":material/insights:", layout="wide")
st.components.v1.html(
    '''<script>
    try {
      const root = window.parent.document.documentElement;
      root.lang = "zh-CN";
      root.translate = false;
      root.setAttribute("translate", "no");
      root.classList.add("notranslate");
      if (!window.parent.document.querySelector('meta[name="google"][content="notranslate"]')) {
        const meta = window.parent.document.createElement("meta");
        meta.name = "google";
        meta.content = "notranslate";
        window.parent.document.head.appendChild(meta);
      }
    } catch (_) {}
    </script>''',
    height=0,
)


@st.cache_data(show_spinner=False)
def load_summary() -> dict:
    return json.loads((OUT / "summary.json").read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def load_data(name: str) -> pd.DataFrame:
    return pd.read_csv(OUT / f"{name}.csv")


def style_chart(chart: alt.TopLevelMixin) -> alt.TopLevelMixin:
    return (
        chart.configure(background="transparent", font="Arial, Microsoft YaHei, sans-serif")
        .configure_view(strokeOpacity=0)
        .configure_axis(labelColor=MUTED, titleColor=INK, gridColor=GRID, domainColor=AXIS, tickColor=AXIS)
        .configure_legend(titleColor=INK, labelColor=MUTED, orient="top")
        .configure_title(color=INK, anchor="start", fontSize=15, fontWeight=600)
        .configure_range(category=[BLUE, INDIGO, SKY, AMBER, ROSE, "#94A3B8"])
    )


def md_money(value: float, decimals: int = 2) -> str:
    return f"\\${value:,.{decimals}f}"


def money(value: float, decimals: int = 2) -> str:
    return f"${value:,.{decimals}f}"


def localize_segment(value: object, dimension: str | None = None) -> str:
    labels = {
        "Month-to-month": "月付", "One year": "一年", "Two year": "两年", "Fiber optic": "光纤", "DSL": "DSL",
        "Electronic check": "电子支票", "Mailed check": "邮寄支票", "Bank transfer (automatic)": "银行转账（自动）",
        "Credit card (automatic)": "信用卡（自动）", "Yes": "是", "No": "否", "No internet service": "无网络服务",
    }
    text = labels.get(str(value), str(value))
    if dimension == "tech_support":
        return {"是": "已开通", "否": "未开通"}.get(text, text)
    if dimension in {"network_type", "网络类型"} and text == "否":
        return "无网络"
    return text


def metric_row(items: list[tuple[str, str, str, str]], *, key: str | None = None) -> None:
    with st.container(key=key):
        for column, (label, value, note, color) in zip(st.columns(len(items), gap="small"), items):
            with column:
                st.metric(f":{color}[{label}]", value, delta=note, delta_color=color, delta_arrow="off", border=True)


@st.cache_data(show_spinner=False)
def segment_view(segments: pd.DataFrame, tests: pd.DataFrame, dimension: str) -> tuple[pd.DataFrame, float]:
    selected = segments.loc[segments.dimension.eq(dimension)].copy().sort_values("churn_rate", ascending=False)
    selected["分组"] = selected.segment.map(lambda value: localize_segment(value, dimension))
    p_value = float(tests.set_index("dimension").loc[dimension, "p_value"])
    return selected, p_value


@st.cache_data(show_spinner=False)
def high_risk_segments(segments: pd.DataFrame) -> pd.DataFrame:
    selected = segments.query("customers >= 30").sort_values(["lift", "churned_mrr"], ascending=False).head(6).copy()
    selected["分群"] = selected.apply(
        lambda row: f"{localize_segment(row.dimension)} · {localize_segment(row.segment)}", axis=1
    )
    return selected[["分群", "churn_rate", "lift", "churned_mrr"]].rename(
        columns={"churn_rate": "流失率", "lift": "相对整体倍数", "churned_mrr": "月费敞口"}
    )


@st.cache_data(show_spinner=False)
def cross_view(cross: pd.DataFrame) -> pd.DataFrame:
    cross = cross.copy()
    cross["合同"] = cross.contract.map(localize_segment)
    cross["格内标签"] = cross.apply(
        lambda row: f"{row.churn_rate:.1%} · N={int(row.customers):,}{'*' if row.customers < 30 else ''}", axis=1
    )
    return cross


@st.cache_data(show_spinner=False)
def pareto_view_data(pareto: pd.DataFrame, segments: pd.DataFrame, dimension: str) -> pd.DataFrame:
    if dimension == "合同 × 在网分段（主口径）":
        result = pareto.copy()
        result["segment_name"] = result.contract.map(localize_segment) + " × " + result.tenure_segment.astype(str)
    else:
        result = segments.loc[segments.dimension.eq(dimension)].sort_values("churned_mrr", ascending=False).copy()
        result = result.rename(columns={"segment": "segment_name"})
        result["contract"] = dimension
        result["tenure_segment"] = result.segment_name
        result["exposure_rank"] = range(1, len(result) + 1)
        result["cumulative_share"] = result.churned_mrr.cumsum() / result.churned_mrr.sum()
    return result.sort_values("exposure_rank").head(12).copy()


@st.cache_data(show_spinner=False)
def campaign_heatmap_data(scenarios: pd.DataFrame, capacity: float, months: int, arpu: float) -> pd.DataFrame:
    grid = scenarios.loc[np.isclose(scenarios.capacity, capacity) & scenarios.retain_months.eq(months)].copy()
    grid["实时净收益"] = grid.expected_retained * arpu * months - grid.selected * grid.contact_cost
    grid["收益标签"] = grid["实时净收益"].map(lambda value: money(value, 0))
    return grid


def page_header(title: str, takeaway: str, badges: tuple[str, ...] = ()) -> None:
    st.title(title)
    with st.container(border=True):
        st.markdown(f"**核心结论**　{takeaway}")
        st.markdown("　".join(badges or (":orange-badge[横截面快照]",)))


def diagnosis_evidence(summary: dict) -> dict[str, list[str]]:
    strongest = summary["strongest_dimension"]
    cross = load_data("03_cross_contract_tenure")
    early = cross.loc[cross.contract.eq("Month-to-month") & cross.tenure_segment.eq("0-6")].iloc[0]
    top_exposure = load_data("06_pareto_exposure").nsmallest(4, "exposure_rank")
    first = top_exposure.iloc[0]
    capacity = load_data("campaign_capacity").query("capacity == 0.1").set_index("method")
    rules = capacity.loc["分组规则"]
    experience = capacity.loc["在网不超过12个月"]
    random = capacity.loc["随机选择期望"]
    scenario = load_data("campaign_scenarios").query(
        "capacity == 0.1 and contact_cost == 50 and success_rate == 0.3 and retain_months == 12"
    ).iloc[0]
    quadrant = summary["high_value_high_risk"]
    rate = float(quadrant["churn_rate"])
    each_5 = sample_size_two_proportions(rate, rate - .05)
    each_8 = sample_size_two_proportions(rate, rate - .08)
    return {
        "高危客群": [
            f"{strongest['dimension']}的流失率极差最大，为 {strongest['churn_rate_range'] * 100:.2f} 个百分点。",
            (
                f"月付 × 0–6 月客户流失率 {early.churn_rate:.1%}（{int(early.churned):,}/{int(early.customers):,}），"
                f"全体客户流失率为 {summary['churn_rate']:.1%}。"
            ),
        ],
        "月费敞口": [
            f"前 {len(top_exposure)} 个组合均为月付，累计占总流失月费敞口 {top_exposure.exposure_share.sum():.1%}。",
            (
                f"月付 × 0–6 月组合贡献 {money(first.churned_mrr)}（{first.exposure_share:.1%}），"
                f"该组 {int(first.churned):,} 人流失。"
            ),
            (
                f"流失客户月费中位数 {money(summary['monthly_charges_test']['churned_median'])}，"
                f"留存客户为 {money(summary['monthly_charges_test']['retained_median'])}。"
            ),
        ],
        "挽留测算": [
            (
                f"10% 容量下分组规则命中 {int(rules.hits)}/{int(rules.selected)}（{rules.hit_rate:.1%}），"
                f"经验规则 {experience.hit_rate:.1%}，随机期望 {random.hit_rate:.1%}。"
            ),
            (
                f"假设触达成本 {money(scenario.contact_cost)}、成功率 {scenario.success_rate:.0%}、"
                f"留存 {int(scenario.retain_months)} 月，净收益 {money(scenario.net_value)}，"
                f"ROI {scenario.net_value / (scenario.selected * scenario.contact_cost):.1%}。"
            ),
        ],
        "实验设计": [
            (
                f"高价值高风险客群有 {int(quadrant['customers']):,} 人，流失率 {rate:.1%}，"
                f"1:1 分组每组最多 {int(quadrant['customers']) // 2:,} 人。"
            ),
            f"双侧显著性水平 5%、功效 80% 时，5pp 每组需 {each_5:,} 人，8pp 每组需 {each_8:,} 人。",
        ],
    }


if not (OUT / "summary.json").exists():
    st.info("请先运行 `python run_analysis.py` 生成 outputs/ 分析结果。")
    st.stop()

summary = load_summary()
with st.sidebar:
    st.markdown(":material/insights: **客户流失分析**")
    with st.container(border=True):
        st.markdown("**数据快照**")
        st.markdown(f"样本　**{summary['customers']:,}**")
        st.caption("分析口径：横截面客户快照")
    page = st.radio("页面导航", PAGES, key="page_navigation")
st.html(
    """<style>
    .stApp { font-variant-numeric: tabular-nums; }
    .block-container { padding: 2rem 2rem 3rem; max-width: 1440px; }
    [data-testid="stAppDeployButton"] { display: none; }
    [data-testid="stMetric"] { min-height: 109px; background: #FFFDF9; }
    [data-testid="stMetricValue"] div { font-size: clamp(1.15rem, 1.65vw, 1.8rem); }
    .st-key-quadrant_metrics [data-testid="stColumn"]:nth-child(1) [data-testid="stMetric"] { border-top: 3px solid #a94a3e; }
    .st-key-quadrant_metrics [data-testid="stColumn"]:nth-child(2) [data-testid="stMetric"] { border-top: 3px solid #a36a2f; }
    .st-key-quadrant_metrics [data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"] { border-top: 3px solid #2465ad; }
    .st-key-quadrant_metrics [data-testid="stColumn"]:nth-child(4) [data-testid="stMetric"] { border-top: 3px solid #4c5c96; }
    .diagnosis-answer {
        padding: 1rem 1.125rem; background: #FFFDF9; border: 1px solid #E2D9CE;
        border-left: 4px solid #2465ad; border-radius: 10px;
    }
    .diagnosis-answer h2 { font-size: 1rem; margin: 0 0 .4rem; padding: 0; }
    .diagnosis-answer p { font-size: .94rem; line-height: 1.6; margin: 0 0 .6rem; white-space: pre-line; }
    .diagnosis-answer p:last-child { margin-bottom: 0; }
    </style>"""
)

if page == "总览":
    page_header("客户流失总览", "合同、网络与服务配置的流失率存在明显差异，描述性关联不代表干预因果。")
    mrr = float(summary["mrr"])
    churned_mrr = float(summary["churned_mrr"])
    metric_row([
        ("客户数", f"{summary['customers']:,}", "横截面客户样本", "blue"),
        ("流失率", f"{summary['churn_rate']:.1%}", "全体样本比例", "orange"),
        ("平均月费 ARPU", money(summary["arpu"]), "每位客户月均", "violet"),
        ("流失月费敞口占比", f"{summary['churned_mrr_share']:.1%}", "流失月费 / 总月费", "red"),
    ])
    st.caption(f"月费敞口　{md_money(churned_mrr/1000, 1)}k / {md_money(mrr/1000, 1)}k")
    left, right = st.columns([1.05, 1], gap="large")
    with left, st.container(border=True):
        st.subheader(":material/analytics: 九维流失率极差排行")
        dimensions = load_data("dimension_tests").sort_values("churn_rate_range", ascending=False).copy()
        dimensions["dimension_label"] = dimensions.dimension.map(localize_segment)
        dimensions["差异（pp）"] = dimensions.churn_rate_range * 100
        bars = alt.Chart(dimensions).mark_bar(size=20, cornerRadiusEnd=4, color=BLUE).encode(
            x=alt.X("差异（pp）:Q", title="流失率极差（百分点）", scale=alt.Scale(domain=[0, 50])),
            y=alt.Y("dimension_label:N", title="分析维度", sort="-x"),
            tooltip=[alt.Tooltip("dimension_label:N", title="维度"), alt.Tooltip("差异（pp）:Q", title="流失率极差", format=".2f"), alt.Tooltip("p_value:Q", title="卡方检验 p 值", format=".2e")],
        )
        text = alt.Chart(dimensions).mark_text(align="left", dx=5, color=INK).encode(
            x="差异（pp）:Q", y=alt.Y("dimension_label:N", sort="-x"), text=alt.Text("差异（pp）:Q", format=".1f")
        )
        st.altair_chart(style_chart(bars + text), width="stretch", height=330)
        st.caption("九个维度的卡方检验均显著，最小 p = 5.86e-258，最大 p = 1.51e-36。")
    with right, st.container(border=True):
        st.subheader(":material/flag: 高风险分群速览")
        segments = high_risk_segments(load_data("02_segment_churn"))
        st.dataframe(segments, hide_index=True, width="stretch", column_config={"流失率": st.column_config.NumberColumn(format="percent"), "相对整体倍数": st.column_config.NumberColumn(format="%.2f×"), "月费敞口": st.column_config.NumberColumn(format="$%.2f")})
        st.subheader(":material/payments: 月费中位数差异")
        monthly = summary["monthly_charges_test"]
        metric_row([
            ("流失月费中位数", money(monthly["churned_median"]), "流失客户", "red"),
            ("留存月费中位数", money(monthly["retained_median"]), "留存客户", "blue"),
            ("检验 p 值", f"{monthly['p_value']:.2e}", "双侧检验", "violet"),
        ])
        st.caption(f"U = {monthly['u_statistic']:,.0f}；双侧 Mann–Whitney U 检验。")
    with st.expander(":material/analytics: 多变量 Odds Ratio 交叉印证与共线性检查"):
        drivers = load_data("driver_odds_ratios").copy()
        drivers["feature_label"] = drivers.feature.map(localize_feature)
        drivers["方向"] = np.where(drivers.odds_ratio >= 1, "OR ≥ 1", "OR < 1")
        chart = alt.Chart(drivers).mark_bar(size=18, cornerRadiusEnd=4).encode(
            x=alt.X("odds_ratio:Q", title="Odds Ratio", scale=alt.Scale(domain=[min(0.2, drivers.odds_ratio.min() - .1), max(2, drivers.odds_ratio.max() + .1)])),
            y=alt.Y("feature_label:N", title=None, sort="-x"),
            color=alt.Color("方向:N", scale=alt.Scale(domain=["OR ≥ 1", "OR < 1"], range=[ROSE, SKY]), legend=None),
            tooltip=[alt.Tooltip("feature_label:N", title="特征"), alt.Tooltip("coefficient:Q", title="系数", format=".3f"), alt.Tooltip("odds_ratio:Q", title="OR", format=".3f")],
        )
        baseline = alt.Chart(pd.DataFrame({"or": [1.0]})).mark_rule(color=INK, strokeDash=[5, 4]).encode(x="or:Q")
        st.altair_chart(style_chart(chart + baseline), width="stretch", height=510)
        st.caption("参照组为月付合同、DSL 网络、自动银行转账及未开通对应增值服务；连续变量刻度为每增 12 月和每增 $10。")
        vif = load_data("vif").copy()
        vif["feature"] = vif.feature.map(localize_feature)
        vif["VIF"] = vif.vif.map(lambda value: "∞（完全共线）" if np.isinf(value) else f"{value:.2f}")
        st.dataframe(vif[["feature", "VIF"]].rename(columns={"feature": "特征"}), hide_index=True, width="stretch")
        st.caption("三个无网络服务哑变量均指向 1,526 名无宽带客户，因此完全共线；其余特征中月费 VIF 最高为 9.20，小于 10。")
    with st.expander(":material/fact_check: 数据质量审计"):
        quality = load_data("data_quality").rename(columns={"check": "检查项", "count": "记录数", "handling": "处理方式"})
        st.dataframe(quality, hide_index=True, width="stretch")

elif page == "分群诊断":
    page_header("分群诊断", "在同一业务维度内对照分组流失率和月费敞口。")
    segments = load_data("02_segment_churn")
    dimensions = list(segments.dimension.drop_duplicates())

    def segment_diagnostics() -> None:
        selected_dimension = st.selectbox("分析维度", dimensions, index=dimensions.index("支付方式") if "支付方式" in dimensions else 0, key="segment_dimension")
        selected, p_value = segment_view(segments, load_data("dimension_tests"), selected_dimension)
        order = selected["分组"].tolist()
        highest = selected.iloc[0]
        metric_row([
            ("分析维度客户数", f"{int(selected.customers.sum()):,}", "当前维度", "blue"),
            ("最高流失分组", f"{highest['分组']} · {highest.churn_rate:.1%}", "分组流失率", "red"),
            ("流失率极差（pp）", f"{(selected.churn_rate.max()-selected.churn_rate.min())*100:.1f}", "组间最大差异", "orange"),
            ("卡方检验 p 值", f"{p_value:.2e}", "维度整体检验", "violet"),
        ])
        left, right = st.columns(2, gap="large")
        with left, st.container(border=True):
            st.subheader("分组流失率")
            bars = alt.Chart(selected).mark_bar(size=20, color=BLUE, cornerRadiusEnd=4).encode(x=alt.X("churn_rate:Q", title="流失率", axis=alt.Axis(format="%")), y=alt.Y("分组:N", sort=order, title=None), tooltip=["分组:N", "customers:Q", alt.Tooltip("churn_rate:Q", format=".1%")])
            reference = alt.Chart(pd.DataFrame({"rate": [summary["churn_rate"]]})).mark_rule(color=ROSE, strokeDash=[5, 4]).encode(x="rate:Q")
            st.altair_chart(style_chart(bars + reference), width="stretch", height=300)
        with right, st.container(border=True):
            st.subheader("分组流失月费敞口")
            exposure = alt.Chart(selected).mark_bar(size=20, color=INDIGO, cornerRadiusEnd=4).encode(x=alt.X("churned_mrr:Q", title="月费敞口", axis=alt.Axis(labelExpr="'$' + format(datum.value, ',.0f')")), y=alt.Y("分组:N", sort=order, title=None), tooltip=["分组:N", alt.Tooltip("churned_mrr:Q", title="月费敞口", format=",.2f")])
            st.altair_chart(style_chart(exposure), width="stretch", height=300)
        table = selected[["分组", "customers", "churned", "churn_rate", "lift", "churned_mrr"]].rename(columns={"customers": "客户数", "churned": "流失人数", "churn_rate": "流失率", "lift": "相对整体倍数", "churned_mrr": "流失月费敞口"})
        st.dataframe(table, hide_index=True, width="stretch", column_config={"客户数": st.column_config.NumberColumn(format="%d"), "流失人数": st.column_config.NumberColumn(format="%d"), "流失率": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1), "相对整体倍数": st.column_config.NumberColumn(format="%.2f×"), "流失月费敞口": st.column_config.NumberColumn(format="$%.2f")})

    segment_diagnostics()

elif page == "交叉与曲线":
    page_header("交叉与曲线", "联合分组用于补充单维度观察，在网曲线仍是横截面差异。")
    cross = cross_view(load_data("03_cross_contract_tenure"))
    base = alt.Chart(cross).encode(x=alt.X("tenure_segment:N", title="在网分段", sort=["0-6", "7-12", "13-24", "25-48", "49+"], axis=alt.Axis(labelAngle=0)), y=alt.Y("合同:N", title=None, sort=["月付", "一年", "两年"]))
    heat = base.mark_rect(cornerRadius=3).encode(color=alt.Color("churn_rate:Q", title="流失率", scale=alt.Scale(scheme="blues")), tooltip=["合同:N", "tenure_segment:N", "customers:Q", alt.Tooltip("churn_rate:Q", format=".1%")])
    labels = base.mark_text(fontSize=12).encode(color=alt.condition(alt.datum.churn_rate >= cross.churn_rate.max() * .60, alt.value("white"), alt.value(INK)), text="格内标签:N")
    with st.container(border=True):
        st.subheader(":material/grid_on: 合同 × 在网分段")
        st.altair_chart(style_chart(heat + labels), width="stretch")
        st.caption("* 表示该格样本量 N < 30。")
    service = load_data("04_service_bundle")

    def service_bundle_chart() -> None:
        service_mode = st.radio("服务组合视图", ["增值服务数趋势", "网络类型 × 技术支持"], horizontal=True, key="service_view")
        with st.container(border=True):
            if service_mode == "增值服务数趋势":
                grouped = service.groupby("service_count", as_index=False).agg(customers=("customers", "sum"), churned=("churned", "sum"))
                grouped["churn_rate"] = grouped.churned / grouped.customers
                chart = alt.Chart(grouped).mark_line(point=True, strokeWidth=3, color=BLUE).encode(x=alt.X("service_count:Q", title="增值服务数", axis=alt.Axis(tickMinStep=1)), y=alt.Y("churn_rate:Q", title="流失率", axis=alt.Axis(format="%")), tooltip=["service_count:Q", "customers:Q", alt.Tooltip("churn_rate:Q", format=".1%")])
            else:
                localized = service.copy()
                localized["网络类型"] = localized.network_type.map(lambda value: localize_segment(value, "network_type"))
                localized["技术支持"] = localized.tech_support.map(lambda value: localize_segment(value, "tech_support"))
                chart = alt.Chart(localized).mark_bar(cornerRadiusEnd=4).encode(x=alt.X("网络类型:N", title="网络类型"), y=alt.Y("churn_rate:Q", title="流失率", axis=alt.Axis(format="%")), color=alt.Color("技术支持:N", title="技术支持", scale=alt.Scale(domain=["已开通", "未开通", "无网络服务"], range=[SKY, AMBER, INDIGO])), xOffset="技术支持:N", tooltip=["网络类型:N", "技术支持:N", "customers:Q", alt.Tooltip("churn_rate:Q", format=".1%")])
            st.altair_chart(style_chart(chart), width="stretch")

    service_bundle_chart()

    curve = load_data("05_tenure_curve")

    def tenure_curve_chart() -> None:
        curve_mode = st.radio("在网时长曲线", ["3月滑动均值", "原始点"], horizontal=True, key="tenure_curve_mode")
        visible_curve = curve.sort_values(["contract", "tenure"]).copy()
        visible_curve["合同"] = visible_curve.contract.map(localize_segment)
        if curve_mode == "3月滑动均值":
            visible_curve["churn_rate"] = visible_curve.groupby("contract", observed=True).churn_rate.transform(lambda values: values.rolling(3, min_periods=1, center=True).mean())
        line = alt.Chart(visible_curve).mark_line(point=curve_mode == "原始点", strokeWidth=2.5).encode(x=alt.X("tenure:Q", title="在网月数", axis=alt.Axis(tickMinStep=6)), y=alt.Y("churn_rate:Q", title="流失率", axis=alt.Axis(format="%")), color=alt.Color("合同:N", title="合同类型", scale=alt.Scale(domain=["月付", "一年", "两年"], range=[ROSE, BLUE, AMBER])), tooltip=["合同:N", "tenure:Q", "customers:Q", alt.Tooltip("churn_rate:Q", format=".1%")])
        st.altair_chart(style_chart(line), width="stretch")
        st.caption("早期长约单月样本 N < 10；曲线反映横截面不同在网时长客户的状态，不代表队列留存。")

    tenure_curve_chart()

elif page == "价值风险矩阵":
    page_header("价值风险矩阵", "象限以月费中位数与训练集流失率为参照，帮助定位描述性客群。")
    matrix = load_data("07_value_risk_matrix").copy()
    color_map = {"高价值高风险": ROSE, "低价值高风险": AMBER, "高价值低风险": BLUE, "低价值低风险": SKY}
    rows = matrix.set_index("quadrant")
    quadrant_metrics = []
    for name, color in zip(color_map, ("red", "orange", "blue", "primary")):
        row = rows.loc[name]
        note = f"流失率 {row.churn_rate:.1%} · 敞口 {money(row.churned_mrr, 0)}"
        quadrant_metrics.append((name, f"{int(row.customers):,} 人", note, color))
    metric_row(quadrant_metrics, key="quadrant_metrics")
    matrix["象限名称"] = matrix.quadrant
    median_fee = float(summary["monthly_fee_median"])
    train_rate = float(summary["training_churn_rate"])
    points = alt.Chart(matrix).mark_circle(opacity=.82, stroke="#FFFDF9", strokeWidth=2).encode(
        x=alt.X("avg_monthly_charge:Q", title="分群平均月费（USD）", scale=alt.Scale(domain=[20, 110])),
        y=alt.Y("churn_rate:Q", title="分群流失率", axis=alt.Axis(format="%"), scale=alt.Scale(domain=[0, .65])),
        size=alt.Size("churned_mrr:Q", title="流失月费敞口", scale=alt.Scale(range=[300, 1800])),
        color=alt.Color("象限名称:N", scale=alt.Scale(domain=list(color_map), range=list(color_map.values())), legend=None),
        tooltip=["象限名称:N", "customers:Q", alt.Tooltip("avg_monthly_charge:Q", title="平均月费", format="$,.2f"), alt.Tooltip("churn_rate:Q", title="流失率", format=".1%"), alt.Tooltip("churned_mrr:Q", title="月费敞口", format="$,.2f")],
    )
    names = alt.Chart(matrix).mark_text(align="center", dx=0, dy=alt.ExprRef(expr="datum.quadrant === '高价值高风险' ? -26 : -16"), fontSize=11, color=INK).encode(x="avg_monthly_charge:Q", y="churn_rate:Q", text="象限名称:N")
    x_rule = alt.Chart(pd.DataFrame({"x": [median_fee]})).mark_rule(strokeDash=[5, 4], color=BASELINE).encode(x="x:Q")
    y_rule = alt.Chart(pd.DataFrame({"y": [train_rate]})).mark_rule(strokeDash=[5, 4], color=BASELINE).encode(y="y:Q")
    x_label = alt.Chart(pd.DataFrame({"x": [median_fee], "y": [.63], "label": [f"月费中位数 {money(median_fee)}"]})).mark_text(align="left", dx=5, dy=-5, color=MUTED).encode(x="x:Q", y="y:Q", text="label:N")
    y_label = alt.Chart(pd.DataFrame({"x": [22], "y": [train_rate], "label": [f"训练集 {train_rate:.1%}"]})).mark_text(align="left", dx=5, dy=-6, color=MUTED).encode(x="x:Q", y="y:Q", text="label:N")
    with st.container(border=True):
        st.subheader(":material/bubble_chart: 客群价值与风险分布")
        st.altair_chart(style_chart(points + names + x_rule + y_rule + x_label + y_label), width="stretch", height=430)
    pareto = load_data("06_pareto_exposure")
    segment_data = load_data("02_segment_churn")

    def pareto_diagnostics() -> None:
        view = st.radio("帕累托口径", ["合同 × 在网分段（主口径）", "按单维度查看"], horizontal=True, key="pareto_view")
        dimension = "合同 × 在网分段（主口径）"
        if view == "按单维度查看":
            dimension = st.selectbox("维度", list(segment_data.dimension.unique()), key="pareto_dimension")
        selected_pareto = pareto_view_data(pareto, segment_data, dimension)
        bars = alt.Chart(selected_pareto).mark_bar(color=BLUE).encode(x=alt.X("segment_name:N", sort=alt.SortField("exposure_rank", order="ascending"), title="分群", axis=alt.Axis(labelAngle=-35)), y=alt.Y("churned_mrr:Q", title="月费敞口（USD）", axis=alt.Axis(format="$~s")), tooltip=["segment_name:N", "customers:Q", alt.Tooltip("churned_mrr:Q", format="$,.2f")])
        cum = alt.Chart(selected_pareto).mark_line(point=True, color=ROSE).encode(x=alt.X("segment_name:N", sort=alt.SortField("exposure_rank", order="ascending")), y=alt.Y("cumulative_share:Q", title="累计占比", axis=alt.Axis(format="%")))
        threshold = alt.Chart(pd.DataFrame({"y": [.8]})).mark_rule(color=INDIGO, strokeDash=[5, 4]).encode(y="y:Q")
        threshold_label = alt.Chart(pd.DataFrame({"x": [selected_pareto.segment_name.iloc[-1]], "y": [.8], "label": ["80% 线"]})).mark_text(align="right", dy=-6, color=INDIGO).encode(x=alt.X("x:N", sort=alt.SortField("exposure_rank", order="ascending")), y="y:Q", text="label:N")
        st.altair_chart(style_chart(alt.layer(bars, alt.layer(cum, threshold, threshold_label)).resolve_scale(y="independent")), width="stretch", height=360)
        st.dataframe(selected_pareto[["segment_name", "customers", "churned", "churned_mrr", "cumulative_share"]].rename(columns={"segment_name": "分群", "customers": "客户数", "churned": "流失人数", "churned_mrr": "月费敞口", "cumulative_share": "累计占比"}), hide_index=True, width="stretch")

    pareto_diagnostics()

elif page == "挽留测算":
    page_header("挽留测算", "用留出集命中情况与可调情景参数估算资源收益。", (":orange-badge[分层 8:2 留出集]", ":orange-badge[情景假设，非实测]"))
    capacities = load_data("campaign_capacity")
    scenarios = load_data("campaign_scenarios")

    def campaign_calculator() -> None:
        a, b, c, d = st.columns(4)
        capacity = a.select_slider("触达容量", options=sorted(capacities.capacity.unique()), value=.1, format_func=lambda value: f"{value:.0%}")
        cost = b.select_slider("单次触达成本", options=sorted(scenarios.contact_cost.unique()), value=50, format_func=money)
        success = c.select_slider("成功率假设", options=sorted(scenarios.success_rate.unique()), value=.3, format_func=lambda value: f"{value:.0%}")
        months = d.select_slider("留存月数假设", options=sorted(scenarios.retain_months.unique()), value=12, format_func=lambda value: f"{value} 月")
        selected = capacities.loc[np.isclose(capacities.capacity, capacity)].copy()
        methods = ["分组规则", "在网不超过12个月", "随机选择期望"]
        selected["method"] = pd.Categorical(selected.method, methods, ordered=True)
        selected = selected.sort_values("method")
        rule = selected.loc[selected.method.eq("分组规则")].iloc[0]
        random_hits = float(selected.loc[selected.method.eq("随机选择期望"), "hits"].iloc[0])
        arpu = float(summary["arpu"])
        net = float(rule.hits) * success * arpu * months - float(rule.selected) * cost
        investment = float(rule.selected) * cost
        metric_row([
            ("预计命中人数", f"{rule.hits:,.0f}", "固定留出集", "blue"),
            ("相比随机多命中", f"{rule.hits-random_hits:+,.1f}", "固定留出集", "primary"),
            ("情景净收益", money(net, 0), f"触达成本 {money(investment, 0)}", "red" if net < 0 else "violet"),
            ("情景 ROI", f"{net/investment:.1%}", "净收益 / 触达成本", "red" if net < 0 else "orange"),
        ])
        st.caption(f"预计收益 = 命中数 × 成功率 × ARPU × 留存月数 − 触达人数 × 单次成本。当前组合净收益 {md_money(net)}。毛收益按全体 ARPU（{md_money(arpu)}）保守估值；触达成本、成功率与留存月数均为情景假设。")
        chart_data = selected.copy()
        chart_data["方法"] = chart_data.method.astype(str)
        colors = {"分组规则": BLUE, "在网不超过12个月": ROSE, "随机选择期望": BASELINE}
        bars = alt.Chart(chart_data).mark_bar(size=20, cornerRadiusEnd=4).encode(x=alt.X("hit_rate:Q", title="命中率", axis=alt.Axis(format="%")), y=alt.Y("方法:N", sort=methods, title=None), color=alt.Color("方法:N", scale=alt.Scale(domain=methods, range=[colors[name] for name in methods]), legend=None), tooltip=["方法:N", "selected:Q", "hits:Q", alt.Tooltip("hit_rate:Q", format=".1%")])
        st.subheader(":material/compare: 三策略同容量命中率")
        st.altair_chart(style_chart(bars), width="stretch", height=200)
        grid = campaign_heatmap_data(scenarios, capacity, months, arpu)
        negative = grid["实时净收益"].min() < 0
        scale = alt.Scale(domainMid=0, range=[ROSE, "#FFFDF9", BLUE]) if negative else alt.Scale(scheme="blues")
        heat = alt.Chart(grid).mark_rect(stroke="#E2D9CE", strokeWidth=1).encode(x=alt.X("contact_cost:O", title="单次触达成本（USD）", axis=alt.Axis(labelExpr="'$' + datum.label")), y=alt.Y("success_rate:O", title="成功率假设", axis=alt.Axis(format="%")), color=alt.Color("实时净收益:Q", title="净收益（USD）", scale=scale), tooltip=[alt.Tooltip("contact_cost:Q", format="$,.2f"), alt.Tooltip("success_rate:Q", format=".0%"), alt.Tooltip("实时净收益:Q", format="$,.2f")])
        low, high = grid["实时净收益"].agg(["min", "max"])
        net_value = alt.datum["实时净收益"]
        dark_cell = ((net_value < low * .67) | (net_value > high * .67)) if negative else net_value > low + (high - low) * .60
        labels = alt.Chart(grid).mark_text(fontSize=11).encode(x="contact_cost:O", y="success_rate:O", color=alt.condition(dark_cell, alt.value("white"), alt.value(INK)), text="收益标签:N")
        st.subheader(":material/grid_view: 触达成本 × 成功率情景净收益")
        st.altair_chart(style_chart(heat + labels), width="stretch")
        with st.expander("查看全量情景明细"):
            st.dataframe(scenarios.rename(columns={"capacity": "触达容量", "contact_cost": "触达成本", "success_rate": "成功率", "retain_months": "留存月数", "selected": "触达人数", "expected_retained": "预计留存人数", "expected_value": "预计毛收益", "net_value": "净收益"}), hide_index=True, width="stretch")

    campaign_calculator()

elif page == "实验设计":
    page_header("实验设计", "以当前目标客群的描述性基线规划双比例检验样本量。")
    high_value_rate = float(summary["high_value_high_risk"]["churn_rate"])
    def experiment_planner() -> None:
        mode = st.radio("基线预设", ["高价值高风险实测（52.8%）", "整体（26.5%）", "自定义"], horizontal=True, key="baseline_mode")
        if mode.startswith("高价值"):
            baseline = high_value_rate
        elif mode.startswith("整体"):
            baseline = float(summary["churn_rate"])
        else:
            baseline = st.number_input("自定义基线", min_value=.01, max_value=.99, value=high_value_rate, step=.01, format="%.3f", key="baseline_custom")
        st.caption("默认采用当前高价值高风险象限实测基线（52.8%）；与文档中 56.5% 保守规划值（每组 611 / 1,559 人）相差仅 1–10 人/组，可行性结论一致。")
        mde_column, alpha_column, power_column = st.columns(3)
        mde = mde_column.select_slider("最小可检测效应（百分点）", options=list(range(2, 16)), value=5, key="mde_pp")
        alpha = alpha_column.selectbox("显著性水平 α", [.05, .01], format_func=lambda value: f"{value:.2f}", key="alpha")
        power = power_column.selectbox("检验功效", [.80, .90], format_func=lambda value: f"{value:.2f}", key="power")
        if baseline <= mde / 100:
            st.warning("最小可检测效应必须小于基线流失率，请调低效应或提高基线。")
            return
        each = sample_size_two_proportions(baseline, baseline - mde / 100, alpha, power)
        quadrant_n = int(summary["high_value_high_risk"]["customers"])
        cap = quadrant_n // 2
        feasible = each <= cap
        metric_row([
            ("每组所需样本量", f"{each:,}", f"α={alpha:.2f} · power={power:.2f}", "blue"),
            ("总样本量", f"{each*2:,}", f"MDE {mde} 个百分点", "violet"),
            ("象限每组可用上限", f"{cap:,}", f"共 {quadrant_n:,} 人", "orange"),
            ("可行性", "可行" if feasible else "不足", f"每组{'余量' if feasible else '缺口'} {abs(cap-each):,} 人", "primary" if feasible else "red"),
        ])
        effects = [effect for effect in range(2, 16) if effect / 100 < baseline]
        curve = pd.DataFrame({"MDE（百分点）": effects, "每组所需样本量": [sample_size_two_proportions(baseline, baseline - value / 100, alpha, power) for value in effects]})
        line = alt.Chart(curve).mark_line(point=True, color=BLUE, strokeWidth=3).encode(x=alt.X("MDE（百分点）:Q", title="最小可检测效应（百分点）"), y=alt.Y("每组所需样本量:Q", title="每组所需样本量"), tooltip=["MDE（百分点）:Q", "每组所需样本量:Q"])
        limit = alt.Chart(pd.DataFrame({"n": [cap]})).mark_rule(color=ROSE, strokeDash=[6, 4]).encode(y="n:Q")
        label = alt.Chart(pd.DataFrame({"MDE（百分点）": [max(effects)], "每组所需样本量": [cap]})).mark_text(align="right", dy=-8, color=ROSE).encode(x="MDE（百分点）:Q", y="每组所需样本量:Q", text=alt.value(f"象限上限 {cap:,}"))
        st.subheader(":material/show_chart: MDE 与样本量关系")
        st.altair_chart(style_chart(line + limit + label), width="stretch", height=400)

    experiment_planner()

elif page == "AI 流失诊断":
    settings = load_settings()
    evidence = diagnosis_evidence(summary)
    status = ":blue-badge[在线配置已就绪]" if settings.enabled else ":violet-badge[离线模式]"
    page_header(
        "AI 流失诊断",
        "从看板汇总指标解读高风险客群、流失月费敞口、挽留情景和实验可行性。",
        (status, ":blue-badge[脱敏汇总]", ":orange-badge[横截面快照]"),
    )
    with st.expander("查看发送给 AI 的脱敏分析摘要"):
        preview = [{"主题": topic, "脱敏汇总": fact} for topic, facts in evidence.items() for fact in facts]
        st.dataframe(preview, hide_index=True, width="stretch")
        st.caption("在线模式点击生成后会发送当前问题及上方汇总，请勿在问题中填写个人信息或密钥。")
    st.session_state.setdefault("diagnosis_question", QUESTIONS[0])

    def ai_diagnosis() -> None:
        def select_preset(question: str) -> None:
            st.session_state["diagnosis_question"] = question

        selected_question = st.session_state["diagnosis_question"]
        for index in range(0, len(QUESTIONS), 2):
            for column, question in zip(st.columns(2), QUESTIONS[index:index + 2]):
                column.button(
                    question,
                    type="primary" if question == selected_question else "secondary",
                    width="stretch",
                    key=f"diagnosis_preset_{index}_{question}",
                    on_click=select_preset,
                    args=(question,),
                )
        st.caption(f"当前已选问题：{selected_question}")
        question = st.text_input("自定义提问", key="diagnosis_question", max_chars=300).strip()
        if st.button("生成 AI 诊断", type="primary", disabled=not question, key="generate_ai_diagnosis"):
            with st.spinner("正在生成精炼流失诊断...", show_time=True):
                st.session_state["diagnosis_answer"] = (question, diagnose(question, evidence, settings))
        previous_question, answer = st.session_state.get("diagnosis_answer", ("", None))
        if answer is not None and previous_question == question:
            if answer.status == "在线诊断":
                answer_source = f"在线模型生成 · {settings.model}"
            else:
                answer_source = "本地离线摘要"
            paragraphs = "".join(f"<p>{escape(part)}</p>" for part in answer.text.split("\n\n"))
            st.html(f'<section class="diagnosis-answer"><h2>{escape(answer_source)}</h2>{paragraphs}</section>')

    ai_diagnosis()
