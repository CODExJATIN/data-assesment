import pytest

from irs990.load.connect import Target, login_options


def test_login_options_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("SNOWFLAKE_ACCOUNT", "xy12345.ap-southeast-1")
    monkeypatch.setenv("SNOWFLAKE_USER", "loader")
    monkeypatch.setenv("SNOWFLAKE_PASSWORD", "secret")
    monkeypatch.setenv("SNOWFLAKE_AUTHENTICATOR", "")
    assert login_options() == {"account": "xy12345.ap-southeast-1", "user": "loader", "password": "secret"}


def test_missing_account_stops_with_a_clear_message(monkeypatch):
    monkeypatch.delenv("SNOWFLAKE_ACCOUNT", raising=False)
    monkeypatch.setenv("SNOWFLAKE_USER", "loader")
    with pytest.raises(SystemExit, match="SNOWFLAKE_ACCOUNT"):
        login_options()


def test_defaults_when_not_set(monkeypatch):
    for name in ("SNOWFLAKE_ROLE", "SNOWFLAKE_WAREHOUSE", "SNOWFLAKE_DATABASE"):
        monkeypatch.delenv(name, raising=False)
    assert Target() == Target(warehouse="COMPUTE_WH", role="IRS990_ROLE", database="IRS990")


def test_key_file_uses_key_pair_login(monkeypatch):
    monkeypatch.setenv("SNOWFLAKE_ACCOUNT", "xy12345.ap-southeast-1")
    monkeypatch.setenv("SNOWFLAKE_USER", "loader")
    monkeypatch.setenv("SNOWFLAKE_PASSWORD", "")
    monkeypatch.setenv("SNOWFLAKE_AUTHENTICATOR", "")
    monkeypatch.setenv("SNOWFLAKE_PRIVATE_KEY_FILE", "~/keys/loader.p8")
    monkeypatch.setenv("HOME", "/home/someone")
    options = login_options()
    assert options["private_key_file"] == "/home/someone/keys/loader.p8"
    assert options["authenticator"] == "SNOWFLAKE_JWT"
