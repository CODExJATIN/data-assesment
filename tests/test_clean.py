from datetime import date, timedelta
from decimal import Decimal

import pytest

from irs990.parse.clean import (
    CleaningError,
    is_month_only,
    is_placeholder_name,
    is_placeholder_recipient,
    match_name,
    normalize_name,
    split_zip,
    to_amount,
    to_bool,
    to_date,
    to_decimal,
    to_ein,
    to_int,
    to_timestamp,
    to_website,
)


@pytest.mark.parametrize(
    "raw, expected", [("true", True), ("1", True), ("X", True), ("false", False), ("0", False)]
)
def test_yes_no_is_written_five_ways(raw, expected):
    assert to_bool(raw) is expected


def test_unknown_yes_no_is_an_error():
    with pytest.raises(CleaningError):
        to_bool("yes")


def test_amounts_keep_negatives_and_large_values():
    assert to_amount("-25655") == -25655
    assert to_amount("50348152832") == 50_348_152_832


def test_restricted_amount_becomes_null():
    assert to_amount("RESTRICTED") is None


@pytest.mark.parametrize("raw", ["12.50", "1,000", "abc", "99999999999999999999"])
def test_amount_that_is_not_a_whole_number_is_an_error(raw):
    with pytest.raises(CleaningError):
        to_amount(raw)


def test_counts_and_decimals():
    assert to_int("307") == 307
    assert to_decimal("37.50") == Decimal("37.50")
    assert to_decimal("10.") == Decimal("10")
    with pytest.raises(CleaningError):
        to_decimal("NaN")


def test_year_month_date_becomes_first_of_month():
    assert to_date("2025-04") == date(2025, 4, 1)
    assert is_month_only("2025-04")
    assert not is_month_only("2025-04-30")


def test_timestamps_keep_their_time_zone():
    utc = to_timestamp("2026-01-13T21:30:08Z")
    eastern = to_timestamp("2026-01-13T16:30:08-05:00")
    assert utc == eastern
    assert eastern.utcoffset() == timedelta(hours=-5)


def test_timestamp_without_time_zone_is_an_error():
    with pytest.raises(CleaningError):
        to_timestamp("2026-01-13T21:30:08")


def test_ein_keeps_leading_zero():
    assert to_ein("012345678") == "012345678"
    with pytest.raises(CleaningError):
        to_ein("12345")


@pytest.mark.parametrize(
    "raw, expected",
    [("14221", ("14221", None)), ("142214531", ("14221", "4531")), ("14221-4531", ("14221", "4531"))],
)
def test_zip_is_split(raw, expected):
    assert split_zip(raw) == expected


def test_placeholder_website_becomes_null():
    assert to_website("N/A") is None
    assert to_website(" www.caring.org ") == "www.caring.org"


def test_names():
    assert normalize_name("  Gerald   Macdonald ") == "GERALD MACDONALD"
    assert match_name("Gerald Macdonald PhD") == match_name("GERALD MACDONALD")
    assert match_name("LLOYD KITCHEN III") == match_name("LLOYD KITCHEN")
    assert is_placeholder_name("None")
    assert not is_placeholder_name("Amy Corbett")


def test_placeholder_recipients():
    assert is_placeholder_recipient("MISC RECIPIENTS")
    assert is_placeholder_recipient("See attached statement A")
    assert not is_placeholder_recipient("DEADWOOD HISTORY INC")


@pytest.mark.parametrize(
    "raw, expected",
    [("N/A", None), ("none", None), ("Not Applicable", None), ("0", None), (".", None), ("Rent", "Rent")],
)
def test_placeholder_text_becomes_null(raw, expected):
    from irs990.parse.clean import blank_placeholder

    assert blank_placeholder(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("WWW.NAWBO.ORG/", "nawbo.org"),
        ("https://www.nawbo.org/philadelphia", "nawbo.org/philadelphia"),
        ("httpskingdomsoundethiopia.org", "kingdomsoundethiopia.org"),
        ("httpswww.isablefoundation.org", "isablefoundation.org"),
        ("520-370-2959", None),
        ("HHFFOUNDATIONINC@GMAIL", None),
        ("Roland Park Foundation.org", None),
    ],
)
def test_website_is_normalized_for_matching(raw, expected):
    from irs990.parse.clean import normalize_website

    assert normalize_website(raw) == expected


def test_city_is_upper_case_with_single_spaces():
    from irs990.parse.clean import upper_text

    assert upper_text("Fayetteville") == upper_text("FAYETTEVILLE") == "FAYETTEVILLE"
    assert upper_text("san  diego ") == "SAN DIEGO"
