import ast
import json
from pathlib import Path


def test_notebook_code_cells_parse_as_python():
    notebook = json.loads(Path("notebooks/01_telco_churn_eda_and_ab_test.ipynb").read_text(encoding="utf-8"))
    code_cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert code_cells
    for index, cell in enumerate(code_cells):
        ast.parse("".join(cell["source"]), filename=f"notebook-code-cell-{index}")
