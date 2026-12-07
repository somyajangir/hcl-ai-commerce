"""Invoices: receive (simulated supplier submit), match, list, release (sandbox payment), resolve holds."""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.errors import BusinessRuleError, Conflict, Forbidden
from app.models import AppUser, Invoice, InvoiceLine
from app.money import gst_on, money_str, q2
from app.services import matching_service, po_service
from app.services.repo import audit, get_invoice, get_po


def create_invoice(db: Session, user: AppUser, po_id: int, invoice_no: str, issue_date: date,
                   lines: list[dict]) -> Invoice:
    po = get_po(db, user.organization_id, po_id)
    if not lines:
        raise BusinessRuleError("An invoice needs at least one line.")
    if db.scalars(select(Invoice).where(Invoice.invoice_no == invoice_no, Invoice.supplier_id == po.supplier_id)).first():
        raise Conflict(f"Invoice {invoice_no} from this supplier already exists (duplicate invoice).")
    result = matching_service.match_invoice(db, po, lines)
    net = q2(sum(Decimal(l["unit_price"]) * l["quantity"] for l in lines))
    inv = Invoice(invoice_no=invoice_no, organization_id=po.organization_id, supplier_id=po.supplier_id,
                  po_id=po.id, issue_date=issue_date, due_date=issue_date + timedelta(days=po.payment_terms_days),
                  amount=q2(net + gst_on(net)), status=result["status"], variance_pct=result["variance_pct"],
                  variance_amount=result["variance_amount"], hold_reason=result["reason"])
    for l in lines:
        inv.lines.append(InvoiceLine(sku=l["sku"], quantity=l["quantity"], unit_price=q2(l["unit_price"])))
    db.add(inv)
    db.flush()
    audit(db, po.organization_id, user.id, "INVOICE_MATCHED", "invoice", inv.id, f"{inv.status} {inv.hold_reason}")
    return inv


def invoice_to_dict(db: Session, inv: Invoice) -> dict:
    po_price = {l.sku: l.unit_price for l in inv.po.lines}
    return {"id": inv.id, "invoice_no": inv.invoice_no, "supplier": inv.supplier.name, "po_no": inv.po.po_no,
            "po_id": inv.po_id, "issue_date": inv.issue_date.isoformat(), "due_date": inv.due_date.isoformat(),
            "amount": money_str(inv.amount), "status": inv.status, "variance_pct": str(inv.variance_pct),
            "variance_amount": money_str(inv.variance_amount), "hold_reason": inv.hold_reason,
            "resolution_note": inv.resolution_note,
            "lines": [{"sku": l.sku, "quantity": l.quantity, "invoice_price": money_str(l.unit_price),
                       "po_price": money_str(po_price.get(l.sku, 0))} for l in inv.lines]}


def list_invoices(db: Session, org_id: int, status: str = "") -> dict:
    q = select(Invoice).where(Invoice.organization_id == org_id).order_by(Invoice.id.desc())
    all_inv = db.scalars(q).all()
    tiles = {"MATCHED": 0, "MATCHED_PARTIAL": 0, "ON_HOLD": 0, "PAID": 0}
    for i in all_inv:
        tiles[i.status] = tiles.get(i.status, 0) + 1
    # PS PH-F4 summary tiles: amounts, not counts. "Open" = not yet paid.
    open_inv = [i for i in all_inv if i.status != "PAID"]
    ready = [i for i in open_inv if i.status in ("MATCHED", "MATCHED_PARTIAL")]
    held = [i for i in open_inv if i.status == "ON_HOLD"]
    tiles.update({"open_amount": money_str(sum((i.amount for i in open_inv), Decimal("0"))),
                  "ready_amount": money_str(sum((i.amount for i in ready), Decimal("0"))),
                  "hold_amount": money_str(sum((i.amount for i in held), Decimal("0"))),
                  "next_due": min((i.due_date for i in open_inv), default=None)})
    tiles["next_due"] = tiles["next_due"].isoformat() if tiles["next_due"] else None
    shown = [i for i in all_inv if not status or i.status == status]
    return {"summary": tiles, "items": [invoice_to_dict(db, i) for i in shown]}


def release(db: Session, user: AppUser, invoice_id: int) -> Invoice:
    inv = get_invoice(db, user.organization_id, invoice_id)
    # Conditional update: only MATCHED / MATCHED_PARTIAL can be paid. Held or already paid -> 0 rows -> 409.
    res = db.execute(update(Invoice).where(Invoice.id == inv.id, Invoice.status.in_(["MATCHED", "MATCHED_PARTIAL"]))
                     .values(status="PAID"))
    if res.rowcount == 0:
        raise Conflict(f"Invoice {inv.invoice_no} cannot be released (status {inv.status}).")
    db.refresh(inv)
    audit(db, inv.organization_id, user.id, "INVOICE_RELEASED", "invoice", inv.id, "sandbox payment")
    return inv


def resolve(db: Session, user: AppUser, invoice_id: int, action: str, note: str) -> Invoice:
    inv = get_invoice(db, user.organization_id, invoice_id)
    if inv.status != "ON_HOLD":
        raise Conflict("Only invoices that are ON HOLD can be resolved.")
    if action in ("QUERY_SUPPLIER", "REQUEST_CREDIT_NOTE"):
        inv.resolution_note = f"{action}: {note}".strip()[:400]
    elif action == "ACCEPT_VARIANCE":
        if user.approver_level != "FINANCE_CONTROLLER":
            raise Forbidden("Only a Finance controller can accept a price variance.")
        if not inv.hold_reason.startswith("Price variance"):
            raise BusinessRuleError("Only a price variance can be accepted, not a quantity mismatch.")
        inv.status = matching_service.good_status(matching_service.good_received(db, inv.po),
                                                  {l.sku: l.qty_ordered for l in inv.po.lines},
                                                  [l.sku for l in inv.lines])
        inv.resolution_note = f"Variance accepted by {user.name}. {note}".strip()[:400]
    else:
        raise BusinessRuleError("Unknown action.")
    audit(db, inv.organization_id, user.id, f"INVOICE_{action}", "invoice", inv.id, note)
    return inv
