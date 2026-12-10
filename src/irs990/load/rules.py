from __future__ import annotations

from irs990.load.schema import LOGS, qualified

FILING = qualified("FILING")
PERSON = qualified("PERSON")
ISSUES = f"{LOGS}.DATA_QUALITY_ISSUE"


def balance_rule(form: str) -> str:
    return f"""
SELECT OBJECT_ID, 'filing', 0,
    TOTAL_ASSETS_EOY || ' - ' || TOTAL_LIABILITIES_EOY || ' = ' || (TOTAL_ASSETS_EOY - TOTAL_LIABILITIES_EOY)
        || ', reported net assets ' || NET_ASSETS_EOY,
    BATCH_ID
FROM {FILING}
WHERE RETURN_TYPE = '{form}'
    AND TOTAL_ASSETS_EOY - TOTAL_LIABILITIES_EOY <> NET_ASSETS_EOY
"""


RULES = {
    "assets_minus_liabilities_ne_net_assets": balance_rule("990"),
    "pf_assets_minus_liabilities_ne_net_assets": balance_rule("990PF"),
    "ez_revenue_minus_expenses_ne_excess": f"""
SELECT OBJECT_ID, 'filing', 0,
    TOTAL_REVENUE || ' - ' || TOTAL_EXPENSES || ' = ' || (TOTAL_REVENUE - TOTAL_EXPENSES)
        || ', reported ' || REVENUE_LESS_EXPENSES,
    BATCH_ID
FROM {FILING}
WHERE RETURN_TYPE = '990EZ'
    AND TOTAL_REVENUE - TOTAL_EXPENSES <> REVENUE_LESS_EXPENSES
""",
    "contractor_not_over_100k": f"""
SELECT p.OBJECT_ID, 'person', p.SEQ, p.NAME || ', ' || p.COMP_FROM_ORG, f.BATCH_ID
FROM {PERSON} p JOIN {FILING} f ON f.OBJECT_ID = p.OBJECT_ID
WHERE p.SOURCE = 'contractor' AND p.COMP_FROM_ORG <= 100000
""",
}


def rule_insert_sql(rule: str) -> str:
    columns = "OBJECT_ID, TABLE_NAME, ROW_SEQ, DETAIL, DETECTED_IN_BATCH, RULE"
    return f"INSERT INTO {ISSUES} ({columns}) SELECT *, '{rule}' FROM ({RULES[rule].strip()})"


IS_CURRENT_SQL = f"""
UPDATE {FILING} f SET IS_CURRENT = c.IS_CURRENT
FROM (
    SELECT OBJECT_ID, ROW_NUMBER() OVER (
        PARTITION BY EIN, TAX_PERIOD_END, RETURN_TYPE ORDER BY RETURN_TS DESC, OBJECT_ID DESC
    ) = 1 AS IS_CURRENT
    FROM {FILING}
) c
WHERE f.OBJECT_ID = c.OBJECT_ID AND f.IS_CURRENT IS DISTINCT FROM c.IS_CURRENT
"""

HAS_QUALITY_ISSUE_SQL = f"""
UPDATE {FILING} f SET HAS_QUALITY_ISSUE = c.HAS_ISSUE
FROM (
    SELECT OBJECT_ID, OBJECT_ID IN (SELECT OBJECT_ID FROM {ISSUES}) AS HAS_ISSUE FROM {FILING}
) c
WHERE f.OBJECT_ID = c.OBJECT_ID AND f.HAS_QUALITY_ISSUE IS DISTINCT FROM c.HAS_ISSUE
"""


def after_load_sql() -> list[str]:
    names = ", ".join(f"'{r}'" for r in RULES)
    return [
        f"DELETE FROM {ISSUES} WHERE RULE IN ({names})",
        *(rule_insert_sql(r) for r in RULES),
        IS_CURRENT_SQL,
        HAS_QUALITY_ISSUE_SQL,
    ]
