from irs990.load.schema import TABLES, create_table_sql, list_type, setup_sql
from irs990.parse.mapping import DERIVED_FILING_COLUMNS, FILING_COLUMNS, PERSON_COLUMNS


def test_filing_table_has_every_mapped_and_derived_column():
    names = [name for name, _ in TABLES["FILING"]["columns"]]
    assert names == [c.name for c in FILING_COLUMNS] + DERIVED_FILING_COLUMNS
    assert len(names) == 305


def test_list_columns_get_the_right_type():
    assert list_type("is_officer") == "BOOLEAN"
    assert list_type("sj_total_comp") == "NUMBER(38,0)"
    assert list_type("sj_name") == "VARCHAR"
    assert list_type("avg_hours_per_week") == "NUMBER(10,4)"
    assert list_type("name") == "VARCHAR"


def test_every_key_column_exists():
    for spec in TABLES.values():
        names = {name for name, _ in spec["columns"]}
        assert set(spec["key"]) <= names


def test_person_columns_follow_the_mapping():
    assert [n for n, _ in TABLES["PERSON"]["columns"]] == PERSON_COLUMNS


def test_create_sql_declares_the_primary_key():
    sql = create_table_sql("PERSON")
    assert sql.startswith("CREATE TABLE IF NOT EXISTS ANALYTICS.PERSON")
    assert "PRIMARY KEY (OBJECT_ID, SOURCE, SEQ)" in sql


def test_setup_can_run_twice():
    assert all("IF NOT EXISTS" in s for s in setup_sql("IRS990") if s.startswith("CREATE"))


def test_existing_database_is_not_created_again():
    statements = setup_sql("IRS990", create_database=False)
    assert statements[0] == "USE DATABASE IRS990"
