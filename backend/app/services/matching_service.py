"""Three-way match: PO (what we ordered) vs goods receipt (what arrived) vs invoice (what the supplier bills).

Rules (docs/DESIGN.md section 5):
  1. Price: variance % = (invoice price - PO price) / PO price * 100. MORE than 1% -> ON_HOLD (exactly 1% passes).
  2. Quantity [our extra rule]: billed quantity must not be more than the good quantity received.
  3. Everything fine -> MATCHED if the invoiced lines have fully arrived, MATCHED_PARTIAL if a billed line is only
     partly delivered (backorder).
Official examples: 7,650 vs 7,500 = +2.0% -> ON_HOLD ; 12 of 20 chairs delivered and billed -> MATCHED_PARTIAL.
"""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.models import Invoice, InvoiceLine, PurchaseOrder
from app.money import q2
from app.services import po_service


def good_received(db: Session, po: PurchaseOrder) -> dict[str, int]:
    """Good (not damaged) quantity received per SKU."""
    rec = po_service.received_by_line(db, po)
    out: dict[str, int] = {}
    for l in po.lines:
        r = rec.get(l.id, {"received": 0, "damaged": 0})
        out[l.sku] = out.get(l.sku, 0) + r["received"] - r["damaged"]
    return out


def good_status(received: dict[str, int], ordered: dict[str, int], invoiced_skus: list[str]) -> str:
    """MATCHED when every invoiced line has fully arrived; MATCHED_PARTIAL when an invoiced line still has a backorder
    (e.g. 12 of 20 chairs received and billed = 8 on backorder). Lines that are not on this invoice do not matter."""
    complete = all(received.get(s, 0) >= ordered.get(s, 0) for s in invoiced_skus)
    return "MATCHED" if complete else "MATCHED_PARTIAL"


def match_invoice(db: Session, po: PurchaseOrder, lines: list[dict], exclude_invoice_id: int | None = None) -> dict:
    """lines = [{'sku', 'quantity', 'unit_price'}]. Returns status, variance numbers and a plain-English reason."""
    po_price = {l.sku: Decimal(l.unit_price) for l in po.lines}
    ordered = {l.sku: l.qty_ordered for l in po.lines}
    received = good_received(db, po)

    # quantity already billed by OTHER invoices on this PO
    other = db.scalars(select(InvoiceLine).join(Invoice, Invoice.id == InvoiceLine.invoice_id)
                       .where(Invoice.po_id == po.id)).all()
    billed_before: dict[str, int] = {}
    for il in other:
        if exclude_invoice_id and il.invoice_id == exclude_invoice_id:
            continue
        billed_before[il.sku] = billed_before.get(il.sku, 0) + il.quantity

    worst_pct, variance_amount = Decimal("0"), Decimal("0")
    price_reasons, qty_reasons = [], []
    for ln in lines:
        sku, qty, price = ln["sku"], ln["quantity"], Decimal(ln["unit_price"])
        if sku not in po_price:
            qty_reasons.append(f"{sku} is not on the purchase order")
            continue
        pct = (price - po_price[sku]) / po_price[sku] * 100
        variance_amount += (price - po_price[sku]) * qty
        worst_pct = max(worst_pct, pct)
        if pct > config.PRICE_TOLERANCE_PCT:
            price_reasons.append(f"{sku}: invoice price {q2(price)} vs PO price {q2(po_price[sku])} "
                                 f"(+{q2(pct)}%, tolerance {config.PRICE_TOLERANCE_PCT}%)")
        if qty + billed_before.get(sku, 0) > received.get(sku, 0):
            qty_reasons.append(f"{sku}: billed {qty + billed_before.get(sku, 0)} but only "
                               f"{received.get(sku, 0)} received")

    if price_reasons:
        status, reason = "ON_HOLD", "Price variance - " + "; ".join(price_reasons)
    elif qty_reasons:
        status, reason = "ON_HOLD", "Quantity mismatch - " + "; ".join(qty_reasons)
    else:
        status, reason = good_status(received, ordered, [ln["sku"] for ln in lines]), ""
    return {"status": status, "variance_pct": q2(worst_pct), "variance_amount": q2(variance_amount), "reason": reason}
