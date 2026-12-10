from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REQUIRED = ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER")
OPTIONAL = {
    "SNOWFLAKE_PASSWORD": "password",
    "SNOWFLAKE_AUTHENTICATOR": "authenticator",
    "SNOWFLAKE_PRIVATE_KEY_FILE": "private_key_file",
    "SNOWFLAKE_PRIVATE_KEY_FILE_PWD": "private_key_file_pwd",
}


def load_env(path: Path = Path(".env")) -> None:
    from dotenv import load_dotenv

    load_dotenv(path, override=False)


@dataclass(frozen=True)
class Target:
    warehouse: str = field(default_factory=lambda: os.environ.get("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"))
    role: str = field(default_factory=lambda: os.environ.get("SNOWFLAKE_ROLE", "IRS990_ROLE"))
    database: str = field(default_factory=lambda: os.environ.get("SNOWFLAKE_DATABASE", "IRS990"))


def login_options() -> dict[str, str]:
    missing = [name for name in REQUIRED if not os.environ.get(name)]
    if missing:
        raise SystemExit(f"missing in .env: {', '.join(missing)} (see .env.example)")
    options = {"account": os.environ["SNOWFLAKE_ACCOUNT"], "user": os.environ["SNOWFLAKE_USER"]}
    for name, option in OPTIONAL.items():
        if os.environ.get(name):
            options[option] = os.environ[name]
    if "private_key_file" in options:
        options["private_key_file"] = os.path.expanduser(options["private_key_file"])
        options.setdefault("authenticator", "SNOWFLAKE_JWT")
    return options


def connect(target: Target | None = None, use_database: bool = True):
    import snowflake.connector

    load_env()
    target = target or Target()
    conn = snowflake.connector.connect(**login_options(), login_timeout=600, server_session_keep_alive=False)
    cursor = conn.cursor()
    cursor.execute("ALTER SESSION SET TIMEZONE = 'UTC'")
    cursor.execute(f"USE ROLE {target.role}")
    cursor.execute(f"USE WAREHOUSE {target.warehouse}")
    if use_database:
        cursor.execute(f"USE DATABASE {target.database}")
    return conn
