import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
PAGES = ["总览", "分群诊断", "交叉与曲线", "价值风险矩阵", "挽留测算", "实验设计"]


def test_each_dashboard_page_runs():
    for page in PAGES:
        app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=30).run()
        assert not app.exception
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception


def test_template_outputs_match_summary():
    summary = json.loads((ROOT / "outputs" / "summary.json").read_text(encoding="utf-8"))
    report = (ROOT / "docs" / "业务分析报告.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    interview = (ROOT / "docs" / "面试讲稿.md").read_text(encoding="utf-8")
    assert "{{" not in report + readme + interview
    assert str(summary["dataset"]["customers"]) in report and str(summary["dataset"]["customers"]) in readme
    assert summary["strongest_dimension"]["name"] in report and summary["strongest_dimension"]["name"] in interview
    assert (ROOT / "outputs" / "telco_analysis.xlsx").exists()
