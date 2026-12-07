"""Approval matrix + approval steps (see docs/DESIGN.md section 5).

Matrix (value excluding GST):
   up to 50,000            auto-approve (only if every item is on contract)
   50,001 - 5,00,000       Dept head
   5,00,001 - 25,00,000    Dept head -> Finance controller
   above 25,00,000         Dept head -> Finance controller -> CFO
   any off-contract item   Procurement manager is ADDED (so off-contract <= 50,000 = manager only)
Steps are sequential: only the first undecided step can be acted on.
"""
from datetime import datetime, time as dtime
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import config
from app.database import lock
from app.errors import BusinessRuleError, Conflict, Forbidden, NotFound
from app.money import money_str
from app.models import ApprovalRule, ApprovalStep, AppUser, CostCenter, Requisition
from app.services import budget_service, po_service
from app.services.repo import audit, get_cost_center

LEVEL_LABEL = {"DEPT_HEAD": "Department head", "FINANCE_CONTROLLER": "Finance controller",
               "CFO": "CFO", "PROCUREMENT_MANAGER": "Procurement manager"}


def build_route(subtotal: Decimal, has_off_contract: bool, rules: list[ApprovalRule]) -> dict:
    """Pure function (no database): decides who must approve. Returns {auto: bool, levels: [...]}."""
    levels: list[str] = []
    auto = False
    for rule in sorted(rules, key=lambda r: r.sort_order):
        if rule.max_value is None or subtotal <= Decimal(rule.max_value):
            levels = list(rule.levels)
            auto = rule.auto_approve
            break
    if has_off_contract:          # off-contract items always need the Procurement manager
        auto = False
        levels = levels + ["PROCUREMENT_MANAGER"]
    return {"auto": auto, "levels": levels}


def _find_approver(db: Session, cc: CostCenter, level: str) -> AppUser:
    org_id = cc.organization_id
    if level == "DEPT_HEAD":
        user = db.get(AppUser, cc.dept_head_user_id) if cc.dept_head_user_id else None
    elif level == "PROCUREMENT_MANAGER":
        user = db.scalars(select(AppUser).where(AppUser.organization_id == org_id, AppUser.role == "MANAGER",
                                                AppUser.status == "ACTIVE")).first()
    else:  # FINANCE_CONTROLLER or CFO
        user = db.scalars(select(AppUser).where(AppUser.organization_id == org_id, AppUser.approver_level == level,
                                                AppUser.status == "ACTIVE")).first()
    if not user:
        raise BusinessRuleError(f"No {LEVEL_LABEL[level]} is configured for this cost center. Ask your admin.")
    return user


def get_rules(db: Session) -> list[ApprovalRule]:
    return list(db.scalars(select(ApprovalRule)))


def create_steps(db: Session, req: Requisition, cc: CostCenter, levels: list[str]) -> None:
    req.steps.clear()
    db.flush()
    for n, level in enumerate(levels, start=1):
        approver = _find_approver(db, cc, level)
        req.steps.append(ApprovalStep(step_no=n, approver_user_id=approver.id, approver_level=level))
    db.flush()


def decide(db: Session, user: AppUser, step_id: int, decision: str, comment: str) -> Requisition:
    if decision not in ("APPROVED", "REJECTED", "CHANGES_REQUESTED"):
        raise BusinessRuleError("Decision must be APPROVED, REJECTED or CHANGES_REQUESTED.")
    comment = (comment or "").strip()
    if decision != "APPROVED" and not comment:
        raise BusinessRuleError("A comment is required when you reject or send back a requisition.")

    # Lock the step row so two clicks / two approvers cannot decide it at the same time
    step = db.scalars(lock(select(ApprovalStep).where(ApprovalStep.id == step_id))).first()
    if not step:
        raise NotFound("Approval step not found.")
    req = db.get(Requisition, step.requisition_id)
    if req.organization_id != user.organization_id:
        raise NotFound("Approval step not found.")           # other company: pretend it does not exist
    if step.approver_user_id != user.id:
        raise Forbidden("This approval step is not assigned to you.")
    if req.requester_id == user.id:
        raise Forbidden("You cannot approve your own requisition.")
    if step.decision is not None or req.status != "SUBMITTED":
        raise Conflict("This step has already been decided.")
    if any(s.decision != "APPROVED" for s in req.steps if s.step_no < step.step_no):
        raise Conflict("An earlier approval step is still pending.")

    # Conditional update: "only if still undecided". If 0 rows changed, someone else was faster -> 409.
    result = db.execute(update(ApprovalStep).where(ApprovalStep.id == step.id, ApprovalStep.decision.is_(None))
                        .values(decision=decision, comment=comment, decided_at=datetime.utcnow()))
    if result.rowcount == 0:
        raise Conflict("This step has already been decided.")
    db.refresh(step)
    audit(db, req.organization_id, user.id, f"APPROVAL_{decision}", "requisition", req.id, comment)

    if decision == "REJECTED":
        req.status, req.status_note = "REJECTED", comment
    elif decision == "CHANGES_REQUESTED":
        req.status, req.status_note = "CHANGES_REQUESTED", comment
    elif all(s.decision == "APPROVED" for s in req.steps):
        _finish_approval(db, user, req)
    return req


def _finish_approval(db: Session, user: AppUser, req: Requisition) -> None:
    """Last approval: create the PO(s) and commit the budget in the SAME transaction.
    If the budget is no longer enough (someone else spent it meanwhile) everything is undone and the
    requisition goes back to the buyer with a clear reason."""
    req.status = "APPROVED"
    try:
        po_service.create_pos_for_requisition(db, req)
        req.status = "ORDERED"
    except BusinessRuleError as err:
        req_id, org_id = req.id, req.organization_id
        db.rollback()                                   # undo the decision + partial PO work
        req = db.get(Requisition, req_id)
        req.status, req.status_note = "CHANGES_REQUESTED", f"Budget no longer available: {err.message}"
        audit(db, org_id, user.id, "PO_FAILED_BUDGET", "requisition", req_id, err.message)
        db.commit()
        raise Conflict("Budget is no longer available for this requisition. It was returned to the buyer.")
    audit(db, req.organization_id, user.id, "PO_CREATED", "requisition", req.id)


def inbox(db: Session, user: AppUser, only_pending: bool = True) -> list[dict]:
    """Steps assigned to this user, with the checks an approver needs to decide."""
    steps = db.scalars(select(ApprovalStep).where(ApprovalStep.approver_user_id == user.id)
                       .order_by(ApprovalStep.id.desc())).all()
    out = []
    for step in steps:
        req = db.get(Requisition, step.requisition_id)
        if req.organization_id != user.organization_id:
            continue
        waiting = req.status == "SUBMITTED" and step.decision is None and \
            all(s.decision == "APPROVED" for s in req.steps if s.step_no < step.step_no)
        if only_pending and not waiting:
            continue
        cc = get_cost_center(db, user.organization_id, req.cost_center_id)
        # PH-D1/D5: time waiting, using the demo clock (business date, 10:00). Reminder due at 24 h, overdue after 48 h.
        hours = round((datetime.combine(config.BUSINESS_DATE, dtime(10, 0)) - req.submitted_at).total_seconds() / 3600)             if (waiting and req.submitted_at) else 0
        out.append({"waiting_hours": hours, "reminder_due": hours >= config.REMINDER_AFTER_HOURS,
                    "overdue": hours > config.ESCALATE_AFTER_HOURS, "subtotal": money_str(req.subtotal),
                    "step_id": step.id, "step_no": step.step_no, "of_steps": len(req.steps),
                    "level": step.approver_level, "decision": step.decision, "actionable": waiting,
                    "requisition_id": req.id, "req_no": req.req_no, "status": req.status,
                    "requester": db.get(AppUser, req.requester_id).name, "cost_center": cc.code,
                    "submitted_at": req.submitted_at.isoformat() if req.submitted_at else None,
                    "checks": checks_for(db, req, cc)})
    return out


def checks_for(db: Session, req: Requisition, cc: CostCenter) -> dict:
    """The four things an approver wants to see at a glance."""
    from app.models import CatalogItem
    b = budget_service.check(cc, Decimal(req.subtotal))
    skus = sorted(l.sku for l in req.lines)
    longest = 0
    for l in req.lines:
        item = db.scalars(select(CatalogItem).where(CatalogItem.sku == l.sku)).first()
        longest = max(longest, item.lead_time_days if item else 0)
    late = bool(req.required_by) and (config.BUSINESS_DATE.toordinal() + longest) > req.required_by.toordinal()
    duplicate = db.scalars(select(Requisition).where(
        Requisition.organization_id == req.organization_id, Requisition.id != req.id,
        Requisition.cost_center_id == req.cost_center_id,
        Requisition.status.in_(["SUBMITTED", "APPROVED", "ORDERED"]))).all()
    dup_ids = [r.req_no for r in duplicate if sorted(l.sku for l in r.lines) == skus]
    return {"budget_ok": b["ok"], "budget_remaining": str(b["remaining_before"]),
            "budget_after": str(b["remaining_after"]),
            "all_on_contract": all(l.is_on_contract for l in req.lines),
            "delivery_ok": not late, "possible_duplicates": dup_ids}
