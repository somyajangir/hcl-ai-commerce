"""Requisitions: draft from cart -> edit -> submit (budget check + approval route)."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.errors import BusinessRuleError, Conflict, Forbidden, NotFound
from app.models import AppUser, CatalogItem, Requisition, RequisitionLine
from app.money import money_str
from app.models import PurchaseOrder
from app.services import approval_service, budget_service, cart_service, po_service
from app.services.repo import audit, get_cost_center, get_requisition


def _next_req_no(db: Session) -> str:
    prefix = f"REQ-{config.BUSINESS_DATE.year}-"
    existing = db.scalars(select(Requisition.req_no).where(Requisition.req_no.like(prefix + "%"))).all()
    return f"{prefix}{max([int(n.rsplit('-', 1)[1]) for n in existing] or [0]) + 1:04d}"


def _require_active_org(user: AppUser) -> None:
    if user.organization.status != "ACTIVE":
        raise Forbidden("Your company is still pending verification, so you cannot submit requisitions yet.")


def _set_lines(db: Session, req: Requisition, items: list[tuple[str, int]]) -> None:
    """(Re)build the lines from live contract prices and recompute totals. Prices are frozen on the line."""
    priced = cart_service.price_lines(db, req.organization_id, items)
    req.lines.clear()
    db.flush()
    for l in priced["lines"]:
        req.lines.append(RequisitionLine(sku=l["sku"], quantity=l["quantity"], unit_price=l["unit_price"],
                                         tier_min_qty=l["tier_min_qty"], line_total=l["line_total"],
                                         is_on_contract=l["on_contract"]))
    req.subtotal, req.gst, req.total = priced["subtotal"], priced["gst"], priced["total"]


def create_from_cart(db: Session, user: AppUser, cost_center_id: int, delivery_location: str,
                     required_by: date | None, justification: str) -> Requisition:
    _require_active_org(user)
    cc = get_cost_center(db, user.organization_id, cost_center_id)
    cart = cart_service._get_or_create(db, user)
    if not cart.items:
        raise BusinessRuleError("Your cart is empty. Add items from the catalogue first.")
    req = Requisition(req_no=_next_req_no(db), organization_id=user.organization_id, requester_id=user.id,
                      cost_center_id=cc.id, delivery_location=delivery_location, required_by=required_by,
                      justification=justification, status="DRAFT")
    db.add(req)
    db.flush()
    _set_lines(db, req, [(i.sku, i.quantity) for i in cart.items])
    cart.items.clear()   # the cart is now represented by the requisition
    audit(db, req.organization_id, user.id, "REQUISITION_CREATED", "requisition", req.id)
    return req


def create_draft(db: Session, user: AppUser, cost_center_id: int, items: list[tuple[str, int]],
                 delivery_location: str, justification: str, required_by: date | None = None) -> Requisition:
    """Create a DRAFT requisition straight from a list of (sku, quantity). Used by the AI assistant ("Add all to
    requisition") and by the Reorder agent after a human approved its proposal. Prices come from the contract."""
    _require_active_org(user)
    cc = get_cost_center(db, user.organization_id, cost_center_id)
    req = Requisition(req_no=_next_req_no(db), organization_id=user.organization_id, requester_id=user.id,
                      cost_center_id=cc.id, delivery_location=delivery_location, required_by=required_by,
                      justification=justification, status="DRAFT")
    db.add(req)
    db.flush()
    _set_lines(db, req, items)
    audit(db, req.organization_id, user.id, "REQUISITION_CREATED", "requisition", req.id)
    return req


def update_draft(db: Session, user: AppUser, req_id: int, items: list[tuple[str, int]] | None,
                 cost_center_id: int | None, delivery_location: str | None, required_by: date | None,
                 justification: str | None) -> Requisition:
    req = get_requisition(db, user.organization_id, req_id, for_update=True)
    if req.requester_id != user.id:
        raise NotFound("Requisition not found.")
    if req.status not in ("DRAFT", "CHANGES_REQUESTED"):
        raise Conflict("Only a draft or a returned requisition can be edited.")
    if cost_center_id:
        req.cost_center_id = get_cost_center(db, user.organization_id, cost_center_id).id
    if delivery_location is not None:
        req.delivery_location = delivery_location
    if required_by is not None:
        req.required_by = required_by
    if justification is not None:
        req.justification = justification
    if items is not None:
        if not items:
            raise BusinessRuleError("A requisition needs at least one item.")
        _set_lines(db, req, items)
    req.status, req.status_note = "DRAFT", ""
    return req


def submit(db: Session, user: AppUser, req_id: int) -> Requisition:
    _require_active_org(user)
    req = get_requisition(db, user.organization_id, req_id, for_update=True)
    if req.requester_id != user.id:
        raise NotFound("Requisition not found.")
    if req.status != "DRAFT":
        raise Conflict(f"Only a draft can be submitted (this one is {req.status}).")
    if not req.lines:
        raise BusinessRuleError("The requisition has no items.")

    # 1. Re-price from the CURRENT contract prices, so a stale draft can never carry an old price
    _set_lines(db, req, [(l.sku, l.quantity) for l in req.lines])

    # 2. Budget check (subtotal excluding GST)
    cc = get_cost_center(db, user.organization_id, req.cost_center_id)
    b = budget_service.check(cc, Decimal(req.subtotal))
    if not b["ok"]:
        raise BusinessRuleError(f"Not enough budget in {cc.code}: remaining {b['remaining_before']}, "
                                f"requisition subtotal {req.subtotal}.", code="BUDGET_EXCEEDED")

    # 3. Approval route from the matrix
    route = approval_service.build_route(Decimal(req.subtotal), any(not l.is_on_contract for l in req.lines),
                                         approval_service.get_rules(db))
    req.route_version += 1
    req.submitted_at = datetime.utcnow()
    audit(db, req.organization_id, user.id, "REQUISITION_SUBMITTED", "requisition", req.id)
    if route["auto"]:
        req.status = "APPROVED"
        req.steps.clear()
        po_service.create_pos_for_requisition(db, req)
        req.status = "ORDERED"
        req.status_note = "Auto-approved (small on-contract order)"
        audit(db, req.organization_id, user.id, "PO_CREATED", "requisition", req.id, "auto-approved")
    else:
        approval_service.create_steps(db, req, cc, route["levels"])
        req.status, req.status_note = "SUBMITTED", ""
    return req


def preview(db: Session, req: Requisition) -> dict:
    """Budget + route preview (works for drafts too)."""
    cc = get_cost_center(db, req.organization_id, req.cost_center_id)
    b = budget_service.check(cc, Decimal(req.subtotal))
    route = approval_service.build_route(Decimal(req.subtotal), any(not l.is_on_contract for l in req.lines),
                                         approval_service.get_rules(db))
    warnings = []
    for l in req.lines:
        item = db.scalars(select(CatalogItem).where(CatalogItem.sku == l.sku)).first()
        if item and item.stock < l.quantity:
            warnings.append(f"{l.sku}: only {item.stock} in stock for {l.quantity} requested. "
                            f"Delivery may be split (lead time {item.lead_time_days} days).")
        if item and req.required_by and config.BUSINESS_DATE.toordinal() + item.lead_time_days > req.required_by.toordinal():
            warnings.append(f"{l.sku}: lead time {item.lead_time_days} days may miss the required-by date.")
    # PH-C5 split delivery: when stock is short, the buyer sees both dates before submitting
    split = []
    for l in req.lines:
        item = db.scalars(select(CatalogItem).where(CatalogItem.sku == l.sku)).first()
        if item and 0 < item.stock < l.quantity:
            split.append({"sku": l.sku, "ship_now": item.stock, "ship_now_date": config.BUSINESS_DATE.isoformat(),
                          "ship_later": l.quantity - item.stock,
                          "ship_later_date": date.fromordinal(config.BUSINESS_DATE.toordinal() + item.lead_time_days).isoformat()})
    # PH-C6 duplicate-order warning: same items, quantities and delivery location on a recent purchase order
    wanted = {l.sku: l.quantity for l in req.lines}
    for po in db.scalars(select(PurchaseOrder).where(PurchaseOrder.organization_id == req.organization_id,
                                                     PurchaseOrder.requisition_id != req.id)):
        earlier = db.get(Requisition, po.requisition_id)
        recent = (config.BUSINESS_DATE - po.issue_date).days <= 30
        if recent and earlier.delivery_location.strip().lower() == req.delivery_location.strip().lower()                 and {l.sku: l.qty_ordered for l in po.lines} == wanted:
            warnings.append(f"Possible duplicate: the same items and quantities were ordered for {req.delivery_location} "
                            f"on {po.po_no} ({po.issue_date:%d %b %Y}).")
    return {"split_delivery": split, "cost_center": cc.code, "budget_before": money_str(b["remaining_before"]),
            "budget_after": money_str(b["remaining_after"]), "budget_ok": b["ok"],
            "auto_approve": route["auto"], "route": [approval_service.LEVEL_LABEL[x] for x in route["levels"]],
            "warnings": warnings}


def to_dict(db: Session, req: Requisition) -> dict:
    names = {i.sku: i.name for i in db.scalars(select(CatalogItem).where(CatalogItem.sku.in_([l.sku for l in req.lines])))}
    pos = [{"id": p.id, "po_no": p.po_no} for p in db.scalars(
        select(PurchaseOrder).where(PurchaseOrder.requisition_id == req.id))]
    return {"id": req.id, "req_no": req.req_no, "status": req.status, "status_note": req.status_note,
            "requester": db.get(AppUser, req.requester_id).name, "requester_id": req.requester_id,
            "cost_center_id": req.cost_center_id, "delivery_location": req.delivery_location,
            "required_by": req.required_by.isoformat() if req.required_by else None,
            "justification": req.justification,
            "subtotal": money_str(req.subtotal), "gst": money_str(req.gst), "total": money_str(req.total),
            "lines": [{"sku": l.sku, "name": names.get(l.sku, l.sku), "quantity": l.quantity,
                       "unit_price": money_str(l.unit_price), "line_total": money_str(l.line_total),
                       "on_contract": l.is_on_contract, "tier_min_qty": l.tier_min_qty} for l in req.lines],
            "steps": [{"step_no": s.step_no, "level": s.approver_level,
                       "label": approval_service.LEVEL_LABEL[s.approver_level], "approver": s.approver.name,
                       "decision": s.decision, "comment": s.comment,
                       "decided_at": s.decided_at.isoformat() if s.decided_at else None} for s in req.steps],
            "purchase_orders": pos, "preview": preview(db, req)}


def list_for_user(db: Session, user: AppUser) -> list[Requisition]:
    q = select(Requisition).where(Requisition.organization_id == user.organization_id).order_by(Requisition.id.desc())
    reqs = list(db.scalars(q))
    if user.role == "BUYER":
        return [r for r in reqs if r.requester_id == user.id]
    if user.role == "APPROVER":
        return [r for r in reqs if r.requester_id == user.id or any(s.approver_user_id == user.id for s in r.steps)]
    return reqs


def get_for_user(db: Session, user: AppUser, req_id: int) -> Requisition:
    req = get_requisition(db, user.organization_id, req_id)
    if req not in list_for_user(db, user):
        raise NotFound("Requisition not found.")
    return req
