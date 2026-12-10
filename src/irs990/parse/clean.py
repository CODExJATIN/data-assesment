from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

TRUE_VALUES = {"true", "1", "X"}
FALSE_VALUES = {"false", "0"}
PLACEHOLDER_TEXT = {"N/A", "NA", "N A", "NONE", "NOT APPLICABLE", "NULL", "UNKNOWN", "0", ".", "-", "X"}
PLACEHOLDER_WEBSITES = PLACEHOLDER_TEXT | {"WWW.", "SEE SCHEDULE O"}
WEBSITE_PREFIX = re.compile(r"^(https?:?/*)?(www\.)?", re.IGNORECASE)
DOMAIN = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?")
PLACEHOLDER_NAMES = {"NONE", "N/A", "NA"}
BIGINT_MAX = 2**63 - 1

WHOLE_NUMBER = re.compile(r"-?\d+")
FULL_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
YEAR_MONTH = re.compile(r"\d{4}-\d{2}")
NAME_NOISE = re.compile(r"[^A-Z0-9 ]")
NAME_TITLES = re.compile(r"\b(PHD|MD|JR|SR|DR|MR|MRS|MS|ESQ|CPA|DDS|EDD|DO|RN|II|III|IV)\b")
PLACEHOLDER_RECIPIENT = re.compile(
    r"\b(SEE ATTACHED|SEE STATEMENT|SEE SCHEDULE|SEE LIST|ATTACHED|VARIOUS|MISC|MISCELLANEOUS)\b"
)


class CleaningError(ValueError):
    pass


def to_bool(raw: str) -> bool:
    if raw in TRUE_VALUES:
        return True
    if raw in FALSE_VALUES:
        return False
    raise CleaningError(raw)


def to_amount(raw: str) -> int | None:
    if raw.upper() == "RESTRICTED":
        return None
    if not WHOLE_NUMBER.fullmatch(raw):
        raise CleaningError(raw)
    value = int(raw)
    if abs(value) > BIGINT_MAX:
        raise CleaningError(raw)
    return value


def to_int(raw: str) -> int:
    if not WHOLE_NUMBER.fullmatch(raw):
        raise CleaningError(raw)
    return int(raw)


def to_decimal(raw: str) -> Decimal:
    try:
        value = Decimal(raw)
    except InvalidOperation as error:
        raise CleaningError(raw) from error
    if not value.is_finite():
        raise CleaningError(raw)
    return value


def to_date(raw: str) -> date:
    if FULL_DATE.fullmatch(raw):
        return date.fromisoformat(raw)
    if YEAR_MONTH.fullmatch(raw):
        return date.fromisoformat(raw + "-01")
    raise CleaningError(raw)


def is_month_only(raw: str) -> bool:
    return bool(YEAR_MONTH.fullmatch(raw))


def to_timestamp(raw: str) -> datetime:
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as error:
        raise CleaningError(raw) from error
    if value.tzinfo is None:
        raise CleaningError(raw)
    return value


def to_ein(raw: str) -> str:
    if not re.fullmatch(r"\d{9}", raw):
        raise CleaningError(raw)
    return raw


def split_zip(raw: str) -> tuple[str, str | None]:
    if re.fullmatch(r"\d{5}", raw):
        return raw, None
    if re.fullmatch(r"\d{9}", raw):
        return raw[:5], raw[5:]
    if re.fullmatch(r"\d{5}-\d{4}", raw):
        return raw[:5], raw[6:]
    raise CleaningError(raw)


def to_website(raw: str) -> str | None:
    value = raw.strip()
    return None if value.upper() in PLACEHOLDER_WEBSITES else value


def to_text(raw: str) -> str:
    return raw


def blank_placeholder(raw: str | None) -> str | None:
    return None if raw is None or normalize_name(raw) in PLACEHOLDER_TEXT else raw


def upper_text(raw: str | None) -> str | None:
    return normalize_name(raw) or None if raw is not None else None


def normalize_website(raw: str | None) -> str | None:
    if raw is None:
        return None
    value = WEBSITE_PREFIX.sub("", raw.strip().lower()).rstrip("/")
    return value if DOMAIN.fullmatch(value) else None


def normalize_name(raw: str) -> str:
    return " ".join(raw.upper().split())


def match_name(raw: str) -> str:
    cleaned = NAME_NOISE.sub(" ", normalize_name(raw))
    return " ".join(NAME_TITLES.sub(" ", cleaned).split())


def is_placeholder_name(raw: str | None) -> bool:
    return raw is not None and normalize_name(raw) in PLACEHOLDER_NAMES


def is_placeholder_recipient(raw: str | None) -> bool:
    return raw is not None and bool(PLACEHOLDER_RECIPIENT.search(normalize_name(raw)))


CLEANERS = {
    "amount": to_amount,
    "bool": to_bool,
    "int": to_int,
    "decimal": to_decimal,
    "date": to_date,
    "timestamp": to_timestamp,
    "ein": to_ein,
    "website": to_website,
    "text": to_text,
}
