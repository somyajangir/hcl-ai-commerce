"""Administration and reports (PS module G): users, cost centers/budgets, spend view, supplier performance, audit log.

Every query is limited to the signed-in admin's own company (organization_id), like everything else.
The approval matrix is shared by all companies, so a company admin can only READ it.
"""
import csv
import io
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import BusinessRuleError, Conflict, NotFound
from app.models import (ApprovalRule, AppUser, AuditLog, CatalogItem, CostCenter, GoodsReceipt, GrnLine, PoLine,
                        PurchaseOrder, Supplier)
from app.money import money_str
from app.security import hash_password
from app.services import budget_service
from app.services.org_service import validate_password
from app.services.repo import audit

ROLES = ("BUYER", "APPROVER", "FINANCE", "MANAGER", "ADMIN")
LEVELS = ("DEPT_HEAD", "FINANCE_CONTROLLER", "CFO")


def _user_dict(u: AppUser, cc_codes: dict[int, str]) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "approver_level": u.approver_level,
            "cost_center": cc_codes.get(u.cost_center_id), "cost_center_id": u.cost_center_id, "status": u.status}


def _cc_codes(db: Session, org_id: int) -> dict[int, str]:
    return {c.id: c.code for c in db.scalars(select(CostCenter).where(CostCenter.organization_id == org_id))}


def list_users(db: Session, org_id: int) -> list[dict]:
    codes = _cc_codes(db, org_id)
    return [_user_dict(u, codes) for u in db.scalars(select(AppUser).where(AppUser.organization_id == org_id).order_by(AppUser.id))]


def _check_role_fields(db: Session, org_id: int, role: str, level: str | None, cc_id: int | None) -> None:
    if role not in ROLES:
        raise BusinessRuleError("Unknown role.")
    if role == "APPROVER" and level not in LEVELS:
        raise BusinessRuleError("An approver needs an approval level (Department head, Finance controller or CFO).")
    if cc_id is not None and cc_id not in _cc_codes(db, org_id):          # a cost center of ANOTHER company is refused
        raise NotFound("Cost center not found.")


def invite_user(db: Session, admin: AppUser, data: dict) -> dict:
    email = data["email"].strip().lower()
    if db.scalars(select(AppUser).where(AppUser.email == email)).first():
        raise Conflict("This email is already in use.")
    validate_password(data["password"])
    _check_role_fields(db, admin.organization_id, data["role"], data.get("approver_level"), data.get("cost_center_id"))
    u = AppUser(organization_id=admin.organization_id, name=data["name"].strip(), email=email, mobile=data.get("mobile", ""),
                password_hash=hash_password(data["password"]), role=data["role"],
                approver_level=data.get("approver_level") if data["role"] == "APPROVER" else None,
                cost_center_id=data.get("cost_center_id"))
    db.add(u)
    db.flush()
    audit(db, admin.organization_id, admin.id, "USER_INVITED", "app_user", u.id, f"{u.email} as {u.role}")
    return _user_dict(u, _cc_codes(db, admin.organization_id))


def update_user(db: Session, admin: AppUser, user_id: int, data: dict) -> dict:
    u = db.scalars(select(AppUser).where(AppUser.id == user_id, AppUser.organization_id == admin.organization_id)).first()
    if not u:
        raise NotFound("User not found.")
    if u.id == admin.id and (data.get("status") == "INACTIVE" or data.get("role", "ADMIN") != "ADMIN"):
        raise BusinessRuleError("You cannot deactivate yourself or remove your own admin role.")
    role = data.get("role", u.role)
    level = data.get("approver_level", u.approver_level)
    cc = data.get("cost_center_id", u.cost_center_id)
    _check_role_fields(db, admin.organization_id, role, level, cc)
    u.role, u.approver_level, u.cost_center_id = role, (level if role == "APPROVER" else None), cc
    if data.get("status") in ("ACTIVE", "INACTIVE"):
        u.status = data["status"]
    audit(db, admin.organization_id, admin.id, "USER_UPDATED", "app_user", u.id, f"{u.role} {u.status}")
    return _user_dict(u, _cc_codes(db, admin.organization_id))


def list_cost_centers(db: Session, org_id: int) -> list[dict]:
    names = {u.id: u.name for u in db.scalars(select(AppUser).where(AppUser.organization_id == org_id))}
    return [{"id": c.id, "code": c.code, "name": c.name, "annual_budget": money_str(c.annual_budget),
             "spent": money_str(c.spent), "remaining": money_str(budget_service.remaining(c)),
             "dept_head": names.get(c.dept_head_user_id), "dept_head_user_id": c.dept_head_user_id}
            for c in db.scalars(select(CostCenter).where(CostCenter.organization_id == org_id).order_by(CostCenter.code))]


def update_cost_center(db: Session, admin: AppUser, cc_id: int, annual_budget: Decimal | None, head_id: int | None) -> dict:
    cc = db.scalars(select(CostCenter).where(CostCenter.id == cc_id, CostCenter.organization_id == admin.organization_id)).first()
    if not cc:
        raise NotFound("Cost center not found.")
    if annual_budget is not None:
        if annual_budget < cc.spent:
            raise BusinessRuleError("The budget cannot be lower than the amount already spent or committed.")
        cc.annual_budget = annual_budget
    if head_id is not None:
        head = db.scalars(select(AppUser).where(AppUser.id == head_id, AppUser.organization_id == admin.organization_id,
                                                AppUser.approver_level == "DEPT_HEAD")).first()
        if not head:
            raise BusinessRuleError("Choose an active Department head of your company.")
        cc.dept_head_user_id = head.id
    audit(db, admin.organization_id, admin.id, "COST_CENTER_UPDATED", "cost_center", cc.id, f"budget {cc.annual_budget}")
    return next(c for c in list_cost_centers(db, admin.organization_id) if c["id"] == cc.id)


def approval_matrix(db: Session) -> list[dict]:
    return [{"version": r.version, "up_to": money_str(r.max_value) if r.max_value is not None else None,
             "levels": r.levels, "auto_approve": r.auto_approve}
            for r in db.scalars(select(ApprovalRule).order_by(ApprovalRule.sort_order))]


def spend_report(db: Session, org_id: int) -> dict:
    """Spend by cost center (budget used) and by catalogue category (from purchase order lines)."""
    by_cc = [{**c, "used_pct": round(float(Decimal(c["spent"]) / Decimal(c["annual_budget"]) * 100), 1)
              if Decimal(c["annual_budget"]) else 0} for c in list_cost_centers(db, org_id)]
    cats: dict[str, Decimal] = {}
    category = {i.sku: i.category for i in db.scalars(select(CatalogItem))}
    rows = db.execute(select(PoLine.sku, PoLine.qty_ordered, PoLine.unit_price).join(PurchaseOrder, PurchaseOrder.id == PoLine.po_id)
                      .where(PurchaseOrder.organization_id == org_id, PurchaseOrder.status != "CANCELED")).all()
    for sku, qty, price in rows:
        cats[category.get(sku, "Other")] = cats.get(category.get(sku, "Other"), Decimal(0)) + Decimal(price) * qty
    return {"by_cost_center": by_cc,
            "by_category": [{"category": k, "spend": money_str(v)} for k, v in sorted(cats.items(), key=lambda kv: -kv[1])]}


def spend_csv(db: Session, org_id: int) -> str:
    report = spend_report(db, org_id)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Cost center", "Annual budget", "Spent or committed", "Remaining", "Used %"])
    for c in report["by_cost_center"]:
        w.writerow([c["code"], c["annual_budget"], c["spent"], c["remaining"], c["used_pct"]])
    w.writerow([])
    w.writerow(["Category", "Spend (excluding GST)"])
    for c in report["by_category"]:
        w.writerow([c["category"], c["spend"]])
    return out.getvalue()


def supplier_performance(db: Session, org_id: int) -> list[dict]:
    """On-time delivery rate = share of purchase order lines whose full quantity arrived on or before the promised date."""
    stats: dict[int, list[int]] = {}
    for po in db.scalars(select(PurchaseOrder).where(PurchaseOrder.organization_id == org_id)):
        for line in po.lines:
            got = db.execute(select(GoodsReceipt.received_at, GrnLine.qty_received).join(GrnLine, GrnLine.grn_id == GoodsReceipt.id)
                             .where(GrnLine.po_line_id == line.id).order_by(GoodsReceipt.received_at)).all()
            running, done_on = 0, None
            for when, qty in got:
                running += qty
                if running >= line.qty_ordered:
                    done_on = when.date()
                    break
            on_time = done_on is not None and done_on <= line.promised_date
            s = stats.setdefault(po.supplier_id, [0, 0])
            s[0] += 1
            s[1] += int(on_time)
    names = {s.id: s.name for s in db.scalars(select(Supplier))}
    return [{"supplier": names[k], "lines": v[0], "on_time": v[1], "on_time_pct": round(100 * v[1] / v[0])}
            for k, v in stats.items()]


def audit_log(db: Session, org_id: int, limit: int = 200) -> list[dict]:
    names = {u.id: u.name for u in db.scalars(select(AppUser).where(AppUser.organization_id == org_id))}
    rows = db.scalars(select(AuditLog).where(AuditLog.organization_id == org_id).order_by(AuditLog.id.desc()).limit(limit))
    return [{"id": a.id, "at": a.at.isoformat(), "actor": names.get(a.actor_id, "System"), "action": a.action,
             "entity": a.entity, "entity_id": a.entity_id, "detail": a.detail} for a in rows]
