from __future__ import annotations

import argparse
import json
from pathlib import Path

from irs990.load.connect import Target, connect, load_env
from irs990.load.schema import ANALYTICS_TABLES, TABLES, qualified

CHECKED = [*ANALYTICS_TABLES, "DATA_QUALITY_ISSUE"]


def table_check_sql(table: str) -> str:
    key = ", ".join(k.upper() for k in TABLES[table]["key"])
    return (
        f"SELECT '{table}', COUNT(*), COUNT(DISTINCT {key}), TO_VARCHAR(HASH_AGG(*)) FROM {qualified(table)}"
    )


def check_sql(tables: list[str] = CHECKED) -> str:
    return "\nUNION ALL\n".join(table_check_sql(t) for t in tables)


def read_state(conn) -> dict[str, dict]:
    return {
        table: {"rows": rows, "distinct_keys": keys, "checksum": checksum}
        for table, rows, keys, checksum in conn.cursor().execute(check_sql())
    }


def duplicate_tables(state: dict[str, dict]) -> list[str]:
    return [t for t, s in state.items() if s["rows"] != s["distinct_keys"]]


def assert_unique(state: dict[str, dict]) -> None:
    bad = duplicate_tables(state)
    if bad:
        detail = ", ".join(f"{t} {state[t]['rows']:,} rows / {state[t]['distinct_keys']:,} keys" for t in bad)
        raise SystemExit(f"duplicate keys found: {detail}")


def show(state: dict[str, dict]) -> None:
    for table, s in state.items():
        ok = "ok" if s["rows"] == s["distinct_keys"] else "DUPLICATES"
        print(f"{table:<22}{s['rows']:>10,} rows {s['distinct_keys']:>10,} keys  {ok:<10} {s['checksum']}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Check keys are unique and print a checksum of each table.")
    parser.add_argument("--save", type=Path, help="write the result to this JSON file")
    parser.add_argument("--compare", type=Path, help="compare with a JSON file saved earlier")
    args = parser.parse_args(argv)
    load_env()
    with connect(Target()) as conn:
        state = read_state(conn)
    show(state)
    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(json.dumps(state, indent=1))
    if args.compare:
        before = json.loads(args.compare.read_text())
        changed = [t for t in state if before.get(t) != state[t]]
        print("identical to " + str(args.compare) if not changed else f"CHANGED: {', '.join(changed)}")
        if changed:
            raise SystemExit(1)
    assert_unique(state)


if __name__ == "__main__":
    main()
