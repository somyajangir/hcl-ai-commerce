"""Money helpers. All money is Decimal rounded half-up to 2 places (never float)."""
from decimal import ROUND_HALF_UP, Decimal

from app import config

TWO = Decimal("0.01")


def q2(value) -> Decimal:
    """Round to 2 decimal places, half up (2.345 -> 2.35)."""
    return Decimal(value).quantize(TWO, rounding=ROUND_HALF_UP)


def gst_on(subtotal: Decimal) -> Decimal:
    return q2(Decimal(subtotal) * config.GST_RATE)


def money_str(value) -> str:
    """JSON-safe money: '1506000.00' (strings avoid float problems in JavaScript)."""
    return str(q2(value))
