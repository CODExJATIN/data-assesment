from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pyarrow as pa

from irs990.load.load import APPROACH, arrow_type, collect, swap_sql, to_frame
from irs990.parse.readers import read_lxml
from irs990.parse.run import FileResult, parse_file

DATA = Path("data")
STARTED = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)


def results(*names: str):
    return [parse_file(DATA / name, read_lxml) for name in names]


def test_the_loader_uses_approach_c():
    assert APPROACH == "C"


def test_collect_fills_tables_and_the_file_log():
    batch = collect(results("202600169349300700_public.xml"), "B1", STARTED)
    assert len(batch.rows["FILING"]) == 1
    filing = batch.rows["FILING"][0]
    assert filing["batch_id"] == "B1"
    assert filing["source_file"] == "202600169349300700_public.xml"
    assert batch.rows["FILE_LOAD_LOG"] == [
        {
            "batch_id": "B1",
            "file_name": "202600169349300700_public.xml",
            "object_id": "202600169349300700",
            "status": "loaded",
            "error": None,
            "loaded_at": STARTED,
            "file_hash": None,
            "parser_version": None,
        }
    ]
    assert batch.loaded == 1 and batch.quarantined == 0


def test_a_broken_file_is_logged_and_adds_no_rows():
    broken = FileResult("bad_public.xml", None, None, "XMLSyntaxError: unclosed tag")
    batch = collect([broken], "B1", STARTED)
    assert batch.rows["FILING"] == []
    assert batch.rows["FILE_LOAD_LOG"][0]["status"] == "quarantined"
    assert batch.rows["FILE_LOAD_LOG"][0]["error"] == "XMLSyntaxError: unclosed tag"
    assert batch.quarantined == 1


def test_sql_types_map_to_exact_arrow_types():
    assert arrow_type("NUMBER(38,0)") == pa.int64()
    assert arrow_type("NUMBER(10,4)") == pa.decimal128(10, 4)
    assert arrow_type("ARRAY") == pa.list_(pa.string())
    assert arrow_type("TIMESTAMP_TZ") == pa.timestamp("us", tz="UTC")


def test_frame_keeps_big_amounts_dates_and_lists_exact():
    batch = collect(results("202600169349300700_public.xml"), "B1", STARTED)
    row = {**batch.rows["FILING"][0], "total_revenue": 9_007_199_254_740_993}
    frame = to_frame("FILING", [row])
    assert list(frame.columns)[:2] == ["EIN", "RETURN_TYPE"]
    assert frame["TOTAL_REVENUE"][0] == 9_007_199_254_740_993
    assert frame["TAX_PERIOD_END"][0] == date(2025, 12, 31)
    assert list(frame["DOCUMENTS"][0]) == ["IRS990", "IRS990ScheduleO"]


def test_frame_converts_timestamps_to_utc():
    eastern = timezone(timedelta(hours=-5))
    frame = to_frame(
        "LOAD_BATCH",
        [{"batch_id": "B1", "started_at": datetime(2026, 1, 1, 7, 0, tzinfo=eastern)}],
    )
    assert frame["STARTED_AT"][0] == datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def test_frame_keeps_decimal_hours():
    frame = to_frame(
        "PERSON", [{"object_id": "1", "source": "part_vii", "seq": 0, "avg_hours_per_week": Decimal("2.5")}]
    )
    assert frame["AVG_HOURS_PER_WEEK"][0] == Decimal("2.5000")


def test_swap_replaces_each_files_rows_in_one_transaction():
    statements = swap_sql()
    assert statements[0] == "BEGIN" and statements[-1] == "COMMIT"
    for table in ("FILING", "PERSON", "GRANTS", "RELATED_ORGANIZATION", "LINE", "LEFTOUT_DOCUMENT"):
        delete = next(s for s in statements if s.startswith(f"DELETE FROM ANALYTICS.{table} "))
        insert = next(s for s in statements if s.startswith(f"INSERT INTO ANALYTICS.{table} SELECT"))
        assert "WHERE OBJECT_ID IN" in delete
        assert statements.index(delete) < statements.index(insert)


def test_a_filing_level_issue_gets_row_seq_zero():
    from irs990.parse.build import Issue

    result = results("202600169349300700_public.xml")[0]
    result.rows.issues.append(Issue("ez_liabilities_blank_balance_off", "filing", None, "x"))
    batch = collect([result], "B1", STARTED)
    assert batch.rows["DATA_QUALITY_ISSUE"][-1]["row_seq"] == 0


def test_the_file_log_records_hash_and_parser_version():
    batch = collect(
        results("202600169349300700_public.xml"),
        "B1",
        STARTED,
        {"202600169349300700_public.xml": "abc123"},
        "v1",
    )
    log = batch.rows["FILE_LOAD_LOG"][0]
    assert (log["file_hash"], log["parser_version"]) == ("abc123", "v1")


def test_the_batch_summary_counts_the_whole_batch_from_the_file_log():
    from irs990.load.load import batch_sql

    insert = batch_sql()[1]
    assert "FROM LOGS.FILE_LOAD_LOG WHERE BATCH_ID = %(batch_id)s" in insert
    assert "COUNT_IF(STATUS = 'loaded')" in insert
