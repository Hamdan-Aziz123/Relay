"""Unit tests: normalizing emails/phones, reading budgets, CSV safety (no database)."""

from decimal import Decimal

import pytest

from app.services.lead_service import _csv_safe
from app.services.normalization import (
    normalize_email,
    normalize_phone,
    parse_budget,
    reference_prefix,
    split_name,
)


@pytest.mark.parametrize(
    "raw",
    ["+92 300 1234567", "0300-1234567", "0300 123 4567", "+923001234567", "(0300) 1234567"],
)
def test_pakistani_mobile_numbers_normalize_to_one_value(raw: str) -> None:
    assert normalize_phone(raw, "PK") == "+923001234567"


def test_foreign_and_invalid_numbers() -> None:
    # +44 7400 123456 is the example UK mobile in libphonenumber's own data.
    # (07700 900xxx is reserved for TV dramas and is rejected by newer versions.)
    assert normalize_phone("+44 7400 123456", "PK") == "+447400123456"
    assert normalize_phone("12", "PK") is None
    assert normalize_phone("not a phone", "PK") is None
    assert normalize_phone("", "PK") is None
    assert normalize_phone(None, "PK") is None


def test_email_normalization() -> None:
    assert normalize_email("  Ahmed@Example.COM ") == "ahmed@example.com"
    assert normalize_email("") is None
    assert normalize_email(None) is None


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("2 crore", 20_000_000),
        ("PKR 45 lakh", 4_500_000),
        ("45,000,000", 45_000_000),
        ("2.5 Cr", 25_000_000),
        ("2cr", 20_000_000),
        ("1.5 to 2 crore", 20_000_000),
        ("Rs. 85,000", 85_000),
        ("3 million", 3_000_000),
        ("around 50k", 50_000),
        ("45 lac", 4_500_000),
    ],
)
def test_parse_budget(text: str, amount: int) -> None:
    assert parse_budget(text) == Decimal(amount)


@pytest.mark.parametrize("text", ["no idea", "0", "", None])
def test_parse_budget_unclear(text: str | None) -> None:
    assert parse_budget(text) is None


@pytest.mark.parametrize(
    ("name", "prefix"),
    [
        ("Skyline Realty", "SR"),
        ("Brightline Marketing", "BM"),
        ("Relay", "RX"),
        ("Ali & Sons (Pvt) Ltd", "ASP"),
    ],
)
def test_reference_prefix(name: str, prefix: str) -> None:
    assert reference_prefix(name) == prefix


def test_split_name() -> None:
    assert split_name("Ahmed Khan") == ("Ahmed", "Khan")
    assert split_name("  Ahmed  ") == ("Ahmed", None)
    assert split_name("Muhammad Ali Raza") == ("Muhammad", "Ali Raza")


@pytest.mark.parametrize(
    ("value", "safe"),
    [
        ("=HYPERLINK(1)", "'=HYPERLINK(1)"),
        ("+92 300", "'+92 300"),
        ("@cmd", "'@cmd"),
        ("Ahmed", "Ahmed"),
        (None, ""),
    ],
)
def test_csv_cells_cannot_start_formulas(value: str | None, safe: str) -> None:
    assert _csv_safe(value) == safe
