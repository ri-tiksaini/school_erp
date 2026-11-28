"""Exact integer-paise money arithmetic and Indian currency formatting."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from core.exceptions import ValidationError


def to_paise(value: str | int | Decimal) -> int:
    """Convert a rupee amount into exact integer paise while rejecting floats."""
    if isinstance(value, bool) or isinstance(value, float):
        raise TypeError("Float and bool are forbidden for money; pass str, int, or Decimal.")

    if isinstance(value, int):
        return value * 100

    if isinstance(value, str):
        cleaned = value.strip().replace("₹", "").replace(",", "").replace(" ", "")
        if not cleaned:
            raise ValidationError("Amount cannot be empty.", field="amount")
        try:
            dec = Decimal(cleaned)
        except InvalidOperation as exc:
            raise ValidationError(f"Invalid money amount: {value!r}", field="amount") from exc
    elif isinstance(value, Decimal):
        dec = value
    else:
        raise TypeError(f"Unsupported money input type: {type(value).__name__}")

    if not dec.is_finite():
        raise ValidationError("Money amount must be finite.", field="amount")

    exponent = dec.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        raise ValidationError(
            "Money amount cannot have more than 2 decimal places.",
            field="amount",
        )

    paise_dec = (dec * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(paise_dec)


def _format_indian_integer(n: int) -> str:
    digits = str(abs(n))
    if len(digits) <= 3:
        return digits
    last_three = digits[-3:]
    rest = digits[:-3]
    groups: list[str] = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    groups.reverse()
    return f"{','.join(groups)},{last_three}"


def format_inr(paise: int, *, symbol: str = "₹") -> str:
    """Format integer paise using Indian digit grouping (e.g. ₹ 1,23,456.78)."""
    if isinstance(paise, bool) or not isinstance(paise, int):
        raise TypeError("paise must be an int.")

    negative = paise < 0
    abs_paise = abs(paise)
    rupees, rem_paise = divmod(abs_paise, 100)
    formatted = f"{symbol} {_format_indian_integer(rupees)}.{rem_paise:02d}"
    return f"-{formatted}" if negative else formatted


def split(amount_paise: int, ratios: Sequence[int | Decimal]) -> list[int]:
    """Allocate integer paise across ratios using largest-remainder so totals always match."""
    if isinstance(amount_paise, bool) or not isinstance(amount_paise, int):
        raise TypeError("amount_paise must be an int.")
    if not ratios:
        raise ValidationError("At least one ratio is required.", field="ratios")

    dec_ratios: list[Decimal] = []
    for ratio in ratios:
        if isinstance(ratio, bool) or isinstance(ratio, float):
            raise TypeError("Ratios must be int or Decimal, never float.")
        dec = Decimal(ratio)
        if not dec.is_finite() or dec < 0:
            raise ValidationError("Ratios must be finite and non-negative.", field="ratios")
        dec_ratios.append(dec)

    total_ratio = sum(dec_ratios, Decimal("0"))
    if total_ratio <= 0:
        raise ValidationError("Sum of ratios must be greater than zero.", field="ratios")

    sign = -1 if amount_paise < 0 else 1
    abs_amount = abs(amount_paise)

    exact_shares = [(Decimal(abs_amount) * r) / total_ratio for r in dec_ratios]
    floors = [int(share) for share in exact_shares]
    remainder = abs_amount - sum(floors)

    order = sorted(
        range(len(exact_shares)),
        key=lambda idx: (exact_shares[idx] - floors[idx], -idx),
        reverse=True,
    )
    for idx in order[:remainder]:
        floors[idx] += 1

    return [sign * part for part in floors]
