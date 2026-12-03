import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).resolve().parent
s = json.loads((ROOT / "outputs" / "summary.json").read_text(encoding="utf-8"))
env = Environment(loader=FileSystemLoader(str(ROOT)), autoescape=False)
for template, target, context in [
    ("README.md.j2", ROOT / "README.md", {"s": s}),
    ("docs/面试讲稿.md.j2", ROOT / "docs" / "面试讲稿.md", {"s": s}),
    ("docs/指标口径.md.j2", ROOT / "docs" / "指标口径.md", {"fill_count": s["dataset"]["totalcharges_blank_filled"]}),
    ("docs/挽留实验设计.md.j2", ROOT / "docs" / "挽留实验设计.md", {"s": s}),
]:
    target.write_text(env.get_template(template).render(**context), encoding="utf-8")
