import pytest

from irs990.load.check import assert_unique, check_sql, duplicate_tables, table_check_sql


def test_each_table_counts_rows_distinct_keys_and_a_checksum():
    sql = table_check_sql("PERSON")
    assert "COUNT(DISTINCT OBJECT_ID, SOURCE, SEQ)" in sql
    assert "HASH_AGG(*)" in sql
    assert sql.endswith("FROM ANALYTICS.PERSON")


def test_the_check_covers_the_five_tables_and_quality_issues():
    sql = check_sql()
    for table in ("FILING", "PERSON", "GRANTS", "RELATED_ORGANIZATION", "LINE", "DATA_QUALITY_ISSUE"):
        assert f"'{table}'" in sql


def test_duplicates_are_found_and_stop_the_run():
    state = {
        "FILING": {"rows": 12245, "distinct_keys": 12245, "checksum": "1"},
        "PERSON": {"rows": 108225, "distinct_keys": 108224, "checksum": "2"},
    }
    assert duplicate_tables(state) == ["PERSON"]
    with pytest.raises(SystemExit, match="PERSON 108,225 rows / 108,224 keys"):
        assert_unique(state)


def test_no_duplicates_passes():
    assert_unique({"FILING": {"rows": 3, "distinct_keys": 3, "checksum": "x"}})
