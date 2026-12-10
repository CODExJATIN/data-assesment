from pathlib import Path

from irs990.load.load import swap_sql
from irs990.load.rules import HAS_QUALITY_ISSUE_SQL, IS_CURRENT_SQL, RULES, after_load_sql, rule_insert_sql
from irs990.parse.build import build_rows
from irs990.parse.readers import read_lxml


def test_rules_are_replaced_as_a_set_on_every_load():
    statements = after_load_sql()
    assert statements[0].startswith("DELETE FROM LOGS.DATA_QUALITY_ISSUE WHERE RULE IN (")
    for rule in RULES:
        assert f"'{rule}'" in statements[0]
        assert rule_insert_sql(rule) in statements


def test_rule_insert_names_every_column():
    sql = rule_insert_sql("contractor_not_over_100k")
    assert "(OBJECT_ID, TABLE_NAME, ROW_SEQ, DETAIL, DETECTED_IN_BATCH, RULE)" in sql
    assert "COMP_FROM_ORG <= 100000" in sql


def test_is_current_uses_the_business_key_and_latest_return():
    assert "PARTITION BY EIN, TAX_PERIOD_END, RETURN_TYPE" in IS_CURRENT_SQL
    assert "ORDER BY RETURN_TS DESC, OBJECT_ID DESC" in IS_CURRENT_SQL


def test_updates_only_touch_rows_whose_value_changes():
    assert "IS DISTINCT FROM" in IS_CURRENT_SQL
    assert "IS DISTINCT FROM" in HAS_QUALITY_ISSUE_SQL


def test_rules_run_inside_the_load_transaction():
    statements = swap_sql()
    assert statements.index(IS_CURRENT_SQL) < statements.index("COMMIT")
    assert statements.index(HAS_QUALITY_ISSUE_SQL) > statements.index(IS_CURRENT_SQL)


def test_part_i_revenue_is_compared_with_part_viii():
    path = Path("data/202620139349302007_public.xml")
    rows = build_rows(read_lxml(path), "202620139349302007")
    issue = next(i for i in rows.issues if i.rule == "revenue_part_i_ne_part_viii")
    assert issue.detail == "total_revenue 481,754, IRS990/TotalRevenueGrp/TotalRevenueColumnAmt 21,995"
