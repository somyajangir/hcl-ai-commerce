"""Budget check. remaining = annual_budget - spent (spent already includes committed POs).
The check uses the subtotal WITHOUT GST. Example: CC-PUN-IT remaining 18,50,000, request 15,06,000 -> ok, 3,44,000 left."""
from decimal import Decimal

from app.models import CostCenter
from app.money import q2


def remaining(cc: CostCenter) -> Decimal:
    return q2(Decimal(cc.annual_budget) - Decimal(cc.spent))


def check(cc: CostCenter, subtotal: Decimal) -> dict:
    rem = remaining(cc)
    return {"remaining_before": rem, "remaining_after": q2(rem - subtotal), "ok": subtotal <= rem}
