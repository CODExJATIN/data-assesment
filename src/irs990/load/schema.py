from __future__ import annotations

from irs990.parse.mapping import (
    DERIVED_FILING_COLUMNS,
    FILING_COLUMNS,
    GRANT_COLUMNS,
    LINE_COLUMNS,
    PERSON_COLUMNS,
    RELATED_COLUMNS,
)

ANALYTICS = "ANALYTICS"
LOGS = "LOGS"
STAGING = "STAGING"

INT = "NUMBER(38,0)"
TEXT = "VARCHAR"
BOOL = "BOOLEAN"

KIND_TYPES = {
    "amount": INT,
    "int": INT,
    "bool": BOOL,
    "decimal": "NUMBER(10,4)",
    "date": "DATE",
    "timestamp": "TIMESTAMP_TZ",
    "ein": TEXT,
    "website": TEXT,
    "text": TEXT,
}

DERIVED_TYPES = {
    "period_days": INT,
    "is_short_period": BOOL,
    "is_amended": BOOL,
    "is_current": BOOL,
    "document_count": INT,
    "documents": "ARRAY",
    "has_quality_issue": BOOL,
    "liabilities_derived": BOOL,
}

LIST_NUMBERS = {
    "seq",
    "comp_from_org",
    "comp_from_related_orgs",
    "other_comp",
    "expense_allowance",
    "cash_amount",
    "non_cash_amount",
    "recipient_count",
    "amount",
    "program",
    "management",
    "fundraising",
    "related_or_exempt",
    "unrelated_business",
    "excluded",
    "grants",
    "revenue",
    "expenses",
    "net_income",
    "deductions",
    "taxable_income",
}
LIST_TEXT = {"sj_name", "sj_title"}


def list_type(column: str) -> str:
    if column.startswith("is_"):
        return BOOL
    if column == "avg_hours_per_week":
        return KIND_TYPES["decimal"]
    if column in LIST_NUMBERS or (column.startswith("sj_") and column not in LIST_TEXT):
        return INT
    return TEXT


def filing_columns() -> list[tuple[str, str]]:
    columns = [(c.name, KIND_TYPES[c.kind]) for c in FILING_COLUMNS]
    columns += [(name, DERIVED_TYPES.get(name, TEXT)) for name in DERIVED_FILING_COLUMNS]
    return columns


TABLES: dict[str, dict] = {
    "FILING": {
        "schema": ANALYTICS,
        "source": "filing",
        "columns": filing_columns(),
        "key": ["object_id"],
    },
    "PERSON": {
        "schema": ANALYTICS,
        "source": "person",
        "columns": [(c, list_type(c)) for c in PERSON_COLUMNS],
        "key": ["object_id", "source", "seq"],
    },
    "GRANTS": {
        "schema": ANALYTICS,
        "source": "grant",
        "columns": [(c, list_type(c)) for c in GRANT_COLUMNS],
        "key": ["object_id", "source", "seq"],
    },
    "RELATED_ORGANIZATION": {
        "schema": ANALYTICS,
        "source": "related_organization",
        "columns": [(c, list_type(c)) for c in RELATED_COLUMNS],
        "key": ["object_id", "source", "seq"],
    },
    "LINE": {
        "schema": ANALYTICS,
        "source": "line",
        "columns": [(c, list_type(c)) for c in LINE_COLUMNS],
        "key": ["object_id", "kind", "seq"],
    },
    "LEFTOUT_DOCUMENT": {
        "schema": ANALYTICS,
        "source": "leftout_document",
        "columns": [("object_id", TEXT), ("document_name", TEXT), ("seq", INT), ("content", "VARIANT")],
        "key": ["object_id", "document_name", "seq"],
    },
    "LOAD_BATCH": {
        "schema": LOGS,
        "columns": [
            ("batch_id", TEXT),
            ("started_at", "TIMESTAMP_TZ"),
            ("finished_at", "TIMESTAMP_TZ"),
            ("file_count", INT),
            ("loaded_count", INT),
            ("quarantined_count", INT),
            ("skipped_count", INT),
            ("run_id", TEXT),
        ],
        "key": ["run_id"],
    },
    "FILE_LOAD_LOG": {
        "schema": LOGS,
        "columns": [
            ("batch_id", TEXT),
            ("file_name", TEXT),
            ("object_id", TEXT),
            ("status", TEXT),
            ("error", TEXT),
            ("loaded_at", "TIMESTAMP_TZ"),
            ("file_hash", TEXT),
            ("parser_version", TEXT),
            ("run_id", TEXT),
        ],
        "key": ["run_id", "file_name"],
    },
    "DATA_QUALITY_ISSUE": {
        "schema": LOGS,
        "columns": [
            ("object_id", TEXT),
            ("rule", TEXT),
            ("table_name", TEXT),
            ("row_seq", INT),
            ("detail", TEXT),
            ("detected_in_batch", TEXT),
        ],
        "key": ["object_id", "rule", "table_name", "row_seq"],
    },
}

ADDED_COLUMNS = [
    ("LOAD_BATCH", "skipped_count"),
    ("FILE_LOAD_LOG", "file_hash"),
    ("FILE_LOAD_LOG", "parser_version"),
    ("LOAD_BATCH", "run_id"),
    ("FILE_LOAD_LOG", "run_id"),
]

RUN_ID_FORMAT = "%Y%m%dT%H%M%SZ"
RUN_ID_FROM = {"LOAD_BATCH": "STARTED_AT", "FILE_LOAD_LOG": "LOADED_AT"}

ANALYTICS_TABLES = [name for name, t in TABLES.items() if t["schema"] == ANALYTICS]


def qualified(table: str, schema: str | None = None) -> str:
    return f"{schema or TABLES[table]['schema']}.{table}"


def create_table_sql(table: str) -> str:
    spec = TABLES[table]
    lines = [f"    {name.upper()} {sql_type}" for name, sql_type in spec["columns"]]
    lines.append(f"    PRIMARY KEY ({', '.join(k.upper() for k in spec['key'])})")
    body = ",\n".join(lines)
    return f"CREATE TABLE IF NOT EXISTS {qualified(table)} (\n{body}\n)"


def setup_sql(database: str, create_database: bool = True) -> list[str]:
    statements = [f"CREATE DATABASE IF NOT EXISTS {database}"] if create_database else []
    statements.append(f"USE DATABASE {database}")
    statements += [f"CREATE SCHEMA IF NOT EXISTS {s}" for s in (ANALYTICS, LOGS)]
    statements.append(f"CREATE TRANSIENT SCHEMA IF NOT EXISTS {STAGING}")
    statements += [create_table_sql(t) for t in TABLES]
    for table, column in ADDED_COLUMNS:
        sql_type = dict(TABLES[table]["columns"])[column]
        statements.append(
            f"ALTER TABLE {qualified(table)} ADD COLUMN IF NOT EXISTS {column.upper()} {sql_type}"
        )
    for table, started in RUN_ID_FROM.items():
        statements.append(
            f"UPDATE {qualified(table)} SET RUN_ID = TO_VARCHAR(CONVERT_TIMEZONE('UTC', {started}),"
            """ 'YYYYMMDD"T"HH24MISS"Z"') WHERE RUN_ID IS NULL"""
        )
    return statements
