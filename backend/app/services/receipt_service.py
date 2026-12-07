"""Goods receipt (GRN): records what really arrived against a PO."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.database import lock
from app.errors import BusinessRuleError, Conflict
from app.models import AppUser, GoodsReceipt, GrnLine, PoLine, PurchaseOrder
from app.services import po_service
from app.services.repo import audit, get_po


def next_grn_number(db: Session) -> str:
    yy = f"{config.BUSINESS_DATE.year % 100:02d}"
    prefix = f"GRN-{yy}-"
    existing = db.scalars(select(GoodsReceipt.grn_no).where(GoodsReceipt.grn_no.like(prefix + "%"))).all()
    last = max([int(n.rsplit("-", 1)[1]) for n in existing] or [0])
    return f"{prefix}{last + 1:04d}"


def record_receipt(db: Session, user: AppUser, po_id: int, lines: list[dict]) -> PurchaseOrder:
    po = get_po(db, user.organization_id, po_id)
    if po.status in ("CANCELED", "CLOSED"):
        raise Conflict(f"This purchase order is {po.status} and cannot receive goods.")
    if not any(l["qty_received"] > 0 for l in lines):
        raise BusinessRuleError("Enter at least one received quantity.")

    # Lock the PO lines so two clerks cannot both receive the last units at once
    po_lines = {l.id: l for l in db.scalars(lock(select(PoLine).where(PoLine.po_id == po.id)))}
    already = po_service.received_by_line(db, po)

    grn = GoodsReceipt(grn_no=next_grn_number(db), po_id=po.id, received_at=datetime.utcnow(), received_by=user.id)
    for l in lines:
        pl = po_lines.get(l["po_line_id"])
        if pl is None:
            raise BusinessRuleError("A receipt line does not belong to this purchase order.")
        got, bad = l["qty_received"], l["qty_damaged"]
        if got < 0 or bad < 0 or bad > got:
            raise BusinessRuleError("Quantities must be zero or more, and damaged cannot exceed received.")
        if already.get(pl.id, {"received": 0})["received"] + got > pl.qty_ordered:
            raise BusinessRuleError(f"Cannot receive more than ordered for {pl.sku} "
                                    f"(ordered {pl.qty_ordered}, already received "
                                    f"{already.get(pl.id, {'received': 0})['received']}).")
        if got > 0:
            grn.lines.append(GrnLine(po_line_id=pl.id, qty_received=got, qty_damaged=bad))
    db.add(grn)
    db.flush()

    # PO status: every line fully received -> RECEIVED, otherwise PARTLY_RECEIVED
    after = po_service.received_by_line(db, po)
    full = all(after.get(pl.id, {"received": 0})["received"] >= pl.qty_ordered for pl in po_lines.values())
    po.status = "RECEIVED" if full else "PARTLY_RECEIVED"
    audit(db, po.organization_id, user.id, "GOODS_RECEIVED", "purchase_order", po.id, grn.grn_no)
    return po
