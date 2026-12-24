import csv
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HIVE_DIR = ROOT / "sql" / "hive"
POWERBI_DIR = ROOT / "powerbi"
OUTPUTS_DIR = ROOT / "outputs"

EXPECTED_HIVE_FILES = [
    "00_ddl_ods_dwd_ads.hql",
    "01_kpi_overview.hql",
    "02_segment_churn.hql",
    "03_cross_contract_tenure.hql",
    "04_service_bundle.hql",
    "05_tenure_curve.hql",
    "06_pareto_exposure.hql",
    "07_value_risk_matrix.hql",
]

FORBIDDEN_NON_HIVE_PATTERNS = [
    (r"\bAUTOINCREMENT\b", "AUTOINCREMENT"),
    (r"\bAUTO_INCREMENT\b", "AUTO_INCREMENT"),
    (r"\bsqlite_master\b", "sqlite_master"),
    (r"\bprintf\s*\(", "printf("),
    (r"\bPRAGMA\b", "PRAGMA"),
    (r"\bifnull\s*\(", "ifnull("),
    (r"\|\|", "||"),
    (r"\bAS\s+TEXT\b", "AS TEXT"),
    (r"\bAS\s+CHAR\b", "AS CHAR"),
    (r"\bAS\s+SIGNED\b", "AS SIGNED"),
    (r"\bUSING\s*\(", "USING ("),
]


def _read_csv_headers(outputs_dir: Path) -> dict[str, set[str]]:
    headers: dict[str, set[str]] = {}
    for csv_path in outputs_dir.glob("*.csv"):
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            row = next(csv.reader(handle), [])
        headers[csv_path.name] = set(row)
    return headers


def test_hive_migration_files_exist_and_avoid_non_hive_syntax():
    assert HIVE_DIR.is_dir(), "sql/hive 目录不存在"
    assert (HIVE_DIR / "README.md").is_file(), "sql/hive/README.md 缺失"

    for filename in EXPECTED_HIVE_FILES:
        path = HIVE_DIR / filename
        assert path.is_file(), f"缺少 Hive SQL 文件: {filename}"
        text = path.read_text(encoding="utf-8")

        assert re.search(r"\bdt\b", text), f"{filename} 缺少分区字段 dt"
        if filename == "00_ddl_ods_dwd_ads.hql":
            assert re.search(r"PARTITIONED\s+BY\s*\(\s*dt\s+STRING", text, re.IGNORECASE)
            assert re.search(r"STORED\s+AS\s+ORC", text, re.IGNORECASE)
        else:
            assert "WHERE dt = '${biz_date}'" in text or "c.dt = '${biz_date}'" in text, (
                f"{filename} 缺少 dt 分区裁剪条件"
            )
            assert re.search(r"CAST\s*\(.*AS\s+DOUBLE\s*\)", text, re.IGNORECASE), (
                f"{filename} 应显式使用 CAST(... AS DOUBLE)"
            )
            assert re.search(r"\b(COALESCE|NVL)\s*\(", text, re.IGNORECASE), (
                f"{filename} 应使用 COALESCE/NVL 空值兜底"
            )
            if not filename.startswith("01_"):
                assert re.search(r"\bDISTRIBUTE\s+BY\b", text, re.IGNORECASE), (
                    f"{filename} 缺少 DISTRIBUTE BY"
                )
                assert re.search(r"\bSORT\s+BY\b", text, re.IGNORECASE), f"{filename} 缺少 SORT BY"

        for pattern, label in FORBIDDEN_NON_HIVE_PATTERNS:
            assert not re.search(pattern, text, re.IGNORECASE), (
                f"{filename} 包含非 Hive 专属语法: {label}"
            )


def test_powerbi_files_exist():
    for filename in ("power_query_m.pq", "measures.dax", "README.md"):
        assert (POWERBI_DIR / filename).is_file(), f"缺少 Power BI 文件: {filename}"


def test_powerbi_pq_and_dax_match_outputs_schema():
    if not OUTPUTS_DIR.is_dir() or not any(OUTPUTS_DIR.glob("*.csv")):
        pytest.skip("当前环境未生成 outputs/*.csv，跳过字段对齐校验")

    csv_headers = _read_csv_headers(OUTPUTS_DIR)

    # 校验 power_query_m.pq 中全部 LoadAdsCsv("xxx.csv", { {"col", type}, ... })
    pq_text = (POWERBI_DIR / "power_query_m.pq").read_text(encoding="utf-8")
    assert "OutputsFolder" in pq_text, "power_query_m.pq 缺少 OutputsFolder 参数"

    pq_blocks = re.findall(
        r'LoadAdsCsv\(\s*"([^"]+\.csv)"\s*,\s*\{(.*?)\}\s*\)',
        pq_text,
        flags=re.DOTALL,
    )
    assert len(pq_blocks) >= 10, f"预期至少解析出 10 个 LoadAdsCsv 定义，实际 {len(pq_blocks)}"

    loaded_tables: set[str] = set()
    for csv_name, cols_block in pq_blocks:
        assert csv_name in csv_headers, f"power_query_m.pq 引用的 CSV 不存在: {csv_name}"
        columns = re.findall(r'\{\s*"([^"]+)"\s*,', cols_block)
        assert columns, f"{csv_name} 未声明任何列"
        missing = set(columns) - csv_headers[csv_name]
        assert not missing, f"{csv_name} 在 power_query_m.pq 中引用了不存在的列: {sorted(missing)}"
        loaded_tables.add(csv_name.removesuffix(".csv"))

    # 校验 measures.dax 中所有 'table'[column] 引用
    dax_text = (POWERBI_DIR / "measures.dax").read_text(encoding="utf-8")
    dax_no_comments = re.sub(r"//.*", "", dax_text)

    measure_defs = re.findall(r"^(?!VAR\b)[^\s/=\(\)\[\]]+[^\r\n=]*=\s*$", dax_no_comments, flags=re.MULTILINE)
    assert len(measure_defs) == 10, f"DAX 度量值数量应为 10，实际 {len(measure_defs)}: {measure_defs}"

    refs = re.findall(r"'([^']+)'\[([^\]]+)\]", dax_no_comments)
    assert refs, "measures.dax 未解析到任何 '表'[列] 引用"

    referenced_tables: set[str] = set()
    for table_name, col_name in refs:
        csv_name = f"{table_name}.csv"
        assert table_name in loaded_tables, f"measures.dax 引用的表未在 power_query_m.pq 中加载: {table_name}"
        assert csv_name in csv_headers, f"measures.dax 引用的 CSV 不存在: {csv_name}"
        assert col_name in csv_headers[csv_name], (
            f"measures.dax 引用了不存在的字段: '{table_name}'[{col_name}]"
        )
        referenced_tables.add(table_name)

    required_dax_tables = {"01_kpi_overview", "06_pareto_exposure", "07_value_risk_matrix", "campaign_scenarios", "ab_balance"}
    assert required_dax_tables.issubset(referenced_tables), (
        f"measures.dax 缺少关键表引用: {sorted(required_dax_tables - referenced_tables)}"
    )
