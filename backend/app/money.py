"""Money helpers. All money is integer cents (D2); never use floats for totals."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

Cents = int

_CENT = Decimal("0.01")


def to_cents(value: Decimal | str | int | float | None) -> Cents | None:
    """Convert a decimal amount ("12.345", Decimal) to cents, half-up.

    Empty strings and None give None. Floats go through str() so 0.1 stays 0.10.
    """
    if value is None:
        return None
    if isinstance(value, float):
        value = repr(value)
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
    try:
        amount = Decimal(value)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"not a money amount: {value!r}") from exc
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def from_cents(cents: Cents | None) -> Decimal | None:
    if cents is None:
        return None
    return (Decimal(cents) / 100).quantize(_CENT)


def apply_rate(cents: Cents | None, rate: Decimal | str) -> Cents | None:
    """Multiply an amount in cents by a rate (exchange rate, multiplier), half-up."""
    if cents is None:
        return None
    return int((Decimal(cents) * Decimal(rate)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
