from __future__ import annotations

import argparse

from irs990.load.connect import Target, connect, load_env
from irs990.load.schema import setup_sql


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Create the IRS990 database, schemas and tables in Snowflake (settings from .env)."
    )
    parser.add_argument("--print", action="store_true", help="only print the SQL")
    args = parser.parse_args(argv)
    load_env()
    target = Target()
    if args.print:
        print(";\n\n".join(setup_sql(target.database)) + ";")
        return
    with connect(target, use_database=False) as conn:
        cursor = conn.cursor()
        exists = bool(cursor.execute(f"SHOW DATABASES LIKE '{target.database}'").fetchall())
        for statement in setup_sql(target.database, create_database=not exists):
            cursor.execute(statement)
            print(statement.splitlines()[0])


if __name__ == "__main__":
    main()
