from __future__ import annotations

import argparse
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from irs990.load.check import assert_unique, read_state
from irs990.load.connect import Target, connect, load_env
from irs990.load.rules import after_load_sql
from irs990.load.schema import ANALYTICS_TABLES, LOGS, RUN_ID_FORMAT, STAGING, TABLES, qualified
from irs990.load.version import file_hash, parser_version, plan
from irs990.parse.run import FileResult, iter_results

APPROACH = "C"
STAGED = [*ANALYTICS_TABLES, "FILE_LOAD_LOG", "DATA_QUALITY_ISSUE"]


@dataclass
class Batch:
    batch_id: str
    started_at: datetime
    hashes: dict[str, str] = field(default_factory=dict)
    version: str | None = None
    rows: dict[str, list[dict]] = field(default_factory=lambda: {t: [] for t in STAGED})

    @property
    def run_id(self) -> str:
        return self.started_at.astimezone(UTC).strftime(RUN_ID_FORMAT)

    @property
    def loaded(self) -> int:
        return sum(1 for r in self.rows["FILE_LOAD_LOG"] if r["status"] == "loaded")

    @property
    def quarantined(self) -> int:
        return len(self.rows["FILE_LOAD_LOG"]) - self.loaded


def collect(
    results,
    batch_id: str,
    started_at: datetime,
    hashes: dict[str, str] | None = None,
    version: str | None = None,
) -> Batch:
    batch = Batch(batch_id, started_at, hashes or {}, version)
    by_source = {spec["source"]: name for name, spec in TABLES.items() if "source" in spec}
    for result in results:
        add_file(batch, result, by_source)
    return batch


def add_file(batch: Batch, result: FileResult, by_source: dict[str, str]) -> None:
    batch.rows["FILE_LOAD_LOG"].append(
        {
            "batch_id": batch.batch_id,
            "file_name": result.file_name,
            "object_id": result.object_id,
            "status": "loaded" if result.loaded else "quarantined",
            "error": result.error,
            "loaded_at": batch.started_at,
            "file_hash": batch.hashes.get(result.file_name),
            "parser_version": batch.version,
            "run_id": batch.run_id,
        }
    )
    if not result.loaded:
        return
    for source, rows in result.rows.tables().items():
        table = by_source[source]
        for row in rows:
            if table == "FILING":
                row = {**row, "source_file": result.file_name, "batch_id": batch.batch_id}
            batch.rows[table].append(row)
    for issue in result.rows.issues:
        batch.rows["DATA_QUALITY_ISSUE"].append(
            {
                "object_id": result.object_id,
                "rule": issue.rule,
                "table_name": issue.table_name,
                "row_seq": 0 if issue.row_seq is None else issue.row_seq,
                "detail": issue.detail,
                "detected_in_batch": batch.batch_id,
            }
        )


def arrow_type(sql_type: str):
    import pyarrow as pa

    if sql_type.startswith("NUMBER(38"):
        return pa.int64()
    if sql_type.startswith("NUMBER("):
        precision, scale = (int(n) for n in sql_type[7:-1].split(","))
        return pa.decimal128(precision, scale)
    return {
        "VARCHAR": pa.string(),
        "BOOLEAN": pa.bool_(),
        "DATE": pa.date32(),
        "TIMESTAMP_TZ": pa.timestamp("us", tz="UTC"),
        "ARRAY": pa.list_(pa.string()),
        "VARIANT": pa.string(),
    }[sql_type]


def to_frame(table: str, rows: list[dict]):
    import pandas as pd
    import pyarrow as pa

    columns = TABLES[table]["columns"]
    schema = pa.schema([(name.upper(), arrow_type(sql_type)) for name, sql_type in columns])
    data = {name.upper(): [row.get(name) for row in rows] for name, _ in columns}
    return pa.table(data, schema=schema).to_pandas(types_mapper=pd.ArrowDtype)


def staging_sql(table: str) -> str:
    columns = ", ".join(
        f"{name.upper()} {'VARCHAR' if sql_type == 'VARIANT' else sql_type}"
        for name, sql_type in TABLES[table]["columns"]
    )
    return f"CREATE OR REPLACE TRANSIENT TABLE {STAGING}.{table} ({columns})"


def staged_select(table: str) -> str:
    columns = ", ".join(
        f"PARSE_JSON({name.upper()})" if sql_type == "VARIANT" else name.upper()
        for name, sql_type in TABLES[table]["columns"]
    )
    return f"SELECT {columns} FROM {STAGING}.{table}"


def swap_sql() -> list[str]:
    this_run = f"SELECT OBJECT_ID FROM {STAGING}.FILE_LOAD_LOG WHERE OBJECT_ID IS NOT NULL"
    statements = ["BEGIN"]
    for table in ANALYTICS_TABLES:
        statements.append(f"DELETE FROM {qualified(table)} WHERE OBJECT_ID IN ({this_run})")
        statements.append(f"INSERT INTO {qualified(table)} {staged_select(table)}")
    statements += [
        f"DELETE FROM {LOGS}.DATA_QUALITY_ISSUE WHERE OBJECT_ID IN ({this_run})",
        f"INSERT INTO {LOGS}.DATA_QUALITY_ISSUE SELECT * FROM {STAGING}.DATA_QUALITY_ISSUE",
        append_sql("FILE_LOAD_LOG"),
        *batch_sql(),
        *after_load_sql(),
        "COMMIT",
    ]
    return statements


def columns(table: str) -> str:
    return ", ".join(name.upper() for name, _ in TABLES[table]["columns"])


def append_sql(table: str) -> str:
    return f"INSERT INTO {LOGS}.{table} ({columns(table)}) SELECT {columns(table)} FROM {STAGING}.{table}"


def batch_sql() -> list[str]:
    return [
        f"INSERT INTO {LOGS}.LOAD_BATCH ({columns('LOAD_BATCH')})"
        " SELECT %(batch_id)s, %(started_at)s, CURRENT_TIMESTAMP(), COUNT(*),"
        " COALESCE(COUNT_IF(STATUS = 'loaded'), 0), COALESCE(COUNT_IF(STATUS = 'quarantined'), 0),"
        " %(skipped)s, %(run_id)s"
        f" FROM {LOGS}.FILE_LOAD_LOG WHERE RUN_ID = %(run_id)s",
    ]


LOADED_FILES_SQL = f"""
SELECT FILE_NAME, FILE_HASH, PARSER_VERSION FROM {LOGS}.FILE_LOAD_LOG
QUALIFY ROW_NUMBER() OVER (PARTITION BY FILE_NAME ORDER BY LOADED_AT DESC) = 1 AND STATUS = 'loaded'
"""


def loaded_files(conn) -> dict[str, tuple[str, str]]:
    return {name: (digest, version) for name, digest, version in conn.cursor().execute(LOADED_FILES_SQL)}


def stage(conn, batch: Batch) -> None:
    from snowflake.connector.pandas_tools import write_pandas

    cursor = conn.cursor()
    for table in STAGED:
        cursor.execute(staging_sql(table))
        frame = to_frame(table, batch.rows[table])
        if len(frame):
            write_pandas(
                conn,
                frame,
                table_name=table,
                schema=STAGING,
                quote_identifiers=False,
                use_logical_type=True,
                auto_create_table=False,
            )


def run_sql(conn, statements: list[str], params: dict) -> None:
    cursor = conn.cursor()
    try:
        for statement in statements:
            cursor.execute(statement, params if "%(" in statement else None)
    except Exception:
        cursor.execute("ROLLBACK")
        raise


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Parse IRS 990 XML files and load them into Snowflake.")
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--batch-id", required=True, help="the IRS batch name, e.g. 2026_TEOS_XML_01A")
    parser.add_argument("--limit", type=int, default=None, help="load only the first N files (for a try)")
    parser.add_argument("--force", action="store_true", help="reload every file, even unchanged ones")
    args = parser.parse_args(argv)
    load_env()

    started = time.perf_counter()
    paths = sorted(args.data.glob("*.xml"))[: args.limit]
    hashes = {p.name: file_hash(p) for p in paths}
    version = parser_version()
    with connect(Target()) as conn:
        todo, skipped = plan(hashes, loaded_files(conn), version, args.force)
        print(f"{len(paths):,} files, parser {version}: {len(todo):,} to load, {len(skipped):,} unchanged")
        wanted = set(todo)
        todo_paths = [p for p in paths if p.name in wanted]
        batch = collect(iter_results(todo_paths, APPROACH), args.batch_id, datetime.now(UTC), hashes, version)
        params = {
            "batch_id": batch.batch_id,
            "started_at": batch.started_at,
            "skipped": len(skipped),
            "run_id": batch.run_id,
        }
        if not todo:
            run_sql(conn, ["BEGIN", *batch_sql(), "COMMIT"], params)
            print(f"nothing changed, no rows touched ({time.perf_counter() - started:.1f} s)")
            assert_unique(read_state(conn))
            print("check: every key is unique")
            return
        parsed = time.perf_counter()
        counts = ", ".join(f"{t.lower()} {len(batch.rows[t]):,}" for t in ANALYTICS_TABLES)
        print(f"parsed {len(todo):,} files with approach {APPROACH} in {parsed - started:.1f} s: {counts}")
        issues = len(batch.rows["DATA_QUALITY_ISSUE"])
        print(f"loaded {batch.loaded:,}, quarantined {batch.quarantined:,}, quality issues {issues:,}")
        stage(conn, batch)
        staged = time.perf_counter()
        print(f"uploaded to {STAGING} in {staged - parsed:.1f} s")
        run_sql(conn, swap_sql(), params)
        print(f"swapped into {', '.join(ANALYTICS_TABLES)} in {time.perf_counter() - staged:.1f} s")
        assert_unique(read_state(conn))
        print("check: every key is unique")


if __name__ == "__main__":
    main()
