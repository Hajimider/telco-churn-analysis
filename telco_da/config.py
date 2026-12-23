from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
OUTPUTS = ROOT / "outputs"
DOCS = ROOT / "docs"
SQL_DIR = ROOT / "sql"
SEED = 42
CAMPAIGN_COSTS = (30, 50, 80)
CAMPAIGN_SUCCESS = (0.2, 0.3, 0.4)
RETAIN_MONTHS_OPTIONS = (6, 12, 18, 24)
DEFAULT_RETAIN_MONTHS = 12
