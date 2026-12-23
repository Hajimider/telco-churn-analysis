from pathlib import Path

from streamlit.testing.v1 import AppTest

from telco_da import ai_assistant, experiment
from telco_da.ai_assistant import QUESTIONS, AISettings, _valid_text, diagnose, local_diagnosis
from telco_da.experiment import CONTROL

ROOT = Path(__file__).resolve().parents[1]


def run_page(page_index: int) -> AppTest:
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=60).run()
    app.session_state["page_navigation"] = ["总览", "分群诊断", "交叉与曲线", "价值风险矩阵", "挽留测算", "实验设计", "AI 流失诊断"][page_index]
    app.run()
    assert not app.exception
    return app


def test_dashboard_pages_and_copy_rules():
    source = (ROOT / "dashboard.py").read_text(encoding="utf-8")
    assert chr(165) not in source
    assert "use_container_width" not in source
    assert "$$" not in source
    assert not any(("delta_color=" + chr(34) + color + chr(34)) in source for color in ("off",))
    for page_index in range(7):
        app = run_page(page_index)
        assert len(app.title) == 1


def test_ai_offline_diagnosis_uses_local_summary():
    settings = AISettings("", "https://api.openai.com/v1", "", 30)
    evidence = {
        "高危客群": ["在网时长的流失率极差最大。", "全体客户流失率为 26.5%。 "],
        "月费敞口": ["前 4 个组合均为月付。"],
        "挽留测算": ["10% 容量下命中率为 69.5%。"],
        "实验设计": ["5pp 样本不足，8pp 可行。"],
    }

    result = diagnose("哪个维度影响流失？", evidence, settings)

    assert result.status == "离线摘要"
    assert 280 <= len("".join(result.text.split())) <= 400
    assert len(result.text.split("\n\n")) == 3
    assert not any(term in result.text for term in ("核心结论：", "数据依据：", "抓手", "闭环", "赋能", "痛点"))
    assert "在网时长的流失率极差最大；全体客户流失率为 26.5%。这些指标" in result.text

    exposure = local_diagnosis(QUESTIONS[1], evidence)
    assert "前 4 个组合均为月付" in exposure
    assert "0–6 月组" in exposure
    assert "敲口" not in exposure

    campaign = local_diagnosis(QUESTIONS[2], evidence)
    assert "10% 容量下命中率为 69.5%" in campaign
    assert "挭留" not in campaign


def test_online_text_validation_accepts_natural_response_and_rejects_unsafe_content():
    response = "这是一段自然撰写的分析。" * 60 + "样本 N < 30，OR > 1，p < 0.001。"

    assert _valid_text(response)
    assert _valid_text("字" * 80)
    assert _valid_text("字" * 1200)
    assert not _valid_text("字" * 79)
    assert not _valid_text("字" * 1201)
    assert not _valid_text(response + "<ImG src=x>")
    assert not _valid_text(response + "< / script>")
    assert not _valid_text(response + " https://example.com")
    assert not _valid_text(response + " sk-abcdefghijklmnop")
    assert not _valid_text(response + " 0.1234567")


def test_online_diagnosis_normalizes_markdown_headings(monkeypatch):
    body = "这是一段自然撰写的分析。" * 10
    response = f"# 留存判断\n{body}\n\n  ## 样本 N < 30"
    monkeypatch.setattr(ai_assistant, "_request_text", lambda *args: response)
    settings = AISettings("test-key", "https://example.com", "test-model", 30)

    result = diagnose(QUESTIONS[0], {}, settings)

    assert result.status == "在线诊断"
    assert result.text == f"留存判断\n{body}\n\n样本 N < 30"


def test_cross_service_radio_switches_to_aggregated_network_view():
    app = run_page(2)
    selector = next(radio for radio in app.radio if radio.key == 'service_view')
    selector.set_value(selector.options[1]).run()
    assert not app.exception
    assert selector.value == selector.options[1]


def test_campaign_and_experiment_controls_update_results():
    campaign = run_page(4)
    original = [metric.value for metric in campaign.metric]
    campaign.select_slider[0].set_value(0.2).run()
    campaign.select_slider[3].set_value(18).run()
    assert not campaign.exception
    assert [metric.value for metric in campaign.metric] != original

    experiment = run_page(5)
    original = [metric.value for metric in experiment.metric]
    experiment.select_slider[0].set_value(8).run()
    assert not experiment.exception
    assert [metric.value for metric in experiment.metric] != original


def test_preset_question_only_selects_until_generate_is_clicked(monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setenv("AI_MODEL", "test-model")
    monkeypatch.setenv("AI_BASE_URL", "file://invalid")
    app = run_page(6)

    app.button[1].click().run()

    assert not app.exception
    assert app.text_input[0].value == QUESTIONS[1]
    assert any(QUESTIONS[1] in caption.value for caption in app.caption if "当前已选问题" in caption.value)
    assert "diagnosis_answer" not in app.session_state

    app.button[-1].click().run()
    assert not app.exception
    question, answer = app.session_state["diagnosis_answer"]
    assert question == QUESTIONS[1]
    assert answer.status == "本地摘要 · 在线结果不可用"
    assert len(app.warning) == 1
    assert "降级" in app.warning[0].value
    assert "在线模型" in app.warning[0].value


def test_ai_experiment_diagnosis_reports_insufficient_active_pool():
    evidence = {
        "实验设计": [
            "高价值高风险象限历史有 2,025 人，实测流失率 52.8%。其中仍在网 955 人，1:1 分组每组最多 477 人。",
            "双侧显著性水平 5%、功效 80% 时，5pp 每组需 1,569 人，8pp 每组需 612 人。",
        ],
    }

    text = local_diagnosis(QUESTIONS[3], evidence)

    assert "8 个百分点可行" not in text
    assert "8pp 可行" not in text
    assert "477" in text
    assert "612" in text
    assert "不足" in text


def test_experiment_page_full_returns_have_no_srm_warning():
    app = run_page(5)
    assert any("子集回传" in caption.value and "禁止重复或未知客户编号" in caption.value for caption in app.caption)
    assert not app.warning
    eval_df = app.dataframe[-1].value
    metrics = dict(zip(eval_df["指标"], eval_df["结果"]))
    assert "100.0%" in metrics["回传完整率"]
    assert "缺失 0" in metrics["回传完整率"]
    assert "正常" in metrics["SRM 卡方 p 值"]


def test_experiment_page_partial_single_arm_drop_shows_srm_warning(monkeypatch):
    real_simulate = experiment.simulate_returns

    def dropped_control_returns(assignment, seed=42):
        returns = real_simulate(assignment, seed=seed)
        dropped_ids = assignment.loc[assignment.arm.eq(CONTROL), "customerID"].head(200)
        return returns.loc[~returns.customerID.isin(dropped_ids)].copy()

    monkeypatch.setattr(experiment, "simulate_returns", dropped_control_returns)
    app = run_page(5)

    assert not app.exception
    assert len(app.warning) == 1
    warning_text = app.warning[0].value
    assert "SRM" in warning_text
    assert "对照组缺失 200 人" in warning_text
    assert "实验组缺失 0 人" in warning_text
    assert "暂缓" in warning_text

    eval_df = app.dataframe[-1].value
    metrics = dict(zip(eval_df["指标"], eval_df["结果"]))
    assert "缺失 200" in metrics["回传完整率"]
    assert "缺失 200" in metrics["对照组流失率"]
    assert "缺失 0" in metrics["实验组流失率"]
    assert "告警" in metrics["SRM 卡方 p 值"]


def test_overview_page_dynamic_median_diff_and_customer_count():
    app = run_page(0)
    captions = [caption.value for caption in app.caption]
    assert any("$15.22" in text for text in captions)
    assert all("$15.23" not in text for text in captions)
    assert any("7,043" in text for text in [metric.value for metric in app.metric])


def test_segment_page_shows_fdr_adjusted_p_value():
    app = run_page(1)
    labels = [metric.label for metric in app.metric]
    assert "BH-FDR 校正 p 值" in labels
    assert any("原始卡方 p =" in caption.value for caption in app.caption)


def test_matrix_page_single_dim_pareto_is_localized():
    app = run_page(3)
    view_radio = next(radio for radio in app.radio if radio.key == "pareto_view")
    view_radio.set_value("按单维度查看").run()
    assert not app.exception

    dim_box = next(box for box in app.selectbox if box.key == "pareto_dimension")
    dim_box.set_value("合同类型").run()
    assert not app.exception
    contract_groups = set(app.dataframe[-1].value["分群"].astype(str))
    assert "Month-to-month" not in contract_groups
    assert "月付" in contract_groups

    dim_box = next(box for box in app.selectbox if box.key == "pareto_dimension")
    dim_box.set_value("网络类型").run()
    assert not app.exception
    net_groups = set(app.dataframe[-1].value["分群"].astype(str))
    assert "Fiber optic" not in net_groups
    assert "No" not in net_groups
    assert "无网络" in net_groups


def test_campaign_page_labels_rule_kpi_and_shows_reference_monthly_charge():
    app = run_page(4)
    labels = [metric.label for metric in app.metric]
    assert all("分组规则" in label for label in labels)
    captions = [caption.value for caption in app.caption]
    assert any("65.87" in text and "16,190.64" in text and "64.93" in text for text in captions)
    assert "命中均月费" in app.dataframe[1].value.columns
    assert "参考净收益" in app.dataframe[2].value.columns


def test_experiment_page_baseline_switch_updates_available_pool_cap():
    app = run_page(5)
    assert any(metric.value == "477" for metric in app.metric)

    baseline_radio = next(radio for radio in app.radio if radio.key == "baseline_mode")
    overall_option = next(opt for opt in baseline_radio.options if opt.startswith("整体"))
    baseline_radio.set_value(overall_option).run()

    assert not app.exception
    assert any(metric.value == "2,587" for metric in app.metric)
    assert any("全量在网池共 5,174 人" in caption.value for caption in app.caption)


def test_experiment_page_renders_stratified_inference_fields():
    app = run_page(5)
    eval_df = app.dataframe[-1].value
    metrics = dict(zip(eval_df["指标"], eval_df["结果"]))
    assert "分层 ITT 降幅（5 层）" in metrics
    assert "分层 Z 检验 p 值" in metrics
    assert "分层降幅 95% CI" in metrics


def test_format_experiment_evaluation_handles_legacy_outcome_dict():
    def legacy_eval(*args, **kwargs):
        return {
            "control_n": 100,
            "treatment_n": 100,
            "control_churn_rate": 0.50,
            "treatment_churn_rate": 0.42,
            "srm_chi2": 0.0,
            "srm_p_value": 1.0,
            "churn_reduction": 0.08,
            "z_statistic": 1.14,
            "p_value": 0.256,
            "ci_low": -0.058,
            "ci_high": 0.214,
            "incremental_revenue": 1600.0,
            "incremental_cost": 3000.0,
            "net_value": -1400.0,
            "roi": -0.467,
        }

    orig = experiment.evaluate_experiment
    experiment.evaluate_experiment = legacy_eval
    try:
        app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=60).run()
        app.session_state["page_navigation"] = "实验设计"
        app.run()
        assert not app.exception
        eval_df = app.dataframe[-1].value
        metrics = dict(zip(eval_df["指标"], eval_df["结果"]))
        assert "100.0%" in metrics["回传完整率"]
        assert "正常" in metrics["SRM 卡方 p 值"]
    finally:
        experiment.evaluate_experiment = orig
