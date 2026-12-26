"""Turning what people type into comparable values.

Deduplication only works if "Ahmed@Example.com " and "ahmed@example.com" are
recognised as the same email, and "0300 1234567", "+92 300 1234567" and
"923001234567" as the same phone. This module does that, and reads budgets
written the Pakistani way ("2 crore", "45 lakh").
"""

import re
from decimal import Decimal, InvalidOperation

import phonenumbers

from app.core.security import normalize_email as _normalize_email

LAKH = Decimal(100_000)
CRORE = Decimal(10_000_000)
_MULTIPLIERS: tuple[tuple[re.Pattern[str], Decimal], ...] = (
    (re.compile(r"(?<![a-z])(crores?|cr)(?![a-z])"), CRORE),
    (re.compile(r"(?<![a-z])(lakhs?|lacs?|lk)(?![a-z])"), LAKH),
    (re.compile(r"(?<![a-z])(millions?|mn)(?![a-z])"), Decimal(1_000_000)),
    (re.compile(r"(?<![a-z])(thousand|k)(?![a-z])"), Decimal(1_000)),
)


def normalize_email(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    return _normalize_email(value)


def normalize_phone(value: str | None, default_region: str = "PK") -> str | None:
    """'+92 300 1234567', '0300-1234567' → '+923001234567'. None if not a valid number."""
    if value is None or not value.strip():
        return None
    try:
        parsed = phonenumbers.parse(value, default_region)
    except phonenumbers.NumberParseException:
        return None
    if not phonenumbers.is_valid_number(parsed):
        return None
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def parse_budget(text: str | None) -> Decimal | None:
    """Read a budget: '2 crore' → 20000000, 'PKR 45 lakh' → 4500000,
    '45,000,000' → 45000000, '2.5 Cr' → 25000000. None if unclear.

    Ranges ('1.5 to 2 crore') use the upper value, since that is the most the
    customer said they can spend.
    """
    if text is None:
        return None
    lowered = text.lower().replace(",", "")
    lowered = re.sub(r"\b(pkr|rs\.?|rupees?)\b", " ", lowered)
    numbers = re.findall(r"\d+(?:\.\d+)?", lowered)
    if not numbers:
        return None
    try:
        amount = Decimal(numbers[-1])
    except InvalidOperation:
        return None
    for pattern, multiplier in _MULTIPLIERS:
        if pattern.search(lowered):
            amount *= multiplier
            break
    if amount <= 0 or amount >= Decimal("1e14"):
        return None
    return amount.quantize(Decimal("0.01"))


def split_name(full_name: str) -> tuple[str, str | None]:
    """'Ahmed Khan' → ('Ahmed', 'Khan'); 'Ahmed' → ('Ahmed', None)."""
    parts = full_name.strip().split(maxsplit=1)
    if not parts:
        return "", None
    return parts[0], parts[1] if len(parts) > 1 else None


def reference_prefix(organization_name: str) -> str:
    """Initials for inquiry references: 'Skyline Realty' → 'SR' (as SR-2026-1293).

    Same rule as migration 0003 used for organizations that already existed.
    """
    capitals = re.sub(r"[^A-Z]", "", organization_name.title())
    if not capitals:
        return "RL"
    prefix = capitals[:3]
    return prefix + "X" if len(prefix) == 1 else prefix
