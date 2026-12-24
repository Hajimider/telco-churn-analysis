from __future__ import annotations

import json
from html import escape
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from telco_da.ai_assistant import QUESTIONS, diagnose, load_settings
from telco_da.campaign import EXPECTED_MRR, EXPERIENCE, LOGIT, METHODS, RANDOM, RULE
from telco_da.config import DEFAULT_RETAIN_MONTHS, RETAIN_MONTHS_OPTIONS
from telco_da.experiment import CONTROL, RESULT_COLUMNS, TREATMENT, evaluate_experiment, simulate_returns
from telco_da.stats import localize_feature, sample_size_two_proportions

OUT = Path(__file__).resolve().parent / "outputs"
PROJECT_ROOT = Path(__file__).resolve().parent
PAGES = ["总览", "分群诊断", "交叉与曲线", "价值风险矩阵", "挽留测算", "实验设计", "AI 流失诊断"]

# Editorial consulting palette (warm ivory paper + charcoal ink + steel blue + restrained terracotta)
PAPER, SURFACE, HEADER_TINT, BORDER = "#F6F4EF", "#FFFFFF", "#F1EDE6", "#E5E0D8"
INK, LABEL_INK, MUTED = "#1C1917", "#57534E", "#78716C"
STEEL, STEEL_LIGHT, SLATE, SLATE_SOFT = "#1F4E79", "#88A4BD", "#4F7495", "#7D95AA"
RISK, RISK_SOFT, OCHRE, OCHRE_SOFT, SAGE = "#B84A39", "#C9897C", "#A67C52", "#C9AD88", "#3B6E5C"
STONE, STONE_LIGHT, COOL_GRAY = "#C7C1B7", "#DAD5CC", "#9CA3AF"
GRID, AXIS = "#ECE7DF", "#D8D2C8"
FONT_STACK = '"Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI", system-ui, sans-serif'

st.set_page_config(page_title="电信客户流失分析", page_icon=":material/analytics:", layout="wide")
st.html(
    """<script>
    try {
      const root = document.documentElement;
      root.lang = "zh-CN";
      root.translate = false;
      root.setAttribute("translate", "no");
      root.classList.add("notranslate");
      if (!document.querySelector('meta[name="google"][content="notranslate"]')) {
        const meta = document.createElement("meta");
        meta.name = "google";
        meta.content = "notranslate";
        document.head.appendChild(meta);
      }
    } catch (_) {}
    </script>""",
    unsafe_allow_javascript=True,
)


@st.cache_data(show_spinner=False)
def load_summary() -> dict:
    return json.loads((OUT / "summary.json").read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def load_data(name: str) -> pd.DataFrame:
    return pd.read_csv(OUT / f"{name}.csv")


def load_optional_data(name: str) -> pd.DataFrame | None:
    path = OUT / f"{name}.csv"
    return load_data(name) if path.exists() else None


def style_chart(chart: alt.TopLevelMixin, *, legend_orient: str = "top") -> alt.TopLevelMixin:
    return (
        chart.configure(
            background="transparent",
            font="Microsoft YaHei UI, Microsoft YaHei, Segoe UI, sans-serif",
            padding={"left": 4, "right": 18, "top": 4, "bottom": 4},
        )
        .configure_view(strokeOpacity=0)
        .configure_axis(
            labelColor=LABEL_INK,
            labelFontSize=11.5,
            titleColor=LABEL_INK,
            titleFontSize=11.5,
            titleFontWeight=500,
            titlePadding=8,
            gridColor=GRID,
            gridOpacity=0.9,
            domainColor=AXIS,
            tickColor=AXIS,
            tickSize=4,
        )
        .configure_legend(
            titleColor=LABEL_INK,
            titleFontSize=11,
            titleFontWeight=500,
            labelColor=LABEL_INK,
            labelFontSize=11.5,
            orient=legend_orient,
            symbolSize=80,
            padding=4,
        )
        .configure_title(color=INK, anchor="start", fontSize=13, fontWeight=600)
        .configure_range(category=[STEEL, RISK, SAGE, OCHRE, SLATE, STEEL_LIGHT])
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


def format_note(note: str, tone: str = "neutral") -> str:
    if tone == "risk":
        return f":red[{note}]"
    if tone == "positive":
        return f":green[{note}]"
    if tone == "accent":
        return f":blue[{note}]"
    return note


def metric_row(items: list[tuple[str, str, str, str]], *, key: str = "kpi") -> None:
    """Render uniform editorial KPI cards: (label, value, note, tone)."""
    with st.container(key=key):
        for idx, (column, (label, value, note, tone)) in enumerate(zip(st.columns(len(items), gap="small"), items)):
            with column, st.container(border=True, key=f"{key}_card_{idx}"):
                st.metric(label, value, border=False)
                st.caption(format_note(note, tone))


def page_header(title: str, subtitle: str) -> None:
    st.title(title)
    st.html(f'<div class="editorial-subtitle">{escape(subtitle)}</div>')


def section_title(text: str, subtitle: str | None = None) -> None:
    st.html(
        f'<div class="card-head"><span class="card-title">{escape(text)}</span>'
        + (f'<span class="card-meta">{escape(subtitle)}</span>' if subtitle else "")
        + "</div>"
    )


@st.cache_data(show_spinner=False)
def segment_view(segments: pd.DataFrame, tests: pd.DataFrame, dimension: str) -> tuple[pd.DataFrame, float, float]:
    selected = segments.loc[segments.dimension.eq(dimension)].copy().sort_values("churn_rate", ascending=False)
    selected["分组"] = selected.segment.map(lambda value: localize_segment(value, dimension))
    row = tests.set_index("dimension").loc[dimension]
    p_value = float(row["p_value"])
    p_adj_fdr = float(row["p_adj_fdr"]) if "p_adj_fdr" in row and pd.notna(row["p_adj_fdr"]) else p_value
    return selected, p_value, p_adj_fdr


@st.cache_data(show_spinner=False)
def high_risk_segments(segments: pd.DataFrame) -> pd.DataFrame:
    selected = segments.query("customers >= 30").sort_values(["lift", "churned_mrr"], ascending=False).head(6).copy()
    selected["分群"] = selected.apply(
        lambda row: f"{localize_segment(row.dimension)} · {localize_segment(row.segment, row.dimension)}", axis=1
    )
    return selected[["分群", "churn_rate", "lift", "churned_mrr"]].rename(
        columns={"churn_rate": "流失率", "lift": "相对均值", "churned_mrr": "流失月费敞口"}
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
        result["segment_name"] = result.segment.map(lambda value: localize_segment(value, dimension))
        result["contract"] = dimension
        result["tenure_segment"] = result["segment_name"]
        result["exposure_rank"] = range(1, len(result) + 1)
        total_mrr = float(result.churned_mrr.sum())
        result["cumulative_share"] = result.churned_mrr.cumsum() / total_mrr if total_mrr > 0 else 0.0
    result = result.sort_values("exposure_rank").head(12).copy()
    prior_cum = result.cumulative_share.shift(fill_value=0.0)
    result["焦点分段"] = np.where(prior_cum < 0.80, "前 80% 敞口", "长尾分段")
    return result


@st.cache_data(show_spinner=False)
def campaign_heatmap_data(scenarios: pd.DataFrame, capacity: float, months: int) -> pd.DataFrame:
    grid = scenarios.loc[np.isclose(scenarios.capacity, capacity) & scenarios.retain_months.eq(months)].copy()
    grid["实时净收益"] = grid.net_value
    grid["收益标签"] = grid["实时净收益"].map(lambda value: money(value, 0))
    return grid


def format_p_value(value: float) -> str:
    return f"{value:.2e}" if 0 < value < 0.0001 else f"{value:.4f}"


def format_experiment_evaluation(outcome: dict) -> tuple[list[tuple[str, str]], list[str]]:
    """Format experiment evaluation table rows and SRM/missing-return warnings."""
    n_c = int(outcome["control_n"])
    n_t = int(outcome["treatment_n"])
    assigned_control = int(outcome.get("assigned_control", n_c))
    assigned_treatment = int(outcome.get("assigned_treatment", n_t))
    missing_control = int(outcome.get("missing_control", max(0, assigned_control - n_c)))
    missing_treatment = int(outcome.get("missing_treatment", max(0, assigned_treatment - n_t)))
    total_assigned = assigned_control + assigned_treatment
    total_returned = n_c + n_t
    missing_total = missing_control + missing_treatment
    return_rate = float(outcome.get("return_rate", total_returned / total_assigned if total_assigned else 0.0))
    srm_p = float(outcome["srm_p_value"])
    srm_p_text = format_p_value(srm_p)
    srm_warning = bool(outcome.get("srm_warning", srm_p < 0.01 or missing_total > 0))
    roi = outcome.get("roi")

    warnings: list[str] = []
    if srm_p < 0.01:
        warnings.append(f"检测到样本比例失衡（SRM 卡方 p = {srm_p_text} < 0.01）。")
    if missing_total > 0:
        warnings.append(
            f"存在 {missing_total:,} 名已分组客户未回传（对照组缺失 {missing_control:,} 人，"
            f"实验组缺失 {missing_treatment:,} 人，回传完整率 {return_rate:.1%}）。"
        )
    if srm_warning and not warnings:
        warnings.append("检测到回传异常告警（SRM / 样本完整性检查未通过）。")
    if warnings:
        warnings.append("请先排查分流执行或回传日志缺失，暂缓依据当前结果放量。")

    rows = [
        (
            "回传完整率",
            (
                f"{return_rate:.1%}（已回传 {total_returned:,} / 已分组 {total_assigned:,}，"
                f"缺失 {missing_total:,}）"
            ),
        ),
        (
            "对照组流失率",
            (
                f"{outcome['control_churn_rate']:.2%}（回传 {n_c:,} / "
                f"已分组 {assigned_control:,}，缺失 {missing_control:,}）"
            ),
        ),
        (
            "实验组流失率",
            (
                f"{outcome['treatment_churn_rate']:.2%}（回传 {n_t:,} / "
                f"已分组 {assigned_treatment:,}，缺失 {missing_treatment:,}）"
            ),
        ),
        ("SRM 卡方 p 值", f"{srm_p_text}（{'告警' if srm_warning else '正常'}）"),
        ("ITT 降幅（对照组 − 实验组）", f"{outcome['churn_reduction'] * 100:+.2f} pp"),
        ("双比例 Z 检验 p 值", format_p_value(float(outcome["p_value"]))),
        ("降幅 95% CI", f"[{outcome['ci_low'] * 100:+.2f}, {outcome['ci_high'] * 100:+.2f}] pp"),
    ]
    if outcome.get("stratified_churn_reduction") is not None:
        strata_used = outcome.get("strata_used")
        strata_label = f"（{int(strata_used)} 层）" if strata_used is not None else ""
        rows.append((
            f"分层 ITT 降幅{strata_label}",
            f"{outcome['stratified_churn_reduction'] * 100:+.2f} pp",
        ))
        if outcome.get("stratified_p_value") is not None:
            rows.append(("分层 Z 检验 p 值", format_p_value(float(outcome["stratified_p_value"]))))
        if outcome.get("stratified_ci_low") is not None and outcome.get("stratified_ci_high") is not None:
            rows.append((
                "分层降幅 95% CI",
                f"[{outcome['stratified_ci_low'] * 100:+.2f}, {outcome['stratified_ci_high'] * 100:+.2f}] pp",
            ))
    rows.extend([
        ("增量净收益", money(outcome["net_value"])),
        ("增量 ROI", f"{roi:.1%}" if roi is not None else "不适用"),
    ])
    return rows, warnings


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
    samples = summary["sample_sizes"]
    rate = samples["baseline_churn_rate"]
    each_5, each_8 = samples["mde_5pp_per_group"], samples["mde_8pp_per_group"]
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
                f"高价值高风险象限历史有 {samples['historical_customers']:,} 人，实测流失率 {rate:.1%}。"
                f"其中仍在网 {samples['eligible_customers']:,} 人，1:1 分组每组最多 {samples['eligible_per_group']:,} 人。"
            ),
            f"双侧显著性水平 5%、功效 80% 时，5pp 每组需 {each_5:,} 人，8pp 每组需 {each_8:,} 人。",
        ],
    }


def inject_styles() -> None:
    st.html(
        f"""<style>
        .stApp {{
            font-family: {FONT_STACK};
            font-variant-numeric: tabular-nums;
            color: {INK};
        }}
        .block-container {{
            padding: 1.35rem 2.25rem 2.5rem;
            max-width: 1440px;
        }}
        [data-testid="stAppDeployButton"],
        [data-testid="stStatusWidget"] {{
            visibility: hidden;
        }}
        [data-testid="stHeader"] {{
            background: transparent;
        }}
        /* Hide zero-height helper html containers from pushing layout */
        .element-container:has(.editorial-subtitle) {{ margin-top: -0.45rem; }}

        /* Page Title & Hairline Editorial Subtitle */
        h1 {{
            font-size: 1.65rem !important;
            font-weight: 600 !important;
            letter-spacing: -0.025em !important;
            color: {INK} !important;
            margin: 0 !important;
            padding: 0 0 0.25rem 0 !important;
            line-height: 1.25 !important;
        }}
        .editorial-subtitle {{
            font-size: 0.9rem;
            color: {LABEL_INK};
            line-height: 1.5;
            padding: 0 0 0.85rem 0;
            border-bottom: 1px solid {BORDER};
            margin-bottom: 0.2rem;
        }}
        .card-head {{
            display: flex;
            align-items: baseline;
            justify-content: space-between;
            gap: 0.75rem;
            margin: 0 0 0.35rem 0;
            padding-bottom: 0.4rem;
            border-bottom: 1px solid #F0ECE4;
        }}
        .card-title {{
            font-size: 0.95rem;
            font-weight: 600;
            color: {INK};
            letter-spacing: -0.01em;
        }}
        .card-meta {{
            font-size: 0.75rem;
            color: {MUTED};
            white-space: nowrap;
        }}
        .inline-rule {{
            border: 0;
            border-top: 1px solid {BORDER};
            margin: 0.65rem 0 0.55rem 0;
        }}

        /* Pure white elevated sheets resting on warm ivory canvas */
        [data-testid="stVerticalBlockBorderWrapper"],
        [class*="st-key-"][class*="_card_"],
        [class*="st-key-panel_"],
        [class*="st-key-card_"] {{
            background-color: {SURFACE};
            border-color: {BORDER};
            border-radius: 8px;
        }}
        div[data-testid="stExpander"] {{
            background-color: {SURFACE};
            border: 1px solid {BORDER};
            border-radius: 8px;
        }}
        div[data-testid="stExpander"] details summary {{
            font-weight: 500;
            color: {INK};
            font-size: 0.9rem;
        }}

        /* Crisp unified KPI metrics */
        [data-testid="stMetric"] {{
            padding: 0;
            gap: 0.15rem;
        }}
        [data-testid="stMetricLabel"] p {{
            font-size: 0.79rem !important;
            font-weight: 500 !important;
            color: {LABEL_INK} !important;
            letter-spacing: 0.01em;
            margin-bottom: 0.1rem;
        }}
        [data-testid="stMetricValue"] div {{
            font-size: clamp(1.22rem, 1.55vw, 1.62rem) !important;
            font-weight: 600 !important;
            color: {INK} !important;
            letter-spacing: -0.02em;
            line-height: 1.2 !important;
        }}
        [class*="st-key-"][class*="_card_"] {{
            padding: 0.85rem 1rem 0.7rem !important;
            min-height: 102px;
        }}
        [class*="st-key-"][class*="_card_"] [data-testid="stCaptionContainer"] p {{
            font-size: 0.76rem !important;
            color: {MUTED};
            margin: 0.15rem 0 0 0 !important;
            line-height: 1.35 !important;
        }}
        /* Compact borderless mini-metrics inside cards */
        .st-key-mini_monthly [data-testid="stMetricValue"] div {{
            font-size: 1.15rem !important;
        }}
        .st-key-mini_monthly [data-testid="stCaptionContainer"] p {{
            font-size: 0.73rem !important;
            margin-top: 0 !important;
        }}

        /* Quadrant matrix: restrained 2px top rules tied to scatter colors */
        .st-key-quadrant_metrics_card_0 {{ border-top: 2px solid {RISK} !important; }}
        .st-key-quadrant_metrics_card_1 {{ border-top: 2px solid {OCHRE} !important; }}
        .st-key-quadrant_metrics_card_2 {{ border-top: 2px solid {STEEL} !important; }}
        .st-key-quadrant_metrics_card_3 {{ border-top: 2px solid {STONE} !important; }}

        /* Sidebar typography & calm meta block */
        [data-testid="stSidebar"] .block-container {{
            padding-top: 1.25rem;
        }}
        .sb-brand {{
            font-size: 1.05rem;
            font-weight: 600;
            color: {INK};
            letter-spacing: -0.015em;
            margin-bottom: 0.15rem;
        }}
        .sb-sub {{
            font-size: 0.76rem;
            color: {MUTED};
            margin-bottom: 0.9rem;
        }}
        .sb-meta {{
            border-top: 1px solid #DDD7CD;
            border-bottom: 1px solid #DDD7CD;
            padding: 0.65rem 0;
            margin: 0.25rem 0 1rem 0;
            font-size: 0.78rem;
            color: {LABEL_INK};
            line-height: 1.7;
        }}
        .sb-meta-row {{
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .sb-meta-val {{
            color: {INK};
            font-weight: 600;
            font-variant-numeric: tabular-nums;
        }}
        .sb-ext {{
            margin-top: 1.1rem;
            padding: 0.65rem 0.75rem;
            background: #FAF8F4;
            border: 1px solid {BORDER};
            border-left: 3px solid {STEEL};
            border-radius: 6px;
            font-size: 0.76rem;
            color: {LABEL_INK};
            line-height: 1.55;
        }}
        .sb-ext-title {{
            font-size: 0.72rem;
            font-weight: 600;
            letter-spacing: 0.03em;
            color: {STEEL};
            margin-bottom: 0.25rem;
        }}
        .sb-ext-row {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 0.4rem;
        }}
        .sb-ext-ok {{
            color: {SAGE};
            font-weight: 600;
            white-space: nowrap;
        }}
        [data-testid="stSidebar"] [data-testid="stRadio"] label p {{
            font-size: 0.88rem;
            color: {INK};
        }}

        /* Clean quiet tabs */
        [data-testid="stTabs"] button[role="tab"] {{
            font-size: 0.88rem;
            font-weight: 500;
            color: {LABEL_INK};
            padding-bottom: 0.5rem;
        }}
        [data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{
            color: {STEEL};
            font-weight: 600;
        }}

        /* AI engine status strip & consulting memo card */
        .engine-status {{
            display: flex;
            align-items: center;
            gap: 0.5rem;
            font-size: 0.82rem;
            color: {LABEL_INK};
            padding: 0.25rem 0 0.35rem 0;
        }}
        .status-dot {{
            width: 7px;
            height: 7px;
            border-radius: 50%;
            display: inline-block;
            flex-shrink: 0;
        }}
        .status-dot.online {{ background: {SAGE}; }}
        .status-dot.offline {{ background: {MUTED}; }}
        [class*="st-key-diagnosis_preset_"] button {{
            justify-content: flex-start !important;
            text-align: left !important;
            font-size: 0.85rem !important;
            font-weight: 400 !important;
            color: {INK} !important;
            background: #FAF8F4 !important;
            border-color: {BORDER} !important;
            padding: 0.55rem 0.85rem !important;
        }}
        [class*="st-key-diagnosis_preset_"] button:hover {{
            background: #F1F5F9 !important;
            border-color: #B6C7D8 !important;
        }}
        .diagnosis-answer {{
            padding: 1.25rem 1.5rem;
            background: {SURFACE};
            border: 1px solid {BORDER};
            border-left: 3px solid {STEEL};
            border-radius: 8px;
            margin-top: 0.35rem;
        }}
        .diagnosis-kicker {{
            font-size: 0.74rem;
            font-weight: 600;
            letter-spacing: 0.04em;
            color: {STEEL};
            margin-bottom: 0.65rem;
            text-transform: uppercase;
        }}
        .diagnosis-answer p {{
            font-size: 0.93rem;
            line-height: 1.75;
            color: {INK};
            margin: 0 0 0.75rem 0;
            white-space: pre-line;
        }}
        .diagnosis-answer p:last-child {{
            margin-bottom: 0;
        }}
        </style>"""
    )


if not (OUT / "summary.json").exists():
    st.info("请先运行 `python run_analysis.py` 生成 outputs/ 分析结果。")
    st.stop()

inject_styles()
summary = load_summary()

with st.sidebar:
    st.markdown(":material/analytics: **电信客户流失分析**")
    st.caption("留存分析与外呼排期")
    st.html(
        f"""<div class="sb-meta">
        <div class="sb-meta-row"><span>样本总量</span><span class="sb-meta-val">{summary['customers']:,}</span></div>
        <div class="sb-meta-row"><span>流失客户</span><span class="sb-meta-val">{summary['churned']:,} ({summary['churn_rate']:.1%})</span></div>
        <div class="sb-meta-row"><span>数据口径</span><span class="sb-meta-val">横截面快照</span></div>
        </div>"""
    )
    page = st.radio("分析视图", PAGES, key="page_navigation")
    st.html(
        """<div class="sb-ext">
        <div class="sb-ext-title">工程化扩展</div>
        <div class="sb-ext-row"><span>Hive SQL</span><span class="sb-ext-ok">8/8 实跑通过</span></div>
        <div class="sb-ext-row"><span>Power BI 直连</span><span class="sb-ext-ok">12 表 + 10 DAX</span></div>
        </div>"""
    )

if page == "总览":
    page_header(
        "客户流失总览",
        f"{summary['customers']:,} 名客户横截面快照；仅看组间差异，不推断因果。",
    )
    mrr = float(summary["mrr"])
    churned_mrr = float(summary["churned_mrr"])
    metric_row([
        ("客户总量", f"{summary['customers']:,}", "全量横截面样本", "neutral"),
        ("总体流失率", f"{summary['churn_rate']:.1%}", f"流失 {summary['churned']:,} 人", "risk"),
        ("平均月费 ARPU", money(summary["arpu"]), "单客月均", "neutral"),
        ("流失月费敞口占比", f"{summary['churned_mrr_share']:.1%}", f"{md_money(churned_mrr/1000, 1)}k / {md_money(mrr/1000, 1)}k", "neutral"),
    ], key="overview_kpi")

    left, right = st.columns([1.12, 1], gap="medium")
    with left, st.container(border=True, height="stretch", key="card_dim_rank"):
        section_title("九维流失差异排行", "9 个业务维度")
        mode = st.radio(
            "排序指标", ["流失率极差", "Cramér's V 效应量"],
            horizontal=True, key="dimension_metric", label_visibility="collapsed",
        )
        dimensions = load_data("dimension_tests").copy()
        dimensions["dimension_label"] = dimensions.dimension.map(localize_segment)
        dimensions["range_pp"] = dimensions.churn_rate_range * 100
        if mode == "流失率极差":
            max_range = max(10.0, float(dimensions.range_pp.max()) * 1.18)
            field, title, domain, fmt = "range_pp", "流失率极差（百分点）", [0, max_range], ".1f"
        else:
            max_v = min(1.0, max(0.1, float(dimensions.cramers_v.max()) * 1.2))
            field, title, domain, fmt = "cramers_v", "Cramér's V", [0, max_v], ".3f"
        dimensions = dimensions.sort_values(field, ascending=False).reset_index(drop=True)
        dimensions["focus"] = np.where(dimensions.index < 3, "前 3 维度", "其余维度")
        order = dimensions.dimension_label.tolist()
        base = alt.Chart(dimensions).encode(
            x=alt.X(f"{field}:Q", title=title, scale=alt.Scale(domain=domain)),
            y=alt.Y("dimension_label:N", title=None, sort=order),
        )
        bars = base.mark_bar(size=18, cornerRadiusEnd=3).encode(
            color=alt.Color(
                "focus:N",
                scale=alt.Scale(domain=["前 3 维度", "其余维度"], range=[STEEL, STEEL_LIGHT]),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("dimension_label:N", title="维度"),
                alt.Tooltip("range_pp:Q", title="流失率极差（pp）", format=".2f"),
                alt.Tooltip("cramers_v:Q", title="Cramér's V", format=".3f"),
                alt.Tooltip("p_adj_fdr:Q", title="BH-FDR 校正 p 值", format=".2e"),
            ],
        )
        top_labels = base.transform_filter(alt.datum.focus == "前 3 维度").mark_text(
            align="left", dx=5, color=INK, fontWeight=600, fontSize=11.5,
        ).encode(text=alt.Text(f"{field}:Q", format=fmt))
        other_labels = base.transform_filter(alt.datum.focus == "其余维度").mark_text(
            align="left", dx=5, color=MUTED, fontSize=11,
        ).encode(text=alt.Text(f"{field}:Q", format=fmt))
        st.altair_chart(style_chart(bars + top_labels + other_labels), width="stretch", height=295)
        strongest = summary["strongest_dimension_by_cramers_v"]
        st.caption(
            f"{strongest['dimension']}关联最强（V = {strongest['cramers_v']:.3f}），"
            f"BH-FDR 校正后 {dimensions.p_adj_fdr.lt(.05).sum()}/{len(dimensions)} 维显著。"
        )

    with right, st.container(border=True, height="stretch", key="card_risk_list"):
        section_title("高风险分群速览", "N ≥ 30，按 Lift 排")
        segments = high_risk_segments(load_data("02_segment_churn"))
        st.dataframe(
            segments,
            hide_index=True,
            width="stretch",
            column_config={
                "分群": st.column_config.TextColumn(width="medium"),
                "流失率": st.column_config.ProgressColumn(
                    format="percent", min_value=0, max_value=1, color=RISK, width="small",
                ),
                "相对均值": st.column_config.NumberColumn(format="%.2f×", width="small"),
                "流失月费敞口": st.column_config.NumberColumn(format="dollar", width="small"),
            },
        )
        st.html('<hr class="inline-rule">')
        section_title("月费中位数差异", "Mann–Whitney U")
        monthly = summary["monthly_charges_test"]
        churned_med = float(monthly["churned_median"])
        retained_med = float(monthly["retained_median"])
        median_diff = float(f"{churned_med:.2f}") - float(f"{retained_med:.2f}")
        diff_note = (
            f"比留存组高 {money(median_diff)}" if median_diff >= 0
            else f"比留存组低 {money(abs(median_diff))}"
        )
        with st.container(key="mini_monthly"):
            c1, c2, c3 = st.columns(3, gap="small")
            with c1:
                st.metric("流失客户中位数", money(churned_med), border=False)
                st.caption(format_note(diff_note, "risk" if median_diff >= 0 else "positive"))
            with c2:
                st.metric("留存客户中位数", money(retained_med), border=False)
                st.caption("在网组")
            with c3:
                st.metric("双侧 p 值", f"{monthly['p_value']:.2e}", border=False)
                st.caption(f"U = {monthly['u_statistic']:,.0f}")

    with st.expander("逻辑回归 OR 与 VIF"):
        drivers = load_data("driver_odds_ratios").copy()
        drivers["特征"] = drivers.feature.map(localize_feature) + np.where(drivers.significant, " *", "")
        drivers["方向与显著性"] = np.select(
            [drivers.significant & drivers.odds_ratio.gt(1), drivers.significant & drivers.odds_ratio.le(1)],
            ["风险上升（p < 0.05）", "风险下降（p < 0.05）"],
            default="不显著（p ≥ 0.05）",
        )
        feature_order = drivers.sort_values("odds_ratio", ascending=False)["特征"].tolist()
        base = alt.Chart(drivers).encode(y=alt.Y("特征:N", title=None, sort=feature_order))
        tooltip = [
            "特征:N",
            alt.Tooltip("odds_ratio:Q", title="OR", format=".3f"),
            alt.Tooltip("ci_low:Q", title="95% CI 下限", format=".3f"),
            alt.Tooltip("ci_high:Q", title="95% CI 上限", format=".3f"),
            alt.Tooltip("p_value:Q", title="p 值", format=".2e"),
        ]
        interval = base.mark_rule(strokeWidth=1.8, color="#B8B2A7").encode(
            x=alt.X("ci_low:Q", title="Odds Ratio（对数刻度）", scale=alt.Scale(type="log")),
            x2="ci_high:Q", tooltip=tooltip,
        )
        points = base.mark_point(filled=True, size=72).encode(
            x=alt.X("odds_ratio:Q", scale=alt.Scale(type="log")),
            color=alt.Color(
                "方向与显著性:N",
                title=None,
                scale=alt.Scale(
                    domain=["风险上升（p < 0.05）", "风险下降（p < 0.05）", "不显著（p ≥ 0.05）"],
                    range=[RISK, STEEL, OCHRE],
                ),
            ),
            tooltip=tooltip,
        )
        baseline = alt.Chart(pd.DataFrame({"or": [1.0]})).mark_rule(color=LABEL_INK, strokeDash=[4, 4]).encode(
            x=alt.X("or:Q", scale=alt.Scale(type="log")),
        )
        st.altair_chart(style_chart(baseline + interval + points), width="stretch", height=440)
        logit = summary["logit"]
        st.caption(
            f"80% 训练集（n = {logit['training_rows']:,}），伪 R² = {logit['mcfadden_pseudo_r2']:.3f}。"
            "线段为 95% CI，* 为 p < 0.05；基准为月付、DSL、银行自动转账和未开通对应服务。"
        )
        vif = load_data("vif").query("feature != 'const'").sort_values("vif", ascending=False).copy()
        vif["特征"] = vif.feature.map(localize_feature)
        st.dataframe(
            vif[["特征", "vif"]].rename(columns={"vif": "VIF"}),
            hide_index=True,
            width="stretch",
            column_config={"VIF": st.column_config.NumberColumn(format="%.2f")},
        )
        st.caption(f"辅助回归含截距，最大特征 VIF {vif.vif.max():.2f}（经验阈值 10）。")

    with st.expander("数据质量审计"):
        quality = load_data("data_quality").rename(
            columns={"check": "检查项", "count": "记录数", "handling": "处理方式"}
        )
        st.dataframe(
            quality,
            hide_index=True,
            width="stretch",
            column_config={"记录数": st.column_config.NumberColumn(format="localized", width="small")},
        )

    with st.expander("工程化交付：Hive SQL 迁移包 & Power BI 直连方案"):
        artifact_candidates: list[tuple[str, Path, str]] = []
        hive_dir = PROJECT_ROOT / "sql" / "hive"
        if hive_dir.is_dir():
            for hql_path in sorted(hive_dir.glob("*.hql")):
                artifact_candidates.append((f"Hive · {hql_path.name}", hql_path, "sql"))
        for label, rel_path, lang in (
            ("Power BI · measures.dax", "powerbi/measures.dax", "text"),
            ("Power BI · power_query_m.pq", "powerbi/power_query_m.pq", "text"),
        ):
            full_path = PROJECT_ROOT / rel_path
            if full_path.is_file():
                artifact_candidates.append((label, full_path, lang))

        if not artifact_candidates:
            st.info("未检测到本地 Hive SQL 或 Power BI 交付文件（`sql/hive/*.hql`、`powerbi/`）。")
        else:
            artifact_map = {label: (path, lang) for label, path, lang in artifact_candidates}
            selected_label = st.selectbox(
                "选择交付脚本",
                list(artifact_map.keys()),
                key="engineering_artifact_select",
            )
            selected_path, selected_lang = artifact_map[selected_label]
            if not selected_path.is_file():
                st.info(f"文件暂不可用：{selected_path.name}")
            else:
                file_content = selected_path.read_text(encoding="utf-8")
                dl_col, note_col = st.columns([1, 2.6], gap="small")
                with dl_col:
                    st.download_button(
                        label=f"下载 {selected_path.name}",
                        data=file_content,
                        file_name=selected_path.name,
                        mime="text/plain; charset=utf-8",
                        key="engineering_artifact_download",
                    )
                with note_col:
                    st.caption(
                        "Hive SQL（`00` DDL + `01~07`）已在本地 Docker `hive-metastore`（`apache/hive:4.0.0`）"
                        "+ `spark-thrift`（`apache/spark:3.5.6`）通过 Beeline 8/8 实跑验证。"
                        "口径说明：离线情景测算与本地集群验证，非真实生产线上集群或财务回流。"
                    )
                st.code(file_content, language=selected_lang)

elif page == "分群诊断":
    page_header("分群诊断", "按单一维度对照各组流失率与月费敞口。")
    segments = load_data("02_segment_churn")
    dimensions = list(segments.dimension.drop_duplicates())
    default_idx = dimensions.index("支付方式") if "支付方式" in dimensions else 0

    sel_col, _ = st.columns([1.2, 2.8])
    selected_dimension = sel_col.selectbox("分析维度", dimensions, index=default_idx, key="segment_dimension")
    selected, p_value, p_adj_fdr = segment_view(segments, load_data("dimension_tests"), selected_dimension)
    order = selected["分组"].tolist()
    highest = selected.iloc[0]
    overall_rate = float(summary["churn_rate"])

    metric_row([
        ("当前维度客户数", f"{int(selected.customers.sum()):,}", "全量样本", "neutral"),
        ("最高流失分组", str(highest["分组"]), f"流失率 {highest.churn_rate:.1%}", "risk"),
        ("组间流失率极差", f"{(selected.churn_rate.max() - selected.churn_rate.min()) * 100:.1f} pp", "最高减最低", "neutral"),
        ("BH-FDR 校正 p 值", f"{p_adj_fdr:.2e}", f"原始卡方 p = {p_value:.2e}", "neutral"),
    ], key="seg_kpi")

    left, right = st.columns(2, gap="medium")
    with left, st.container(border=True, key="card_seg_rate"):
        section_title("分组流失率", f"全体均值 {overall_rate:.1%}")
        rate_df = selected.copy()
        rate_df["风险分层"] = np.where(rate_df.churn_rate > overall_rate, "高于全体均值", "低于或接近均值")
        max_rate = min(1.0, max(0.1, float(rate_df.churn_rate.max()) * 1.18))
        base_rate = alt.Chart(rate_df).encode(
            x=alt.X("churn_rate:Q", title="流失率", scale=alt.Scale(domain=[0, max_rate]), axis=alt.Axis(format="%")),
            y=alt.Y("分组:N", sort=order, title=None),
        )
        bars = base_rate.mark_bar(size=20, cornerRadiusEnd=3).encode(
            color=alt.Color(
                "风险分层:N",
                scale=alt.Scale(domain=["高于全体均值", "低于或接近均值"], range=[RISK, SLATE]),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("分组:N", title="分组"),
                alt.Tooltip("customers:Q", title="客户数", format=","),
                alt.Tooltip("churn_rate:Q", title="流失率", format=".1%"),
                alt.Tooltip("lift:Q", title="相对整体倍数", format=".2f"),
            ],
        )
        rate_lbl = base_rate.mark_text(align="left", dx=5, fontSize=11.5, color=INK).encode(
            text=alt.Text("churn_rate:Q", format=".1%"),
        )
        ref = alt.Chart(pd.DataFrame({"rate": [overall_rate]})).mark_rule(color=LABEL_INK, strokeDash=[4, 4]).encode(
            x="rate:Q",
        )
        st.altair_chart(style_chart(bars + ref + rate_lbl), width="stretch", height=255)

    with right, st.container(border=True, key="card_seg_mrr"):
        section_title("分组流失月费敞口", "美元月费合计")
        mrr_df = selected.copy()
        mrr_df["mrr_label"] = mrr_df.churned_mrr.map(lambda v: f"${v / 1000:.1f}k")
        top_mrr_group = mrr_df.loc[mrr_df.churned_mrr.idxmax(), "分组"]
        mrr_df["敞口分层"] = np.where(mrr_df["分组"].eq(top_mrr_group), "最高敞口", "其余分组")
        max_mrr = max(1.0, float(mrr_df.churned_mrr.max()) * 1.24)
        base_mrr = alt.Chart(mrr_df).encode(
            x=alt.X(
                "churned_mrr:Q",
                title="月费敞口（USD）",
                scale=alt.Scale(domain=[0, max_mrr], nice=False),
                axis=alt.Axis(tickCount=5, labelExpr="'$' + format(datum.value / 1000, '.0f') + 'k'"),
            ),
            y=alt.Y("分组:N", sort=order, title=None),
        )
        mrr_bars = base_mrr.mark_bar(size=20, cornerRadiusEnd=3).encode(
            color=alt.Color(
                "敞口分层:N",
                scale=alt.Scale(domain=["最高敞口", "其余分组"], range=[STEEL, STEEL_LIGHT]),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("分组:N", title="分组"),
                alt.Tooltip("churned:Q", title="流失人数", format=","),
                alt.Tooltip("churned_mrr:Q", title="月费敞口", format="$,.2f"),
            ],
        )
        mrr_lbl = base_mrr.mark_text(align="left", dx=5, fontSize=11.5, color=INK).encode(text="mrr_label:N")
        st.altair_chart(style_chart(mrr_bars + mrr_lbl), width="stretch", height=255)

    with st.container(border=True, key="card_seg_table"):
        section_title("分组明细", f"{len(selected)} 组")
        table = selected[["分组", "customers", "churned", "churn_rate", "lift", "churned_mrr"]].rename(columns={
            "customers": "客户数", "churned": "流失人数", "churn_rate": "流失率",
            "lift": "相对整体倍数", "churned_mrr": "流失月费敞口",
        })
        st.dataframe(
            table,
            hide_index=True,
            width="stretch",
            column_config={
                "客户数": st.column_config.NumberColumn(format="localized"),
                "流失人数": st.column_config.NumberColumn(format="localized"),
                "流失率": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1, color=RISK),
                "相对整体倍数": st.column_config.NumberColumn(format="%.2f×"),
                "流失月费敞口": st.column_config.NumberColumn(format="dollar"),
            },
        )

elif page == "交叉与曲线":
    page_header("交叉与曲线", "看联合分组与在网曲线；横截面切片，不等同于队列留存。")
    cross = cross_view(load_data("03_cross_contract_tenure"))
    with st.container(border=True, key="card_cross_heat"):
        section_title("合同 × 在网分段流失率矩阵", "* 为 N < 30")
        base = alt.Chart(cross).encode(
            x=alt.X(
                "tenure_segment:N", title="在网分段（月）",
                sort=["0-6", "7-12", "13-24", "25-48", "49+"],
                axis=alt.Axis(labelAngle=0),
            ),
            y=alt.Y("合同:N", title=None, sort=["月付", "一年", "两年"]),
        )
        heat = base.mark_rect(cornerRadius=3, stroke=SURFACE, strokeWidth=2).encode(
            color=alt.Color(
                "churn_rate:Q",
                title="流失率",
                scale=alt.Scale(
                    domain=[0, 0.15, 0.30, 0.45, max(0.56, float(cross.churn_rate.max()))],
                    range=["#F4F0E9", "#E9D2CA", "#D29B8E", RISK, "#872E22"],
                ),
                legend=alt.Legend(format="%"),
            ),
            tooltip=[
                alt.Tooltip("合同:N", title="合同类型"),
                alt.Tooltip("tenure_segment:N", title="在网分段"),
                alt.Tooltip("customers:Q", title="客户数", format=","),
                alt.Tooltip("churn_rate:Q", title="流失率", format=".1%"),
            ],
        )
        labels = base.mark_text(fontSize=11.5, fontWeight=500).encode(
            color=alt.condition(alt.datum.churn_rate >= 0.34, alt.value("#FFFFFF"), alt.value(INK)),
            text="格内标签:N",
        )
        st.altair_chart(style_chart(heat + labels, legend_orient="right"), width="stretch", height=205)

    left, right = st.columns(2, gap="medium")
    service = load_data("04_service_bundle")
    with left, st.container(border=True, key="card_service"):
        section_title("服务组合与流失率")
        service_mode = st.radio(
            "服务组合视图", ["增值服务数趋势", "网络类型 × 技术支持"],
            horizontal=True, key="service_view", label_visibility="collapsed",
        )
        if service_mode == "增值服务数趋势":
            grouped = service.groupby("service_count", as_index=False).agg(
                customers=("customers", "sum"), churned=("churned", "sum"),
            )
            grouped["churn_rate"] = grouped.churned / grouped.customers
            service_y_max = min(1.0, max(0.1, float(grouped.churn_rate.max()) * 1.2))
            line = alt.Chart(grouped).mark_line(point=alt.OverlayMarkDef(size=55, color=STEEL), strokeWidth=2.5, color=STEEL).encode(
                x=alt.X("service_count:Q", title="增值服务数", axis=alt.Axis(tickMinStep=1)),
                y=alt.Y(
                    "churn_rate:Q",
                    title="流失率",
                    scale=alt.Scale(domain=[0, service_y_max]),
                    axis=alt.Axis(format="%"),
                ),
                tooltip=[
                    alt.Tooltip("service_count:Q", title="增值服务数"),
                    alt.Tooltip("customers:Q", title="客户数", format=","),
                    alt.Tooltip("churn_rate:Q", title="流失率", format=".1%"),
                ],
            )
            pts_lbl = alt.Chart(grouped).mark_text(dy=-11, dx=3, fontSize=10.5, color=LABEL_INK).encode(
                x="service_count:Q", y="churn_rate:Q", text=alt.Text("churn_rate:Q", format=".0%"),
            )
            st.altair_chart(style_chart(line + pts_lbl), width="stretch", height=265)
        else:
            localized = service.groupby(["network_type", "tech_support"], as_index=False).agg(
                customers=("customers", "sum"), churned=("churned", "sum"),
            )
            localized["churn_rate"] = localized.churned / localized.customers
            localized["网络类型"] = localized.network_type.map(lambda value: localize_segment(value, "network_type"))
            localized["技术支持"] = localized.tech_support.map(lambda value: localize_segment(value, "tech_support"))
            bar_y_max = min(1.0, max(0.1, float(localized.churn_rate.max()) * 1.2))
            chart = alt.Chart(localized).mark_bar(cornerRadiusEnd=3).encode(
                x=alt.X("网络类型:N", title="网络类型", axis=alt.Axis(labelAngle=0)),
                y=alt.Y(
                    "churn_rate:Q",
                    title="流失率",
                    stack=None,
                    scale=alt.Scale(domain=[0, bar_y_max]),
                    axis=alt.Axis(format="%"),
                ),
                color=alt.Color(
                    "技术支持:N",
                    title="技术支持",
                    scale=alt.Scale(domain=["未开通", "已开通", "无网络服务"], range=[RISK, STEEL, OCHRE]),
                ),
                xOffset="技术支持:N",
                tooltip=[
                    alt.Tooltip("网络类型:N", title="网络类型"),
                    alt.Tooltip("技术支持:N", title="技术支持"),
                    alt.Tooltip("customers:Q", title="客户数", format=","),
                    alt.Tooltip("churn_rate:Q", title="流失率", format=".1%"),
                ],
            )
            st.altair_chart(style_chart(chart), width="stretch", height=265)

    curve = load_data("05_tenure_curve")
    with right, st.container(border=True, key="card_curve"):
        section_title("在网时长曲线", "早期长约单月 N < 10")
        curve_mode = st.radio(
            "在网时长曲线", ["3月滑动均值", "原始点"],
            horizontal=True, key="tenure_curve_mode", label_visibility="collapsed",
        )
        visible_curve = curve.sort_values(["contract", "tenure"]).copy()
        visible_curve["合同"] = visible_curve.contract.map(localize_segment)
        if curve_mode == "3月滑动均值":
            visible_curve["churn_rate"] = visible_curve.groupby("contract", observed=True).churn_rate.transform(
                lambda values: values.rolling(3, min_periods=1, center=True).mean()
            )
        line = alt.Chart(visible_curve).mark_line(point=curve_mode == "原始点", strokeWidth=2.3).encode(
            x=alt.X("tenure:Q", title="在网月数", axis=alt.Axis(tickMinStep=12)),
            y=alt.Y("churn_rate:Q", title="流失率", axis=alt.Axis(format="%")),
            color=alt.Color(
                "合同:N",
                title=None,
                scale=alt.Scale(domain=["月付", "一年", "两年"], range=[RISK, STEEL, SAGE]),
            ),
            tooltip=[
                alt.Tooltip("合同:N", title="合同类型"),
                alt.Tooltip("tenure:Q", title="在网月数"),
                alt.Tooltip("customers:Q", title="客户数", format=","),
                alt.Tooltip("churn_rate:Q", title="流失率", format=".1%"),
            ],
        )
        st.altair_chart(style_chart(line), width="stretch", height=265)

elif page == "价值风险矩阵":
    median_fee = float(summary["monthly_fee_median"])
    train_rate = float(summary["training_churn_rate"])
    page_header(
        "价值风险矩阵",
        f"按训练集月费中位数（{money(median_fee)}）与流失率（{train_rate:.1%}）切分四象限。",
    )
    matrix = load_data("07_value_risk_matrix").copy()
    color_map = {"高价值高风险": RISK, "低价值高风险": OCHRE, "高价值低风险": STEEL, "低价值低风险": SAGE}
    rows = matrix.set_index("quadrant")
    quadrant_metrics = []
    for name in color_map:
        row = rows.loc[name]
        note = f"流失率 {row.churn_rate:.1%} · 敞口 {money(row.churned_mrr, 0)}"
        tone = "risk" if name == "高价值高风险" else "neutral"
        quadrant_metrics.append((name, f"{int(row.customers):,} 人", note, tone))
    metric_row(quadrant_metrics, key="quadrant_metrics")

    left, right = st.columns([1.02, 1.08], gap="medium")
    with left, st.container(border=True, key="card_matrix_scatter"):
        section_title("价值风险四象限", "气泡大小 = 月费敞口")
        matrix["象限名称"] = matrix.quadrant
        x_min = max(0.0, min(float(matrix.avg_monthly_charge.min()), median_fee) - 15.0)
        x_max = max(float(matrix.avg_monthly_charge.max()), median_fee) + 15.0
        y_max = min(1.0, max(0.2, max(float(matrix.churn_rate.max()), train_rate) * 1.22))
        points = alt.Chart(matrix).mark_circle(opacity=0.88, stroke=SURFACE, strokeWidth=2).encode(
            x=alt.X("avg_monthly_charge:Q", title="分群平均月费（USD）", scale=alt.Scale(domain=[x_min, x_max])),
            y=alt.Y("churn_rate:Q", title="分群流失率", axis=alt.Axis(format="%"), scale=alt.Scale(domain=[0, y_max])),
            size=alt.Size("churned_mrr:Q", title="月费敞口", scale=alt.Scale(range=[260, 1750])),
            color=alt.Color(
                "象限名称:N",
                scale=alt.Scale(domain=list(color_map), range=list(color_map.values())),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("象限名称:N", title="象限"),
                alt.Tooltip("customers:Q", title="客户数", format=","),
                alt.Tooltip("avg_monthly_charge:Q", title="平均月费", format="$,.2f"),
                alt.Tooltip("churn_rate:Q", title="流失率", format=".1%"),
                alt.Tooltip("churned_mrr:Q", title="月费敞口", format="$,.2f"),
            ],
        )
        names = alt.Chart(matrix).mark_text(
            align="center", dx=0,
            dy=alt.ExprRef(expr="datum.quadrant === '高价值高风险' ? -28 : -17"),
            fontSize=11.5, fontWeight=600, color=INK,
        ).encode(x="avg_monthly_charge:Q", y="churn_rate:Q", text="象限名称:N")
        x_rule = alt.Chart(pd.DataFrame({"x": [median_fee]})).mark_rule(strokeDash=[4, 4], color="#9CA3AF").encode(x="x:Q")
        y_rule = alt.Chart(pd.DataFrame({"y": [train_rate]})).mark_rule(strokeDash=[4, 4], color="#9CA3AF").encode(y="y:Q")
        x_label = alt.Chart(
            pd.DataFrame({"x": [median_fee], "y": [y_max * 0.95], "label": [f"月费中位数 {money(median_fee)}"]})
        ).mark_text(align="right", dx=-6, color=MUTED, fontSize=10.5).encode(x="x:Q", y="y:Q", text="label:N")
        y_label = alt.Chart(
            pd.DataFrame({"x": [x_min + 2.0], "y": [train_rate], "label": [f"基线 {train_rate:.1%}"]})
        ).mark_text(align="left", dx=3, dy=-7, color=MUTED, fontSize=10.5).encode(x="x:Q", y="y:Q", text="label:N")
        st.altair_chart(style_chart(x_rule + y_rule + points + names + x_label + y_label), width="stretch", height=320)

    pareto = load_data("06_pareto_exposure")
    segment_data = load_data("02_segment_churn")
    with right, st.container(border=True, key="card_pareto"):
        section_title("月费敞口帕累托", "累计占比曲线")
        view = st.radio(
            "帕累托口径", ["合同 × 在网分段（主口径）", "按单维度查看"],
            horizontal=True, key="pareto_view", label_visibility="collapsed",
        )
        dimension = "合同 × 在网分段（主口径）"
        if view == "按单维度查看":
            dimension = st.selectbox("选择维度", list(segment_data.dimension.unique()), key="pareto_dimension")
        selected_pareto = pareto_view_data(pareto, segment_data, dimension)
        pareto_order = selected_pareto["segment_name"].tolist()
        x_scale = alt.Scale(domain=pareto_order)
        bars = alt.Chart(selected_pareto).mark_bar(cornerRadiusEnd=2).encode(
            x=alt.X(
                "segment_name:N",
                scale=x_scale,
                sort=pareto_order,
                title=None,
                axis=alt.Axis(labelAngle=-35, labelOverlap=False, labelFontSize=10),
            ),
            y=alt.Y("churned_mrr:Q", title="月费敞口（USD）", axis=alt.Axis(format="$~s")),
            color=alt.Color(
                "焦点分段:N",
                scale=alt.Scale(domain=["前 80% 敞口", "长尾分段"], range=[STEEL, STEEL_LIGHT]),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("segment_name:N", title="分群"),
                alt.Tooltip("customers:Q", title="客户数", format=","),
                alt.Tooltip("churned_mrr:Q", title="月费敞口", format="$,.2f"),
                alt.Tooltip("cumulative_share:Q", title="累计占比", format=".1%"),
            ],
        )
        cum = alt.Chart(selected_pareto).mark_line(
            point=alt.OverlayMarkDef(size=35, color=RISK), color=RISK, strokeWidth=2,
        ).encode(
            x=alt.X("segment_name:N", scale=x_scale, sort=pareto_order),
            y=alt.Y(
                "cumulative_share:Q",
                title="累计占比",
                scale=alt.Scale(domain=[0, 1.05]),
                axis=alt.Axis(format="%"),
            ),
        )
        threshold = alt.Chart(pd.DataFrame({"y": [0.8]})).mark_rule(color=LABEL_INK, strokeDash=[4, 4]).encode(y="y:Q")
        threshold_label = alt.Chart(
            pd.DataFrame({"segment_name": [pareto_order[-1]], "y": [0.8], "label": ["80%"]})
        ).mark_text(align="right", dy=-6, color=LABEL_INK, fontSize=10.5).encode(
            x=alt.X("segment_name:N", scale=x_scale, sort=pareto_order), y="y:Q", text="label:N",
        )
        layered = alt.layer(bars, alt.layer(cum, threshold, threshold_label)).resolve_scale(
            x="shared", y="independent",
        )
        st.altair_chart(style_chart(layered), width="stretch", height=295)

    with st.container(border=True, key="card_pareto_table"):
        section_title("敞口明细", f"前 {len(selected_pareto)} 项")
        st.dataframe(
            selected_pareto[["segment_name", "customers", "churned", "churned_mrr", "cumulative_share"]].rename(columns={
                "segment_name": "分群", "customers": "客户数", "churned": "流失人数",
                "churned_mrr": "月费敞口", "cumulative_share": "累计占比",
            }),
            hide_index=True,
            width="stretch",
            column_config={
                "客户数": st.column_config.NumberColumn(format="localized"),
                "流失人数": st.column_config.NumberColumn(format="localized"),
                "月费敞口": st.column_config.NumberColumn(format="dollar"),
                "累计占比": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1, color=STEEL),
            },
        )

elif page == "挽留测算":
    page_header(
        "挽留测算",
        "分层 8:2 留出集命中对照；收益参数均为情景假设，非实测。",
    )
    capacities = load_data("campaign_capacity")
    scenarios = load_data("campaign_scenarios")

    with st.container(border=True, key="panel_campaign_params"):
        section_title("测算参数")
        a, b, c, d = st.columns(4, gap="medium")
        capacity = a.select_slider(
            "触达容量", options=sorted(capacities.capacity.unique()), value=0.1, format_func=lambda v: f"{v:.0%}",
        )
        cost = b.select_slider(
            "单次触达成本", options=sorted(scenarios.contact_cost.unique()), value=50, format_func=money,
        )
        success = c.select_slider(
            "成功率假设", options=sorted(scenarios.success_rate.unique()), value=0.3, format_func=lambda v: f"{v:.0%}",
        )
        months = d.select_slider(
            "留存月数假设", options=RETAIN_MONTHS_OPTIONS, value=DEFAULT_RETAIN_MONTHS, format_func=lambda v: f"{v} 月",
        )

    selected = capacities.loc[np.isclose(capacities.capacity, capacity)].copy()
    rule = selected.loc[selected.method.eq("分组规则")].iloc[0]
    random_hits = float(selected.loc[selected.method.eq("随机选择期望"), "hits"].iloc[0])
    arpu = float(summary["training_arpu"])
    current = scenarios.loc[
        np.isclose(scenarios.capacity, capacity) & scenarios.contact_cost.eq(cost)
        & np.isclose(scenarios.success_rate, success) & scenarios.retain_months.eq(months)
    ].iloc[0]
    net = float(current.net_value)
    investment = float(rule.selected) * cost
    net_tone = "risk" if net < 0 else "positive"
    metric_row([
        ("预计命中人数（分组规则）", f"{rule.hits:,.0f}", f"留出集触达 {int(rule.selected):,} 人", "neutral"),
        ("相比随机多命中（分组规则）", f"{rule.hits - random_hits:+,.1f}", f"Lift {rule.lift:.2f}×", "positive"),
        ("情景净收益（分组规则）", money(net, 0), f"触达成本 {money(investment, 0)}", net_tone),
        ("情景 ROI（分组规则）", f"{net / investment:.1%}", "净收益 / 触达成本", net_tone),
    ], key="campaign_kpi")
    campaign_caption = (
        "以上 KPI 均基于**分组规则**（留出集情景假设，非最优模型或外呼名单）："
        f"主口径净收益 = 命中数 × 成功率 × 训练集 ARPU（{md_money(arpu)}）× 留存月数 − 触达人数 × 成本（当前 {md_money(net)}）。"
    )
    if "hit_avg_monthly_charge" in current and pd.notna(current["hit_avg_monthly_charge"]):
        hit_fee = float(current["hit_avg_monthly_charge"])
        ref_net = float(current["reference_net_value"])
        ref_roi = float(current["reference_roi"])
        campaign_caption += (
            f" 对照：该情景命中客群实际平均月费为 {md_money(hit_fee)}，"
            f"按实际月费估算的参考净收益为 {md_money(ref_net)}（参考 ROI {ref_roi:.1%}）。"
        )
    st.caption(campaign_caption)

    left, right = st.columns([1.0, 1.12], gap="medium")
    with left, st.container(border=True, key="card_campaign_rank"):
        section_title("五种排序命中率", f"容量 {capacity:.0%}")
        chart_data = selected.copy()
        chart_data["方法"] = chart_data.method.astype(str)
        chart_data = chart_data.sort_values("hit_rate", ascending=False)
        order = chart_data["方法"].tolist()
        colors = {LOGIT: STEEL, EXPECTED_MRR: "#35668C", RULE: SLATE, EXPERIENCE: OCHRE, RANDOM: OCHRE_SOFT}
        hit_max = min(1.0, max(0.1, float(chart_data.hit_rate.max()) * 1.18))
        base_rank = alt.Chart(chart_data).encode(
            x=alt.X("hit_rate:Q", title="命中率", scale=alt.Scale(domain=[0, hit_max]), axis=alt.Axis(format="%")),
            y=alt.Y("方法:N", sort=order, title=None),
        )
        bars = base_rank.mark_bar(size=20, cornerRadiusEnd=3).encode(
            color=alt.Color(
                "方法:N",
                scale=alt.Scale(domain=list(METHODS), range=[colors[name] for name in METHODS]),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("方法:N", title="方法"),
                alt.Tooltip("selected:Q", title="触达人数", format=","),
                alt.Tooltip("hits:Q", title="命中人数", format=".1f"),
                alt.Tooltip("hit_rate:Q", title="命中率", format=".1%"),
            ],
        )
        rank_lbl = base_rank.mark_text(align="left", dx=5, fontSize=11.5, color=INK).encode(
            text=alt.Text("hit_rate:Q", format=".1%"),
        )
        st.altair_chart(style_chart(bars + rank_lbl), width="stretch", height=235)

    with right, st.container(border=True, key="card_campaign_heat"):
        section_title("净收益情景敏感性", f"留存 {months} 月")
        grid = campaign_heatmap_data(scenarios, capacity, months)
        grid["成本标签"] = grid.contact_cost.map(lambda v: money(v, 0))
        grid["成功率标签"] = grid.success_rate.map(lambda v: f"{v:.0%}")
        cost_order = [money(v, 0) for v in sorted(grid.contact_cost.unique())]
        rate_order = [f"{v:.0%}" for v in sorted(grid.success_rate.unique(), reverse=True)]
        negative = grid["实时净收益"].min() < 0
        scale = (
            alt.Scale(domainMid=0, range=[RISK, "#FAF8F5", STEEL])
            if negative
            else alt.Scale(range=["#F4F2EE", "#CBD9E6", "#6A90B3", STEEL])
        )
        heat = alt.Chart(grid).mark_rect(stroke=SURFACE, strokeWidth=2, cornerRadius=2).encode(
            x=alt.X("成本标签:N", sort=cost_order, title="单次触达成本（USD）", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("成功率标签:N", sort=rate_order, title="成功率假设"),
            color=alt.Color("实时净收益:Q", title="净收益", scale=scale),
            tooltip=[
                alt.Tooltip("contact_cost:Q", title="单次成本", format="$,.2f"),
                alt.Tooltip("success_rate:Q", title="成功率", format=".0%"),
                alt.Tooltip("实时净收益:Q", title="净收益", format="$,.2f"),
            ],
        )
        low, high = grid["实时净收益"].agg(["min", "max"])
        net_val = alt.datum["实时净收益"]
        dark_cell = ((net_val < low * 0.62) | (net_val > high * 0.62)) if negative else net_val > low + (high - low) * 0.58
        labels = alt.Chart(grid).mark_text(fontSize=11, fontWeight=500).encode(
            x=alt.X("成本标签:N", sort=cost_order),
            y=alt.Y("成功率标签:N", sort=rate_order),
            color=alt.condition(dark_cell, alt.value("#FFFFFF"), alt.value(INK)),
            text="收益标签:N",
        )
        st.altair_chart(style_chart(heat + labels, legend_orient="right"), width="stretch", height=235)

    with st.container(border=True, key="card_campaign_ops"):
        tab_out, tab_metrics, tab_all = st.tabs(["在网外呼排期", "排序评估指标", "全量情景明细"])
        with tab_out:
            outbound = load_optional_data("outbound_call_list")
            if outbound is None:
                st.info("未找到 `outputs/outbound_call_list.csv`，请先运行 `python run_analysis.py` 生成。")
            else:
                st.caption(f"共 {len(outbound):,} 名在网客户，按期望月费敞口降序，预览前 20 名。")
                outbound_preview = outbound.head(20).copy()
                outbound_preview["Contract"] = outbound_preview.Contract.map(localize_segment)
                st.dataframe(
                    outbound_preview.rename(columns={
                        "priority_rank": "优先级", "customerID": "客户编号", "risk_prob": "估计流失概率",
                        "risk_tier": "风险等级", "MonthlyCharges": "月费", "expected_mrr_at_risk": "期望月费敞口",
                        "Contract": "合同类型", "tenure_segment": "在网分段", "recommended_action": "建议动作",
                    }),
                    hide_index=True,
                    width="stretch",
                    column_config={
                        "优先级": st.column_config.NumberColumn(format="%d", width="small"),
                        "估计流失概率": st.column_config.ProgressColumn(
                            format="percent", min_value=0, max_value=1, color=RISK,
                        ),
                        "月费": st.column_config.NumberColumn(format="dollar"),
                        "期望月费敞口": st.column_config.NumberColumn(format="dollar"),
                    },
                )
                outbound_path = OUT / "outbound_call_list.csv"
                if outbound_path.exists():
                    st.download_button(
                        "下载完整外呼名单 CSV", outbound_path.read_bytes(),
                        "outbound_call_list.csv", "text/csv", on_click="ignore", icon=":material/download:",
                    )
        with tab_metrics:
            st.caption("PR-AUC 为平均精确率；随机行取理论期望；月费覆盖按留出集已流失客户算。")
            columns = {
                "method": "排序方法", "selected": "触达人数", "hits": "命中人数", "hit_rate": "命中率",
                "lift": "Lift", "roc_auc": "ROC-AUC", "pr_auc": "PR-AUC",
                "covered_churn_mrr": "覆盖流失月费", "covered_churn_mrr_share": "覆盖流失月费占比",
            }
            if "hit_avg_monthly_charge" in selected.columns:
                columns["hit_avg_monthly_charge"] = "命中均月费"
            ordered = selected.copy()
            ordered["method"] = pd.Categorical(ordered.method, list(METHODS), ordered=True)
            ordered = ordered.sort_values("method")
            col_cfg = {
                "触达人数": st.column_config.NumberColumn(format="localized"),
                "命中人数": st.column_config.NumberColumn(format="%.1f"),
                "命中率": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1, color=STEEL),
                "覆盖流失月费占比": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1, color=SLATE),
                "覆盖流失月费": st.column_config.NumberColumn(format="dollar"),
                **{key: st.column_config.NumberColumn(format="%.3f") for key in ("Lift", "ROC-AUC", "PR-AUC")},
            }
            if "命中均月费" in columns.values():
                col_cfg["命中均月费"] = st.column_config.NumberColumn(format="dollar")
            st.dataframe(
                ordered[list(columns)].rename(columns=columns),
                hide_index=True,
                width="stretch",
                column_config=col_cfg,
            )
        with tab_all:
            scen_columns = {
                "capacity": "触达容量", "contact_cost": "触达成本", "success_rate": "成功率",
                "retain_months": "留存月数", "selected": "触达人数", "expected_retained": "预计留存人数",
                "expected_value": "预计毛收益", "net_value": "净收益",
            }
            scen_cfg = {
                "触达容量": st.column_config.NumberColumn(format="percent"),
                "触达成本": st.column_config.NumberColumn(format="dollar"),
                "成功率": st.column_config.NumberColumn(format="percent"),
                "留存月数": st.column_config.NumberColumn(format="%d 月"),
                "触达人数": st.column_config.NumberColumn(format="localized"),
                "预计留存人数": st.column_config.NumberColumn(format="%.1f"),
                "预计毛收益": st.column_config.NumberColumn(format="dollar"),
                "净收益": st.column_config.NumberColumn(format="dollar"),
            }
            if "hit_avg_monthly_charge" in scenarios.columns:
                scen_columns.update({
                    "hit_avg_monthly_charge": "命中均月费",
                    "reference_net_value": "参考净收益",
                    "reference_roi": "参考 ROI",
                })
                scen_cfg.update({
                    "命中均月费": st.column_config.NumberColumn(format="dollar"),
                    "参考净收益": st.column_config.NumberColumn(format="dollar"),
                    "参考 ROI": st.column_config.NumberColumn(format="percent"),
                })
            st.dataframe(
                scenarios[list(scen_columns)].rename(columns=scen_columns),
                hide_index=True,
                width="stretch",
                column_config=scen_cfg,
            )

elif page == "实验设计":
    page_header(
        "实验设计",
        "按历史基线算双比例检验样本量；正式实验基线以回传为准。",
    )
    samples = summary["sample_sizes"]
    high_value_rate = samples["baseline_churn_rate"]
    overall_rate = summary["churn_rate"]
    eligible_n = samples["eligible_customers"]
    eligible_cap = samples["eligible_per_group"]
    overall_active_n = int(summary["customers"] - summary["churned"])
    overall_active_cap = overall_active_n // 2
    high_label, overall_label = f"高价值高风险实测（{high_value_rate:.1%}）", f"整体（{overall_rate:.1%}）"

    with st.container(border=True, key="panel_exp_params"):
        section_title("规划参数", "双侧检验，1:1 分组")
        mode = st.radio("基线预设", [high_label, overall_label, "自定义"], horizontal=True, key="baseline_mode")
        if mode.startswith("高价值"):
            baseline = high_value_rate
            pool_n, cap, pool_label = eligible_n, eligible_cap, "高价值高风险在网池"
        elif mode.startswith("整体"):
            baseline = float(overall_rate)
            pool_n, cap, pool_label = overall_active_n, overall_active_cap, "全量在网池"
        else:
            baseline = st.number_input(
                "自定义基线", min_value=0.01, max_value=0.99, value=high_value_rate,
                step=0.01, format="%.3f", key="baseline_custom",
            )
            pool_n, cap, pool_label = eligible_n, eligible_cap, "参考高价值高风险在网池"
        mde_col, alpha_col, power_col = st.columns([1.4, 1, 1], gap="medium")
        mde = mde_col.select_slider("最小可检测效应（百分点）", options=list(range(2, 16)), value=5, key="mde_pp")
        alpha = alpha_col.selectbox("显著性水平 α", [0.05, 0.01], format_func=lambda v: f"{v:.2f}", key="alpha")
        power = power_col.selectbox("检验功效", [0.80, 0.90], format_func=lambda v: f"{v:.2f}", key="power")
        st.caption(
            f"高价值高风险历史 {samples['historical_customers']:,} 人（{samples['historical_per_group']:,}/组），"
            f"在网 {eligible_n:,} 人（{eligible_cap:,}/组）；"
            f"全量在网 {overall_active_n:,} 人（{overall_active_cap:,}/组）。"
        )

    if baseline <= mde / 100:
        st.warning("最小可检测效应必须小于基线流失率，请调低效应或提高基线。")
    else:
        if mode == high_label and (alpha, power) == (0.05, 0.8) and mde in (5, 8):
            each = samples[f"mde_{mde}pp_per_group"]
        else:
            each = sample_size_two_proportions(baseline, baseline - mde / 100, alpha, power)
        feasible = each <= cap
        feas_tone = "positive" if feasible else "risk"
        feas_note = f"每组{'余量' if feasible else '缺口'} {abs(cap - each):,} 人"
        metric_row([
            ("每组所需样本量", f"{each:,}", f"α = {alpha:.2f} · power = {power:.2f}", "neutral"),
            ("实验总样本量", f"{each * 2:,}", f"MDE {mde} 个百分点", "neutral"),
            ("在网每组可用上限", f"{cap:,}", f"{pool_label}共 {pool_n:,} 人", "neutral"),
            ("可行性判断", "可行" if feasible else "不足", feas_note, feas_tone),
        ], key="exp_kpi")

        with st.container(border=True, key="card_mde_curve"):
            section_title("MDE 与样本量曲线", f"{pool_label}每组上限 {cap:,} 人")
            effects = [effect for effect in range(2, 16) if effect / 100 < baseline]
            curve = pd.DataFrame({
                "MDE（百分点）": effects,
                "每组所需样本量": [sample_size_two_proportions(baseline, baseline - v / 100, alpha, power) for v in effects],
            })
            area = alt.Chart(curve).mark_area(color=STEEL, opacity=0.07).encode(
                x=alt.X("MDE（百分点）:Q"), y=alt.Y("每组所需样本量:Q"),
            )
            line = alt.Chart(curve).mark_line(
                point=alt.OverlayMarkDef(size=45, color=STEEL), color=STEEL, strokeWidth=2.5,
            ).encode(
                x=alt.X("MDE（百分点）:Q", title="最小可检测效应（百分点）", axis=alt.Axis(tickMinStep=1)),
                y=alt.Y("每组所需样本量:Q", title="每组所需样本量"),
                tooltip=[
                    alt.Tooltip("MDE（百分点）:Q", title="MDE（pp）"),
                    alt.Tooltip("每组所需样本量:Q", title="每组样本量", format=","),
                ],
            )
            limit = alt.Chart(pd.DataFrame({"n": [cap]})).mark_rule(color=RISK, strokeDash=[5, 4]).encode(y="n:Q")
            limit_lbl = alt.Chart(
                pd.DataFrame({"MDE（百分点）": [max(effects)], "每组所需样本量": [cap]})
            ).mark_text(align="right", dy=-7, color=RISK, fontSize=11, fontWeight=500).encode(
                x="MDE（百分点）:Q", y="每组所需样本量:Q", text=alt.value(f"{pool_label}每组上限 {cap:,}"),
            )
            st.altair_chart(style_chart(area + line + limit + limit_lbl), width="stretch", height=265)

    assignment = load_optional_data("ab_assignment")
    with st.container(border=True, key="card_exp_ops"):
        tab_balance, tab_eval = st.tabs(["分组方案与均衡检验", "实验回传复盘评估器"])
        with tab_balance:
            if assignment is None:
                st.info("未找到 `outputs/ab_assignment.csv`，请先运行 `python run_analysis.py` 生成。")
            else:
                counts = assignment.arm.value_counts()
                seed = summary["metadata"]["seed"]
                st.caption(
                    f"按合同 × 在网分段随机分（种子 {seed}）："
                    f"对照 {counts.get(CONTROL, 0):,} 人，实验 {counts.get(TREATMENT, 0):,} 人。"
                    "常量列无法做卡方，p 值留空。"
                )
                balance = load_optional_data("ab_balance")
                if balance is None:
                    st.info("未找到 `outputs/ab_balance.csv`，请先运行 `python run_analysis.py` 生成。")
                else:
                    balance = balance.rename(columns={
                        "covariate": "协变量", "test": "检验方法", "smd": "标准化均差", "p_value": "p 值",
                    })
                    st.dataframe(
                        balance,
                        hide_index=True,
                        width="stretch",
                        column_config={
                            "标准化均差": st.column_config.NumberColumn(format="%.4f"),
                            "p 值": st.column_config.NumberColumn(format="%.4f"),
                        },
                    )
                assignment_path = OUT / "ab_assignment.csv"
                if assignment_path.exists():
                    st.download_button(
                        "下载随机分组 CSV", assignment_path.read_bytes(),
                        "ab_assignment.csv", "text/csv", on_click="ignore", icon=":material/download:",
                    )
        with tab_eval:
            if assignment is None:
                st.info("未找到 `outputs/ab_assignment.csv`，请先运行 `python run_analysis.py` 生成分组清单后再复盘。")
            else:
                ret_mode = st.radio("回传来源", ["内置模拟", "上传 CSV"], horizontal=True, key="return_source")
                st.caption(
                    "内置模拟仅作试算（默认高危池 52.8% 对照 / 44.8% 实验）。"
                    "支持已分组客户子集回传以检测缺失与 SRM（禁止重复或未知客户编号）；"
                    "按 ITT 口径统计，列名：" + " / ".join(RESULT_COLUMNS) + "。"
                )
                try:
                    if ret_mode == "内置模拟":
                        returns = simulate_returns(assignment)
                        st.download_button(
                            "下载模拟回传模板 CSV", returns.to_csv(index=False).encode("utf-8-sig"),
                            "ab_returns_template.csv", "text/csv", on_click="ignore", icon=":material/download:",
                        )
                    else:
                        uploaded = st.file_uploader("上传实验回传 CSV", type="csv", max_upload_size=5)
                        returns = pd.read_csv(uploaded, dtype={"customerID": "string"}) if uploaded is not None else None
                    if returns is not None:
                        outcome = evaluate_experiment(assignment, returns)
                        rows, warnings = format_experiment_evaluation(outcome)
                        if warnings:
                            st.warning(" ".join(warnings), icon=":material/warning:")
                        st.dataframe(pd.DataFrame(rows, columns=["指标", "结果"]), hide_index=True, width="stretch")
                except (ValueError, UnicodeError) as exc:
                    st.error(f"无法计算回传结果。{exc}")

elif page == "AI 流失诊断":
    settings = load_settings()
    evidence = diagnosis_evidence(summary)
    page_header(
        "AI 流失诊断",
        "基于脱敏汇总指标做解读，不传客户明细。",
    )
    if settings.enabled:
        dot_cls = "online"
        engine_desc = f"在线模型（{escape(settings.model)}）· 仅传脱敏汇总"
    else:
        dot_cls = "offline"
        engine_desc = "离线摘要模式 · 未配接口，数据留本地"
    st.html(f'<div class="engine-status"><span class="status-dot {dot_cls}"></span><span>{engine_desc}</span></div>')

    with st.expander("本次发送的脱敏摘要"):
        preview = [{"主题": topic, "脱敏汇总": fact} for topic, facts in evidence.items() for fact in facts]
        st.dataframe(
            preview,
            hide_index=True,
            width="stretch",
            column_config={
                "主题": st.column_config.TextColumn(width="small"),
                "脱敏汇总": st.column_config.TextColumn(width="large"),
            },
        )
        st.caption("生成时仅发送当前问题和上表，勿填个人信息或密钥。")

    st.session_state.setdefault("diagnosis_question", QUESTIONS[0])

    def select_preset(question: str) -> None:
        st.session_state["diagnosis_question"] = question

    selected_question = st.session_state["diagnosis_question"]
    active_idx = QUESTIONS.index(selected_question) if selected_question in QUESTIONS else -1
    if active_idx >= 0:
        st.html(
            f"""<style>
            .st-key-diagnosis_preset_{active_idx} button {{
                background: #EDF2F7 !important;
                border-color: {STEEL} !important;
                border-left: 3px solid {STEEL} !important;
                font-weight: 500 !important;
                color: {STEEL} !important;
            }}
            </style>"""
        )

    with st.container(border=True, key="card_ai_workbench"):
        section_title("常用问题", "点选只填入，不自动生成")
        for row_start in range(0, len(QUESTIONS), 2):
            for offset, (column, preset) in enumerate(zip(st.columns(2, gap="small"), QUESTIONS[row_start:row_start + 2])):
                idx = row_start + offset
                column.button(
                    preset,
                    type="secondary",
                    width="stretch",
                    key=f"diagnosis_preset_{idx}",
                    on_click=select_preset,
                    args=(preset,),
                )
        st.caption(f"当前已选问题：{selected_question}")
        question = st.text_input("自定义提问", key="diagnosis_question", max_chars=300).strip()
        if st.button("生成 AI 诊断", type="primary", disabled=not question, key="generate_ai_diagnosis"):
            with st.spinner("正在生成诊断...", show_time=True):
                st.session_state["diagnosis_answer"] = (question, diagnose(question, evidence, settings))

    previous_question, answer = st.session_state.get("diagnosis_answer", ("", None))
    if answer is not None and previous_question == question:
        if answer.status == "在线诊断":
            source_label = f"在线模型生成 · {settings.model}"
        elif answer.status == "离线摘要":
            source_label = "本地离线摘要（未配置在线接口）"
        else:
            source_label = "本地降级摘要 · 在线结果不可用"
            st.warning(
                "在线模型调用失败或返回内容未通过安全校验，已自动降级为本地汇总摘要。",
                icon=":material/warning:",
            )
        paragraphs = "".join(f"<p>{escape(part)}</p>" for part in answer.text.split("\n\n"))
        st.html(
            f'<section class="diagnosis-answer">'
            f'<div class="diagnosis-kicker">{escape(source_label)}</div>'
            f"{paragraphs}</section>"
        )
