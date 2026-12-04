from __future__ import annotations

import json
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from telco_da.segments import DIMENSIONS, aggregate_cube
from telco_da.stats import sample_size_two_proportions

OUT = Path(__file__).resolve().parent / "outputs"
PAGES = ["总览", "分群诊断", "交叉与曲线", "价值风险矩阵", "挽留测算", "实验设计"]
st.set_page_config(page_title="电信客户留存分析", page_icon=":material/insights:", layout="wide")


@st.cache_data(show_spinner=False)
def load_summary() -> dict:
    return json.loads((OUT / "summary.json").read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def load_data(name: str) -> pd.DataFrame:
    return pd.read_csv(OUT / f"{name}.csv")


def style_chart(chart: alt.TopLevelMixin) -> alt.TopLevelMixin:
    return (chart.configure(background="transparent", font="Arial, Microsoft YaHei, sans-serif")
            .configure_view(strokeOpacity=0)
            .configure_axis(labelColor="#58615f", titleColor="#263238", gridColor="#e9e3da", domainColor="#ded6cb")
            .configure_legend(titleColor="#263238", labelColor="#58615f", orient="top")
            .configure_title(color="#263238", anchor="start", fontSize=15, fontWeight=600))


def page_header(kicker: str, title: str, takeaway: str, badges: tuple[str, ...] = ()) -> None:
    st.badge(kicker, color="green")
    st.title(title)
    with st.container(border=True):
        st.markdown(f"**核心结论**　{takeaway}")
        st.markdown("　".join(badges or (":orange-badge[横截面快照]",)))


def money(value: float) -> str:
    return f"¥{value:,.2f}"


def localize_segment(value: object) -> str:
    labels = {"Month-to-month":"月付", "One year":"一年", "Two year":"两年", "Fiber optic":"光纤", "DSL":"DSL", "Electronic check":"电子支票", "Mailed check":"邮寄支票", "Bank transfer (automatic)":"银行转账（自动）", "Credit card (automatic)":"信用卡（自动）", "Yes":"是", "No":"否"}
    return labels.get(str(value), str(value))


def metric_row(items: list[tuple[str, str, str, str] | tuple[str, str, str, str, str]]) -> None:
    with st.container(horizontal=True, gap="small"):
        for item in items:
            label, value, note, color = item[:4]
            arrow = item[4] if len(item) == 5 else "off"
            st.metric(label, value, delta=note, delta_color=color, delta_arrow=arrow, border=True)


def overview_metrics(summary: dict) -> list[tuple[str, str, str, str, str]]:
    k = summary["kpi"]
    return [("客户数", f"{summary['dataset']['customers']:,}", "横截面客户样本", "primary", "off"),
            ("流失率", f"{k['churn_rate']:.1%}", "横截面比例", "orange", "off"),
            ("平均月费 ARPU", money(k["arpu"]), "每位客户月均", "blue", "off"),
            ("流失月费敞口占比", f"{k['churned_mrr_share']:.1%}", "流失客户月费 / 总月费", "red", "off")]


if not OUT.exists() or not (OUT / "summary.json").exists():
    st.info("请先运行 `python run_analysis.py` 生成 outputs/ 分析结果。")
    st.stop()
summary = load_summary()
with st.sidebar:
    st.markdown(":material/insights: **留存分析**")
    st.caption("TELCO · CUSTOMER ANALYTICS")
    with st.container(border=True):
        st.markdown("**数据快照**")
        st.markdown(f"样本　**{summary['dataset']['customers']:,}**")
        st.caption("分析口径：横截面客户快照")
        st.badge("Wilson 95% CI", color="green")
    page = st.radio("页面导航", PAGES, key="page_navigation")
st.markdown("""<style>#MainMenu{visibility:hidden}.stApp{font-variant-numeric:tabular-nums}.block-container{padding-top:3.4rem;padding-bottom:3rem;max-width:1440px}[data-testid="stAppDeployButton"]{display:none}.stAppDeployButton{display:none}.brand{font-weight:750;font-size:1.28rem;color:#176b63;padding:.35rem 0}[data-testid="stMetric"]{min-height:118px}</style>""", unsafe_allow_html=True)

if page == "总览":
    page_header("OVERVIEW / 总览", "客户流失总览", "合同类型与流失关联最强；数据描述关联，不代表干预因果。", (":green-badge[Holm 校正]", ":orange-badge[横截面快照]"))
    metric_row(overview_metrics(summary))
    left, right = st.columns([1.05, 1], gap="large")
    with left, st.container(border=True):
        st.subheader(":material/analytics: 关联强度排行")
        assoc = load_data("dimension_tests").copy()
        assoc["label"] = assoc.cramers_v.map(lambda x: f"{x:.3f}")
        bars = alt.Chart(assoc).mark_bar(cornerRadiusEnd=4, color="#176b63").encode(
            x=alt.X("cramers_v:Q", title="Cramér's V", scale=alt.Scale(domain=[0, max(.45, assoc.cramers_v.max()*1.18)])),
            y=alt.Y("dimension:N", title="分析维度", sort="-x"), tooltip=[alt.Tooltip("dimension:N", title="维度"), alt.Tooltip("cramers_v:Q", title="Cramér's V", format=".3f"), alt.Tooltip("p_holm:Q", title="Holm 校正 p", format=".2e")])
        text = alt.Chart(assoc).mark_text(align="left", dx=5, color="#263238").encode(x="cramers_v:Q", y=alt.Y("dimension:N",sort="-x"), text="label:N")
        st.altair_chart(style_chart(bars+text), width="stretch")
        st.caption("Cramér's V 描述关联强度；显著性提示为 Holm 多重比较校正 p 值。")
    with right, st.container(border=True):
        st.subheader(":material/flag: 高风险分群速览")
        top=load_data("segment_churn").query("customers >= 30").sort_values(["lift","churned_mrr"],ascending=False).head(6)
        display=top[["dimension","segment","customers","churn_rate","lift"]].copy()
        display["segment"]=display.apply(lambda r:f"{r.dimension} · {localize_segment(r.segment)}",axis=1)
        display=display.rename(columns={"segment":"高风险分群","customers":"客户数","churn_rate":"流失率","lift":"相对整体倍数"}).drop(columns="dimension")
        st.dataframe(display,hide_index=True,width="stretch",column_config={"客户数":st.column_config.NumberColumn(format="%d"),"流失率":st.column_config.NumberColumn(format="percent"),"相对整体倍数":st.column_config.NumberColumn(format="%.2f×")})
        st.subheader(":material/payments: 月费中位数差异")
        mw=summary["monthly_charges_test"]
        m1,m2,m3=st.columns(3)
        m1.metric("流失月费中位数",money(mw["churned_median"]))
        m2.metric("未流失月费中位数",money(mw["retained_median"]))
        m3.metric("检验 p 值",f"{mw['p_value']:.1e}")
        st.caption(f"U = {mw['u_statistic']:,.0f}；双侧 Mann–Whitney U 检验。")
        with st.expander(":material/fact_check: 多变量 Odds Ratio 交叉印证"):
            drivers=load_data("driver_odds_ratios").assign(abs_coefficient=lambda data:data.standardized_coefficient.abs()).nlargest(12,"abs_coefficient").sort_values("odds_ratio").drop(columns="abs_coefficient").copy()
            chart=alt.Chart(drivers).mark_bar().encode(x=alt.X("odds_ratio:Q",title="Odds Ratio",scale=alt.Scale(zero=False)),y=alt.Y("feature:N",title=None,sort="-x"),color=alt.condition(alt.datum.odds_ratio>=1,alt.value("#bf754e"),alt.value("#176b63")),tooltip=["feature:N",alt.Tooltip("standardized_coefficient:Q",title="标准化系数",format=".3f"),alt.Tooltip("odds_ratio:Q",title="Odds Ratio",format=".3f")])
            baseline=alt.Chart(pd.DataFrame({"or":[1.0]})).mark_rule(color="#263238",strokeDash=[5,4]).encode(x="or:Q")
            st.altair_chart(style_chart(chart+baseline),width="stretch")
            st.caption("单模型相关性交叉印证，不解释为因果效应；OR > 1 与流失正相关，OR < 1 与流失负相关。")
        with st.expander(":material/fact_check: 数据质量审计"):

            st.dataframe(load_data("data_quality"),hide_index=True,width="stretch")
            st.caption(f"TotalCharges 空字符串填 0 记录：{summary['dataset']['totalcharges_blank_filled']} 行；该填充值不是观测月费。")

elif page == "分群诊断":
    page_header("SEGMENT DIAGNOSTICS / 分群诊断", "分群诊断", "合同、网络与在网筛选作用于同一预聚合立方体，按当前范围现场重算分组指标。", (":green-badge[Wilson 95% CI]", ":orange-badge[横截面快照]"))
    cube=load_data("segment_cube")
    with st.sidebar:
        st.markdown("**分群筛选**")
        contract=st.selectbox("合同类型",["全部",*sorted(cube.Contract.dropna().astype(str).unique())],key="segment_contract")
        network=st.selectbox("网络类型",["全部",*sorted(cube.network_type.dropna().astype(str).unique())],key="segment_network")
        tenure=st.selectbox("在网分段",["全部",*sorted(cube.tenure_segment.dropna().astype(str).unique())],key="segment_tenure")
    dimension=st.selectbox("分析维度",list(DIMENSIONS),key="segment_dimension")
    view,hidden,total=aggregate_cube(cube,DIMENSIONS[dimension],{"Contract":contract,"network_type":network,"tenure_segment":tenure})
    rate=total["churn_rate"]
    metric_row([("筛选客户数",f"{total['customers']:,}","当前范围","primary","off"),("筛选流失率",f"{rate:.1%}","当前范围","red" if rate > float(summary["kpi"]["churn_rate"]) else "green","off"),("流失月费敞口",money(total["churned_mrr"]),"流失客户月费合计","orange","off"),("可见分组",f"{len(view):,}",f"隐藏小样本 {hidden} 组","blue","off")])
    if view.empty:
        st.warning("当前筛选范围没有客户数不少于 30 的分组。")
    else:
        left,right=st.columns([1.4,1],gap="large")
        with left,st.container(border=True):
            st.subheader(":material/bar_chart: 分组流失率与区间")
            view["segment_label"]=view.segment.map(localize_segment)
            if dimension == "网络类型":
                view["segment_label"]=view["segment_label"].replace({"否":"无网络"})
            view["风险"]=np.where(view.churn_rate.ge(float(summary["kpi"]["churn_rate"])),"高于整体","不高于整体")
            bars=alt.Chart(view).mark_bar(cornerRadiusEnd=3).encode(x=alt.X("churn_rate:Q",title="流失率",axis=alt.Axis(format="%")),y=alt.Y("segment_label:N",title=dimension,sort="-x"),color=alt.Color("风险:N",scale=alt.Scale(domain=["高于整体","不高于整体"],range=["#bf754e","#176b63"]),legend=alt.Legend(title="风险参照")),tooltip=[alt.Tooltip("segment_label:N",title="分组"),alt.Tooltip("customers:Q",title="客户数",format=","),alt.Tooltip("churned:Q",title="流失客户",format=","),alt.Tooltip("churn_rate:Q",title="流失率",format=".1%"),alt.Tooltip("wilson_low:Q",title="Wilson 下限",format=".1%"),alt.Tooltip("wilson_high:Q",title="Wilson 上限",format=".1%"),alt.Tooltip("lift:Q",title="相对整体倍数",format=".2f")])
            err=alt.Chart(view).mark_errorbar(color="#263238",ticks=True).encode(y=alt.Y("segment_label:N",sort="-x"),x=alt.X("wilson_low:Q",title="流失率"),x2=alt.X2("wilson_high:Q"))
            ref=alt.Chart(pd.DataFrame({"rate":[float(summary["kpi"]["churn_rate"])]})).mark_rule(color="#2465ad",strokeDash=[5,4]).encode(x="rate:Q")
            st.altair_chart(style_chart(bars+err+ref),width="stretch",height=280)
        with right,st.container(border=True):
            st.subheader(":material/payments: 流失月费敞口")
            exposure=alt.Chart(view).mark_bar(cornerRadiusEnd=3,color="#bf754e").encode(x=alt.X("churned_mrr:Q",title="流失月费敞口",axis=alt.Axis(format="~s",labelExpr="'¥' + format(datum.value, '~s')")),y=alt.Y("segment_label:N",title=None,sort="-x"),tooltip=[alt.Tooltip("segment_label:N",title="分组"),alt.Tooltip("churned_mrr:Q",title="敞口（¥）",format=",.2f"),alt.Tooltip("exposure_share:Q",title="筛选内敞口占比",format=".1%")])
            st.altair_chart(style_chart(exposure),width="stretch",height=280)
        table=view.copy()
        table["segment_label"]=table.segment.map(localize_segment)
        if dimension == "网络类型":
            table["segment_label"]=table["segment_label"].replace({"否":"无网络"})
        table=table.drop(columns=["segment","风险"],errors="ignore").rename(columns={"segment_label":"分组","customers":"客户数","churned":"流失人数","churn_rate":"流失率","wilson_low":"区间下限","wilson_high":"区间上限","lift":"相对筛选整体倍数","exposure_share":"敞口占比","churned_mrr":"流失月费敞口"})
        st.dataframe(table,hide_index=True,width="stretch",column_config={"客户数":st.column_config.NumberColumn(format="%d"),"流失人数":st.column_config.NumberColumn(format="%d"),"流失率":st.column_config.ProgressColumn(format="percent",min_value=0,max_value=1),"区间下限":st.column_config.NumberColumn(format="percent"),"区间上限":st.column_config.NumberColumn(format="percent"),"相对整体倍数":st.column_config.NumberColumn(format="%.2f×"),"敞口占比":st.column_config.NumberColumn(format="percent"),"流失月费敞口":st.column_config.NumberColumn(format="¥%.2f")})

elif page == "交叉与曲线":
    page_header("CROSS-SEGMENT / 交叉与曲线", "交叉结构与在网曲线", "合同与在网时长分段的流失水平不同；在网曲线是横截面观察，不是同期群留存。", (":orange-badge[横截面快照]",))
    cross=load_data("cross_contract_tenure").copy()
    cross["合同展示"]=cross.Contract.map(localize_segment)
    cross["格内标签"]=cross.apply(lambda r:f"{r.churn_rate:.1%}\nN={int(r.customers):,}{'*' if r.customers < 30 else ''}",axis=1)
    base=alt.Chart(cross).encode(x=alt.X("tenure_segment:N",title="在网时长分段",sort=["0-6","7-12","13-24","25-48","49+"]),y=alt.Y("合同展示:N",title="合同类型",sort=["月付","一年","两年"]))
    heat=base.mark_rect(cornerRadius=3).encode(color=alt.Color("churn_rate:Q",title="流失率",scale=alt.Scale(scheme="tealblues")),tooltip=[alt.Tooltip("合同展示:N",title="合同类型"),alt.Tooltip("tenure_segment:N",title="在网分段"),alt.Tooltip("customers:Q",title="客户数"),alt.Tooltip("churn_rate:Q",title="流失率",format=".1%")])
    labels=base.mark_text(fontSize=12).encode(color=alt.condition(alt.datum.churn_rate >= cross.churn_rate.median(), alt.value("white"), alt.value("#263238")),text="格内标签:N")
    with st.container(border=True):
        st.subheader(":material/grid_on: 合同 × 在网分段")
        st.altair_chart(style_chart(heat+labels),width="stretch")
        st.caption("* 表示样本量不足 30 的格子，不作稳健分群结论。")
    service=load_data("service_bundle").groupby("service_count",as_index=False).agg(customers=("customers","sum"),churned=("churned","sum"))
    service["churn_rate"]=service.churned/service.customers
    view_type=st.radio("伴随分析",["增值服务数趋势","网络类型 × 技术支持"],horizontal=True,key="cross_view")
    with st.container(border=True):
        if view_type == "增值服务数趋势":
            st.subheader(":material/trending_up: 增值服务数量与流失率")
            chart=alt.Chart(service).mark_line(point=True,strokeWidth=3,color="#176b63").encode(x=alt.X("service_count:Q",title="增值服务数量",axis=alt.Axis(tickMinStep=1)),y=alt.Y("churn_rate:Q",title="流失率",axis=alt.Axis(format="%")),tooltip=["service_count:Q","customers:Q","churned:Q",alt.Tooltip("churn_rate:Q",format=".1%")])
        else:
            tech=load_data("network_tech").copy()
            tech["network_display"]=tech.network_type.map(localize_segment).replace({"否":"无网络"})
            tech["support_display"]=tech.TechSupport.map(localize_segment)
            chart=alt.Chart(tech).mark_bar().encode(x=alt.X("network_display:N",title="网络类型"),y=alt.Y("churn_rate:Q",title="流失率",axis=alt.Axis(format="%")),color=alt.Color("support_display:N",title="技术支持"),xOffset="support_display:N",tooltip=[alt.Tooltip("network_display:N",title="网络类型"),alt.Tooltip("support_display:N",title="技术支持"),"customers:Q",alt.Tooltip("churn_rate:Q",format=".1%")])
            st.subheader(":material/compare_arrows: 网络类型 × 技术支持")
            st.caption("由 network_type 与 TechSupport 联合聚合，未通过边际指标拼接推测交叉值。")
        st.altair_chart(style_chart(chart),width="stretch")
    curve=load_data("tenure_curve").sort_values(["Contract","tenure"]).copy()
    curve["合同展示"]=curve.Contract.map(localize_segment)
    mode=st.radio("在网曲线",["原始点","3月滑动均值"],horizontal=True,key="tenure_curve_mode")
    if mode == "3月滑动均值":
        curve["churn_rate"]=curve.groupby("Contract",observed=True).churn_rate.transform(lambda x:x.rolling(3,min_periods=1,center=True).mean())
    line=alt.Chart(curve).mark_line(point=mode=="原始点",strokeWidth=2.5).encode(x=alt.X("tenure:Q",title="在网月数",axis=alt.Axis(tickMinStep=6)),y=alt.Y("churn_rate:Q",title="流失率",axis=alt.Axis(format="%")),color=alt.Color("合同展示:N",title="合同类型"),tooltip=[alt.Tooltip("合同展示:N",title="合同类型"),alt.Tooltip("tenure:Q",title="在网月数"),alt.Tooltip("customers:Q",title="客户数"),alt.Tooltip("churn_rate:Q",title="流失率",format=".1%")])
    st.altair_chart(style_chart(line),width="stretch")
    st.caption("横截面曲线按当前客户在网月数分组，不能解释为同一批客户随时间的留存变化。")

elif page == "价值风险矩阵":
    page_header("VALUE & RISK / 价值风险", "价值与风险矩阵", "高价值、高风险象限用于定位优先分析群体；价值按月费中位数分层，风险按分群流失率判断。", (":orange-badge[横截面快照]",))
    matrix=load_data("value_risk_matrix")
    quadrants=[("高价值高风险","red"),("高价值低风险","blue"),("低价值高风险","orange"),("低价值低风险","green")]
    rows={r.quadrant:r for r in matrix.itertuples()}
    for col,(name,color) in zip(st.columns(4),quadrants):
        row=rows.get(name)
        col.metric(name,f"{row.customers:,} 人" if row else "0 人",delta=f"流失率{row.churn_rate:.1%} · 敞口 ¥{row.churned_mrr / 1000:.1f}k" if row else "流失率0% · 敞口 ¥0.0k",delta_color=color,delta_arrow="off",border=True)
    with st.container(border=True):
        st.subheader(":material/bubble_chart: 象限客户分布")
        midx=float(summary["kpi"]["monthly_fee_median"]); midy=float(summary["kpi"]["churn_rate"])
        points=alt.Chart(matrix).mark_circle(opacity=.8,stroke="#fffdf9",strokeWidth=2).encode(x=alt.X("avg_monthly_charge:Q",title="分群平均月费",scale=alt.Scale(zero=False,padding=10)),y=alt.Y("churn_rate:Q",title="分群流失率",axis=alt.Axis(format="%")),size=alt.Size("churned_mrr:Q",title="流失月费敞口",scale=alt.Scale(range=[250,1500])),color=alt.Color("quadrant:N",title="象限",scale=alt.Scale(range=["#176b63","#2465ad","#bf754e","#3f7456"])),tooltip=[alt.Tooltip("quadrant:N",title="象限"),alt.Tooltip("customers:Q",title="客户数"),alt.Tooltip("churned:Q",title="流失人数"),alt.Tooltip("avg_monthly_charge:Q",title="分群平均月费（¥）",format=",.2f"),alt.Tooltip("churn_rate:Q",title="流失率",format=".1%"),alt.Tooltip("churned_mrr:Q",title="月费敞口（¥）",format=",.2f")])
        names=alt.Chart(matrix).mark_text(dx=8,dy=alt.ExprRef(expr="datum.churn_rate > 0.5 ? -26 : 26"),fontSize=11,color="#263238").encode(x="avg_monthly_charge:Q",y="churn_rate:Q",text="quadrant:N")
        xr=alt.Chart(pd.DataFrame({"x":[midx]})).mark_rule(strokeDash=[5,4],color="#8b918d").encode(x="x:Q")
        yr=alt.Chart(pd.DataFrame({"y":[midy]})).mark_rule(strokeDash=[5,4],color="#8b918d").encode(y="y:Q")
        st.altair_chart(style_chart(points+names+xr+yr),width="stretch")
        st.caption(f"参考线：月费中位数 {money(midx)} 与整体流失率 {midy:.1%}；气泡面积对应流失月费敞口。")
    pareto_dim=st.selectbox("帕累托分析维度",list(DIMENSIONS),key="pareto_dimension")
    seg=load_data("segment_churn").query("dimension == @pareto_dim and customers >= 30").sort_values("churned_mrr",ascending=False).head(20).copy()
    seg["segment_label"]=seg.segment.map(localize_segment)
    if pareto_dim == "网络类型":
        seg["segment_label"]=seg["segment_label"].replace({"否":"无网络"})
    seg["累计敞口占比"]=seg.churned_mrr.cumsum()/seg.churned_mrr.sum()
    with st.container(border=True):
        st.subheader(":material/stacked_bar_chart: 分组月费敞口帕累托")
        bars=alt.Chart(seg).mark_bar(color="#176b63").encode(x=alt.X("segment_label:N",title="分组",sort="-y",axis=alt.Axis(labelAngle=-35)),y=alt.Y("churned_mrr:Q",title="流失月费敞口",axis=alt.Axis(format="~s",labelExpr="'¥' + format(datum.value, '~s')")),tooltip=[alt.Tooltip("segment_label:N",title="分组"),alt.Tooltip("customers:Q",title="客户数"),alt.Tooltip("churned_mrr:Q",title="月费敞口（¥）",format=",.2f")])
        cum=alt.Chart(seg).mark_line(point=True,color="#bf754e",strokeWidth=2).encode(x=alt.X("segment_label:N",sort="-y"),y=alt.Y("累计敞口占比:Q",title="累计敞口占比",axis=alt.Axis(format="%",orient="right"),scale=alt.Scale(domain=[0,1])),tooltip=[alt.Tooltip("segment_label:N",title="分组"),alt.Tooltip("累计敞口占比:Q",format=".1%",title="累计敞口占比")])
        threshold=alt.Chart(pd.DataFrame({"threshold":[.8]})).mark_rule(color="#2465ad",strokeDash=[5,4]).encode(y="threshold:Q")
        st.altair_chart(style_chart(alt.layer(bars,cum,threshold).resolve_scale(y="independent")),width="stretch")
    tab=seg[["segment_label","customers","churned","churn_rate","wilson_low","wilson_high","lift","churned_mrr","累计敞口占比"]].rename(columns={"segment_label":"分组","customers":"客户数","churned":"流失人数","churn_rate":"流失率","wilson_low":"区间下限","wilson_high":"区间上限","lift":"相对整体倍数","churned_mrr":"流失月费敞口"})
    st.dataframe(tab,hide_index=True,width="stretch",column_config={"客户数":st.column_config.NumberColumn(format="%d"),"流失人数":st.column_config.NumberColumn(format="%d"),"流失率":st.column_config.NumberColumn(format="percent"),"区间下限":st.column_config.NumberColumn(format="percent"),"区间上限":st.column_config.NumberColumn(format="percent"),"相对整体倍数":st.column_config.NumberColumn(format="%.2f×"),"流失月费敞口":st.column_config.NumberColumn(format="¥%.2f"),"累计敞口占比":st.column_config.ProgressColumn(format="percent",min_value=0,max_value=1)})

elif page == "挽留测算":
    page_header("RETENTION SCENARIOS / 挽留测算", "挽留资源情景测算", "名额、成本、成功率与留存月数改变时，按固定 holdout 命中数与 ARPU 计算情景收益；不是实测。", (":orange-badge[情景假设 / 假设值，非实测]",))
    capacity_data=load_data("campaign_capacity"); scenario_data=load_data("campaign_scenarios")
    caps=sorted(capacity_data.capacity.unique()); costs=sorted(scenario_data.contact_cost.unique()); successes=sorted(scenario_data.success_rate.unique())
    a,b,c=st.columns(3)
    with a: capacity=st.select_slider("触达名额比例",options=caps,value=.1,format_func=lambda x:f"{x:.0%}")
    with b: cost=st.select_slider("单次触达成本",options=costs,value=50,format_func=money)
    with c: success=st.select_slider("挽留成功率（假设）",options=successes,value=.3,format_func=lambda x:f"{x:.0%}")
    months=st.slider("留存月数（假设）",3,24,12,key="retention_months")
    methods=["规则分组打分","经验规则：在网不超过12个月","随机选择期望"]
    cap=capacity_data.loc[np.isclose(capacity_data.capacity,capacity)].set_index("method").reindex(methods).reset_index()
    cap["strategy_label"]=cap.method.replace({"经验规则：在网不超过12个月":"经验规则（≤12月）"})
    selected=int(cap.selected.iloc[0]); rule_hits=float(cap.loc[cap.method.eq(methods[0]),"hits"].iloc[0]); random_hits=float(cap.loc[cap.method.eq(methods[2]),"hits"].iloc[0])
    cases=scenario_data.loc[np.isclose(scenario_data.capacity,capacity)&scenario_data.contact_cost.eq(cost)&np.isclose(scenario_data.success_rate,success)]
    if cases.empty: st.error("outputs/campaign_scenarios.csv 缺少所选组合。"); st.stop()
    case=cases.iloc[0]; arpu=float(summary["kpi"]["arpu"]); expected=rule_hits*success; revenue=expected*arpu*months; investment=selected*cost; net=revenue-investment; roi=net/investment if investment else float("nan")
    metric_row([("预计命中人数",f"{rule_hits:,.0f}" if rule_hits.is_integer() else f"{rule_hits:,.1f}","固定 holdout 命中数","primary","off"),("相比随机多命中",f"{rule_hits-random_hits:+,.1f}","基于 holdout 命中数","green","up"),("情景净收益",money(net),f"触达成本 {money(investment)}","green" if net >= 0 else "red","off"),("情景 ROI",f"{roi:.1%}","净收益 / 触达成本","blue" if net >= 0 else "red","off")])
    st.caption(f"预计成功挽留 {expected:.1f} 人（命中 {rule_hits:.0f} × 成功率 {success:.0%}）× ARPU {money(arpu)} × 留存 {months} 月 − 成本 {money(investment)}；12 个月基准情景净收益 {money(float(case.net_value))}。")
    with st.container(border=True):
        st.subheader(":material/compare: 三策略同容量命中率与 Wilson 区间")
        bars=alt.Chart(cap).mark_bar(cornerRadiusEnd=4).encode(x=alt.X("hit_rate:Q",title="命中流失比例",axis=alt.Axis(format="%")),y=alt.Y("strategy_label:N",title="触达策略",sort="-x",axis=alt.Axis(labelLimit=240)),color=alt.Color("method:N",legend=None,scale=alt.Scale(range=["#176b63","#bf754e","#596560"])),tooltip=["method:N","selected:Q","hits:Q",alt.Tooltip("hit_rate:Q",format=".1%"),alt.Tooltip("wilson_low:Q",format=".1%"),alt.Tooltip("wilson_high:Q",format=".1%")])
        err=alt.Chart(cap.dropna(subset=["wilson_low","wilson_high"])).mark_errorbar(color="#263238").encode(y=alt.Y("strategy_label:N",sort="-x",axis=alt.Axis(labelLimit=240)),x=alt.X("wilson_low:Q",title="命中流失比例"),x2=alt.X2("wilson_high:Q"))
        st.altair_chart(style_chart(bars+err),width="stretch")
    grid=scenario_data.loc[np.isclose(scenario_data.capacity,capacity)].copy(); grid["实时净收益"]=grid.expected_retained*arpu*months-grid.selected*grid.contact_cost; grid["净收益标签"]=grid["实时净收益"].map(money)
    with st.container(border=True):
        st.subheader(":material/grid_view: 触达成本 × 成功率情景净收益")
        heat=alt.Chart(grid).mark_rect(stroke="#fffdf9",strokeWidth=2).encode(x=alt.X("contact_cost:O",title="单次触达成本",axis=alt.Axis(labelExpr="'¥' + datum.label")),y=alt.Y("success_rate:O",title="成功率假设",axis=alt.Axis(format="%")),color=alt.Color("实时净收益:Q",title="净收益",scale=alt.Scale(scheme="tealblues")),tooltip=[alt.Tooltip("contact_cost:Q",title="触达成本（¥）",format=",.0f"),alt.Tooltip("success_rate:Q",title="成功率",format=".0%"),alt.Tooltip("实时净收益:Q",title="净收益（¥）",format=",.2f")])
        labels=alt.Chart(grid).mark_text(fontSize=11).encode(x="contact_cost:O",y="success_rate:O",color=alt.condition(alt.datum['实时净收益'] >= grid['实时净收益'].median(), alt.value("white"), alt.value("#263238")),text="净收益标签:N")
        st.altair_chart(style_chart(heat+labels),width="stretch")
    st.caption("规则与经验策略的命中率来自固定 holdout；随机策略为数学期望，其区间按同容量样本量作 Wilson 近似。触达成本、成功率和留存月数均为情景假设/假设值，非实测。")

elif page == "实验设计":
    page_header("EXPERIMENT DESIGN / 实验设计", "A/B 实验样本量设计", "按双侧两比例近似检验实时估算样本量，并与高价值高风险象限可用客户上限比较。", (":green-badge[双侧两比例检验]", ":orange-badge[横截面样本上限]"))
    mode=st.radio("基线流失率预设",["高价值高风险象限（56.5%）","整体（26.5%）","自定义"],horizontal=True,key="baseline_mode")
    if mode.startswith("高价值"):
        baseline=.565
        st.caption(f"默认情景基线 56.5%；输出数据中的该象限实测描述值为 {summary['high_value_high_risk']['churn_rate']:.1%}。")
    elif mode.startswith("整体"):
        baseline=float(summary["kpi"]["churn_rate"])
    else:
        baseline=st.number_input("自定义基线流失率",min_value=.01,max_value=.99,value=float(summary["high_value_high_risk"]["churn_rate"]),step=.01,format="%.3f",key="baseline_custom")
    mde=st.select_slider("最小可检测效应（百分点）",options=[3,5,8,10],value=5,key="mde_pp")
    alpha=st.selectbox("显著性水平 α",[.05,.01],format_func=lambda x:f"{x:.2f}",key="alpha")
    power=st.selectbox("统计功效 power",[.80,.90],format_func=lambda x:f"{x:.2f}",key="power")
    p2=baseline-mde/100
    if p2<=0 or p2>=1: st.error("基线与效应组合超出比例范围，请调整参数。"); st.stop()
    each=sample_size_two_proportions(baseline,p2,alpha,power)
    quadrant_n=int(summary["high_value_high_risk"]["customers"]); cap=quadrant_n//2; gap=each-cap; feasible=gap<=0
    badge=f":green-badge[可行：每组余量 {abs(gap):,} 人]" if feasible else f":orange-badge[不足：每组缺口 {gap:,} 人]"
    metric_row([("每组所需样本量",f"{each:,}",f"α={alpha:.2f} · power={power:.2f}","blue","off"),("总样本量",f"{each*2:,}",f"MDE {mde} 个百分点","primary","off"),("象限每组可用上限",f"{cap:,}",f"共 {quadrant_n:,} 人，1:1 分组","blue","off"),("可行性","可行" if feasible else "不足",f"每组{'余量' if feasible else '缺口'} {abs(gap):,} 人","green" if feasible else "orange","off")])
    st.markdown(badge)
    st.caption(f"基线 {baseline:.1%} → 实验组 {p2:.1%}；双侧两比例正态近似，未应用有限总体修正。")
    effects=np.arange(2,16); curve=pd.DataFrame({"MDE（百分点）":effects,"每组所需样本量":[sample_size_two_proportions(baseline,baseline-e/100,alpha,power) for e in effects]})
    with st.container(border=True):
        st.subheader(":material/show_chart: MDE 与样本量关系")
        line=alt.Chart(curve).mark_line(point=True,color="#176b63",strokeWidth=3).encode(x=alt.X("MDE（百分点）:Q",title="最小可检测效应（百分点）"),y=alt.Y("每组所需样本量:Q",title="每组所需样本量"),tooltip=["MDE（百分点）:Q","每组所需样本量:Q"])
        limit=alt.Chart(pd.DataFrame({"n":[cap]})).mark_rule(color="#bf754e",strokeDash=[6,4]).encode(y="n:Q")
        label=alt.Chart(pd.DataFrame({"MDE（百分点）":[15],"每组所需样本量":[cap]})).mark_text(align="right",dy=-8,color="#bf754e").encode(x="MDE（百分点）:Q",y="每组所需样本量:Q",text=alt.value(f"象限上限 {cap:,}"))
        st.altair_chart(style_chart(line+limit+label),width="stretch")
    st.caption("实验设计为规划估算，不是实验结果。随机化应以客户为单位，并预先确定主要指标与停止规则。")
