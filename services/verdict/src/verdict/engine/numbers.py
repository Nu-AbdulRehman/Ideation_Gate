"""Exact arithmetic helpers. Everything is Decimal inside; rounding happens only on output."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

ZERO, FIVE = Decimal(0), Decimal(5)


def D(x: float | int | Decimal) -> Decimal:
    """Float -> Decimal through its shortest repr, so 3.5 stays 3.5 and 0.7 stays 0.7."""
    return x if isinstance(x, Decimal) else Decimal(repr(x)) if isinstance(x, float) else Decimal(x)


def clamp(x: Decimal, lo: Decimal = ZERO, hi: Decimal = FIVE) -> Decimal:
    return max(lo, min(hi, x))


def round_to(x: Decimal, places: int) -> float:
    return float(x.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def fmt(x: Decimal) -> str:
    """1 decimal place, trailing .0 kept off whole numbers: 25 -> '25', 10.666 -> '10.7'."""
    q = x.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return str(q.to_integral_value()) if q == q.to_integral_value() else str(q)


def fmt_score(x: Decimal) -> str:
    """Dimension scores always with one decimal: 2 -> '2.0'."""
    return str(x.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
