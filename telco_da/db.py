from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import pandas as pd
import pymysql
from dotenv import dotenv_values
from pymysql.connections import Connection

from .config import ROOT

IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
ALLOWED_SCHEMES = {"mysql", "mysql+pymysql"}

CUSTOMER_COLUMN_TYPES: dict[str, str] = {
    "customerID": "VARCHAR(64) NOT NULL",
    "gender": "VARCHAR(16)",
    "SeniorCitizen": "INT",
    "Partner": "VARCHAR(16)",
    "Dependents": "VARCHAR(16)",
    "tenure": "INT",
    "PhoneService": "VARCHAR(16)",
    "MultipleLines": "VARCHAR(32)",
    "InternetService": "VARCHAR(32)",
    "OnlineSecurity": "VARCHAR(32)",
    "OnlineBackup": "VARCHAR(32)",
    "DeviceProtection": "VARCHAR(32)",
    "TechSupport": "VARCHAR(32)",
    "StreamingTV": "VARCHAR(32)",
    "StreamingMovies": "VARCHAR(32)",
    "Contract": "VARCHAR(32)",
    "PaperlessBilling": "VARCHAR(16)",
    "PaymentMethod": "VARCHAR(64)",
    "MonthlyCharges": "DECIMAL(12, 4)",
    "TotalCharges": "DECIMAL(14, 4)",
    "Churn": "VARCHAR(16)",
    "churn_flag": "TINYINT",
    "is_training": "TINYINT",
    "high_value": "TINYINT",
    "tenure_segment": "VARCHAR(16)",
    "monthly_fee_segment": "VARCHAR(32)",
    "service_count": "INT",
    "network_type": "VARCHAR(32)",
    "senior": "VARCHAR(16)",
    "family_status": "VARCHAR(32)",
    "paperless": "VARCHAR(16)",
}


@dataclass(frozen=True)
class MySQLConfig:
    host: str
    port: int
    user: str
    password: str = field(repr=False)
    database: str


def _validate_identifier(name: str) -> str:
    if not IDENTIFIER_RE.fullmatch(name):
        raise ValueError(f"非法 MySQL 标识符: {name!r}")
    return name


def _parse_mysql_url(raw_url: str) -> MySQLConfig:
    parsed = urlparse(raw_url.strip())
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise ValueError("MySQL 连接 URL 协议必须为 mysql:// 或 mysql+pymysql://")
    try:
        port = parsed.port or 3306
    except ValueError as exc:
        raise ValueError("MySQL 连接 URL 中的端口号无效") from exc
    host = (parsed.hostname or "").strip()
    user = unquote(parsed.username) if parsed.username is not None else ""
    password = unquote(parsed.password) if parsed.password is not None else ""
    database = unquote(parsed.path.lstrip("/")).strip()
    if not host or not user or not database:
        raise ValueError(
            "MySQL 连接 URL 缺少 host、user 或 database，格式应为 mysql://user:password@host:3306/database"
        )
    if not (1 <= port <= 65535):
        raise ValueError(f"MySQL 端口超出有效范围: {port}")
    return MySQLConfig(host=host, port=port, user=user, password=password, database=database)


def load_mysql_config(url: str | None = None, *, env_file: Path | None = None) -> MySQLConfig:
    if url is not None and url.strip():
        return _parse_mysql_url(url)

    dotenv_path = ROOT / ".env" if env_file is None else env_file
    file_values: dict[str, str] = {}
    if dotenv_path.is_file():
        raw_values = dotenv_values(dotenv_path)
        file_values = {k: v for k, v in raw_values.items() if v is not None}

    def get_setting(*keys: str, default: str = "") -> str:
        for key in keys:
            env_val = os.environ.get(key)
            if env_val is not None and env_val.strip():
                return env_val.strip()
            file_val = file_values.get(key)
            if file_val is not None and file_val.strip():
                return file_val.strip()
        return default

    raw_url = get_setting("MYSQL_URL", "DATABASE_URL")
    if raw_url:
        return _parse_mysql_url(raw_url)

    host = get_setting("MYSQL_HOST")
    user = get_setting("MYSQL_USER")
    database = get_setting("MYSQL_DATABASE")
    password = os.environ.get("MYSQL_PASSWORD")
    if password is None:
        password = file_values.get("MYSQL_PASSWORD", "")
    port_text = get_setting("MYSQL_PORT", default="3306")

    if not host or not user or not database:
        raise ValueError(
            "未配置 MySQL 连接信息。请在环境变量或 .env 中设置 MYSQL_URL（或 DATABASE_URL），"
            "或分别配置 MYSQL_HOST、MYSQL_PORT、MYSQL_USER、MYSQL_PASSWORD、MYSQL_DATABASE"
            "（示例见 .env.example）。"
        )
    try:
        port = int(port_text)
    except ValueError as exc:
        raise ValueError(f"MYSQL_PORT 必须为整数，当前值: {port_text!r}") from exc
    if not (1 <= port <= 65535):
        raise ValueError(f"MYSQL_PORT 超出有效范围: {port}")
    return MySQLConfig(host=host, port=port, user=user, password=password, database=database)


def connect_mysql(url: str | None = None, *, env_file: Path | None = None) -> Connection:
    cfg = load_mysql_config(url=url, env_file=env_file)
    return pymysql.connect(
        host=cfg.host,
        port=cfg.port,
        user=cfg.user,
        password=cfg.password,
        database=cfg.database,
        charset="utf8mb4",
        collation="utf8mb4_bin",
        autocommit=False,
    )


def _infer_mysql_type(column: str, series: pd.Series) -> str:
    if column in CUSTOMER_COLUMN_TYPES:
        return CUSTOMER_COLUMN_TYPES[column]
    if pd.api.types.is_bool_dtype(series):
        return "TINYINT(1)"
    if pd.api.types.is_integer_dtype(series):
        return "BIGINT"
    if pd.api.types.is_float_dtype(series):
        return "DOUBLE"
    return "VARCHAR(255)"


def _normalize_cell(value: Any) -> Any:
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    return value


def load_customers_table(
    conn: Connection,
    df: pd.DataFrame,
    table_name: str = "customers",
    *,
    batch_size: int = 1000,
) -> int:
    table = _validate_identifier(table_name)
    if batch_size <= 0:
        raise ValueError("batch_size 必须为正整数")

    columns = [_validate_identifier(str(col)) for col in df.columns]
    col_defs = [f"`{col}` {_infer_mysql_type(col, df[col])}" for col in columns]
    if "customerID" in columns:
        col_defs.append("PRIMARY KEY (`customerID`)")
    if {"is_training", "Contract", "tenure_segment"}.issubset(columns):
        col_defs.append("INDEX `idx_customers_training_contract_tenure` (`is_training`, `Contract`, `tenure_segment`)")

    create_sql = (
        f"CREATE TABLE `{table}` (\n    "
        + ",\n    ".join(col_defs)
        + "\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin"
    )
    placeholders = ", ".join(["%s"] * len(columns))
    col_list = ", ".join(f"`{col}`" for col in columns)
    insert_sql = f"INSERT INTO `{table}` ({col_list}) VALUES ({placeholders})"

    col_values = [[_normalize_cell(v) for v in df[col].tolist()] for col in columns]
    rows = list(zip(*col_values, strict=True)) if columns else []

    try:
        with conn.cursor() as cursor:
            cursor.execute(f"DROP TABLE IF EXISTS `{table}`")
            cursor.execute(create_sql)
            for start in range(0, len(rows), batch_size):
                cursor.executemany(insert_sql, rows[start : start + batch_size])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return len(rows)


def query_dataframe(conn: Connection, sql: str) -> pd.DataFrame:
    with conn.cursor() as cursor:
        cursor.execute(sql)
        description = cursor.description
        if not description:
            return pd.DataFrame()
        columns = [col[0] for col in description]
        scales = [col[5] for col in description]
        raw_rows = cursor.fetchall()

    if not raw_rows:
        return pd.DataFrame(columns=columns)

    converted_rows = [
        tuple(
            (int(val) if scale == 0 else float(val)) if isinstance(val, Decimal) else val
            for val, scale in zip(row, scales, strict=True)
        )
        for row in raw_rows
    ]
    return pd.DataFrame(converted_rows, columns=columns)


def run_sql_files(conn: Connection, sql_dir: Path) -> dict[str, pd.DataFrame]:
    return {
        path.stem: query_dataframe(conn, path.read_text(encoding="utf-8-sig"))
        for path in sorted(sql_dir.glob("*.sql"))
    }
