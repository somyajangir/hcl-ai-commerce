"""Purchase orders. Created inside the final-approval transaction (see approval_service._finish_approval)."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config
from app.errors import BusinessRuleError
from app.models import CatalogItem, Organization, PoLine, PurchaseOrder, Requisition
from app.money import gst_on, money_str, q2
from app.services import budget_service
from app.services.repo import get_cost_center


def next_po_number(db: Session, org: Organization) -> str:
    """PO-<ORG>-<YY>-<5 digit sequence>, e.g. PO-MI-26-00794. Sequence = highest existing for this company + 1."""
    yy = f"{config.BUSINESS_DATE.year % 100:02d}"
    prefix = f"PO-{org.short_code}-{yy}-"
    existing = db.scalars(select(PurchaseOrder.po_no).where(PurchaseOrder.po_no.like(prefix + "%"))).all()
    last = max([int(n.rsplit("-", 1)[1]) for n in existing] or [0])
    return f"{prefix}{last + 1:05d}"


def create_pos_for_requisition(db: Session, req: Requisition) -> list[PurchaseOrder]:
    """One PO per supplier. Re-checks the budget under a row lock, then commits it (spent += subtotal)."""
    org = db.get(Organization, req.organization_id)
    cc = get_cost_center(db, req.organization_id, req.cost_center_id, for_update=True)  # lock the budget row
    if not budget_service.check(cc, Decimal(req.subtotal))["ok"]:
        raise BusinessRuleError(f"remaining budget is {budget_service.remaining(cc)}, requisition needs {req.subtotal}.")

    by_supplier: dict[int, list] = defaultdict(list)
    for line in req.lines:
        item = db.scalars(select(CatalogItem).where(CatalogItem.sku == line.sku)).first()
        by_supplier[item.supplier_id].append((line, item))

    pos = []
    for supplier_id, pairs in by_supplier.items():
        subtotal = q2(sum(Decimal(l.line_total) for l, _ in pairs))
        gst = gst_on(subtotal)
        po = PurchaseOrder(po_no=next_po_number(db, org), organization_id=req.organization_id,
                           requisition_id=req.id, supplier_id=supplier_id, status="ISSUED",
                           payment_terms_days=org.payment_terms_days, issue_date=config.BUSINESS_DATE,
                           subtotal=subtotal, gst=gst, total=q2(subtotal + gst))
        for line, item in pairs:
            po.lines.append(PoLine(sku=line.sku, qty_ordered=line.quantity, unit_price=line.unit_price,
                                   promised_date=config.BUSINESS_DATE + timedelta(days=item.lead_time_days)))
        db.add(po)
        db.flush()  # flush now so the next PO number sees this one; UNIQUE(requisition, supplier) enforced here
        pos.append(po)
    cc.spent = q2(Decimal(cc.spent) + Decimal(req.subtotal))   # commit the budget
    return pos


def received_by_line(db: Session, po: PurchaseOrder) -> dict[int, dict]:
    """{po_line_id: {'received': n, 'damaged': n}} summed over all receipts."""
    from app.models import GoodsReceipt, GrnLine
    rows = db.execute(select(GrnLine.po_line_id, func.sum(GrnLine.qty_received), func.sum(GrnLine.qty_damaged))
                      .join(GoodsReceipt, GoodsReceipt.id == GrnLine.grn_id)
                      .where(GoodsReceipt.po_id == po.id).group_by(GrnLine.po_line_id)).all()
    return {r[0]: {"received": int(r[1] or 0), "damaged": int(r[2] or 0)} for r in rows}


def po_to_dict(db: Session, po: PurchaseOrder, detail: bool = True) -> dict:
    rec = received_by_line(db, po)
    names = {i.sku: i.name for i in db.scalars(select(CatalogItem).where(CatalogItem.sku.in_([l.sku for l in po.lines])))}
    lines = []
    for l in po.lines:
        r = rec.get(l.id, {"received": 0, "damaged": 0})
        lines.append({"id": l.id, "sku": l.sku, "name": names.get(l.sku, l.sku), "qty_ordered": l.qty_ordered,
                      "unit_price": money_str(l.unit_price), "qty_received": r["received"],
                      "qty_damaged": r["damaged"], "backorder": max(l.qty_ordered - r["received"], 0),
                      "promised_date": l.promised_date.isoformat(),
                      "revised_date": l.revised_date.isoformat() if l.revised_date else None})
    data = {"id": po.id, "po_no": po.po_no, "status": po.status, "supplier": po.supplier.name,
            "issue_date": po.issue_date.isoformat(), "payment_terms_days": po.payment_terms_days,
            "subtotal": money_str(po.subtotal), "gst": money_str(po.gst), "total": money_str(po.total),
            "requisition_id": po.requisition_id}
    if detail:
        data["lines"] = lines
        data["receipts"] = [{"grn_no": g.grn_no, "received_at": g.received_at.isoformat(),
                             "report_damage_by": (g.received_at + timedelta(hours=48)).isoformat(),
                             "lines": [{"sku": next(l.sku for l in po.lines if l.id == gl.po_line_id),
                                        "qty_received": gl.qty_received, "qty_damaged": gl.qty_damaged}
                                       for gl in g.lines]} for g in po.receipts]
    return data


def list_pos(db: Session, org_id: int) -> list[dict]:
    pos = db.scalars(select(PurchaseOrder).where(PurchaseOrder.organization_id == org_id)
                     .order_by(PurchaseOrder.id.desc())).all()
    return [po_to_dict(db, p, detail=False) for p in pos]
