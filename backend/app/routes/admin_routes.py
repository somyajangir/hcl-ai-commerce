"""Administration, reports and a few buyer helpers (datasheet, quote request)."""
from decimal import Decimal

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db, require_roles
from app.errors import NotFound
from app.models import CatalogItem
from app.services import admin_service, pricing_service
from app.services.repo import audit

router = APIRouter(prefix="/api", tags=["admin"])
ADMIN = require_roles("ADMIN")
REPORTS = require_roles("ADMIN", "MANAGER", "FINANCE")        # people who may look at spend and the audit log


class InviteIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    mobile: str = Field(default="", pattern=r"^(|(\+91[- ]?)?[6-9]\d{9})$")
    role: str
    approver_level: str | None = None
    cost_center_id: int | None = None
    password: str = Field(min_length=8, description="temporary password the user should change")


class UserUpdateIn(BaseModel):
    role: str | None = None
    approver_level: str | None = None
    cost_center_id: int | None = None
    status: str | None = None


class CostCenterIn(BaseModel):
    annual_budget: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    dept_head_user_id: int | None = None


@router.get("/admin/users")
def users(user=Depends(ADMIN), db: Session = Depends(get_db)):
    return admin_service.list_users(db, user.organization_id)


@router.post("/admin/users", status_code=201)
def invite(body: InviteIn, user=Depends(ADMIN), db: Session = Depends(get_db)):
    out = admin_service.invite_user(db, user, body.model_dump())
    db.commit()
    return out


@router.put("/admin/users/{user_id}")
def update_user(user_id: int, body: UserUpdateIn, user=Depends(ADMIN), db: Session = Depends(get_db)):
    out = admin_service.update_user(db, user, user_id, body.model_dump(exclude_unset=True))
    db.commit()
    return out


@router.get("/admin/cost-centers")
def cost_centers(user=Depends(ADMIN), db: Session = Depends(get_db)):
    return admin_service.list_cost_centers(db, user.organization_id)


@router.put("/admin/cost-centers/{cc_id}")
def update_cost_center(cc_id: int, body: CostCenterIn, user=Depends(ADMIN), db: Session = Depends(get_db)):
    out = admin_service.update_cost_center(db, user, cc_id, body.annual_budget, body.dept_head_user_id)
    db.commit()
    return out


@router.get("/admin/approval-matrix")
def matrix(user=Depends(ADMIN), db: Session = Depends(get_db)):
    return admin_service.approval_matrix(db)


@router.get("/reports/spend")
def spend(user=Depends(REPORTS), db: Session = Depends(get_db)):
    return admin_service.spend_report(db, user.organization_id)


@router.get("/reports/spend.csv", response_class=PlainTextResponse)
def spend_csv(user=Depends(REPORTS), db: Session = Depends(get_db)):
    return PlainTextResponse(admin_service.spend_csv(db, user.organization_id), media_type="text/csv")


@router.get("/reports/suppliers")
def suppliers(user=Depends(REPORTS), db: Session = Depends(get_db)):
    return admin_service.supplier_performance(db, user.organization_id)


@router.get("/reports/audit")
def audit_log(user=Depends(REPORTS), db: Session = Depends(get_db)):
    return admin_service.audit_log(db, user.organization_id)


# ---------------------------------------------------------------- buyer helpers
@router.get("/catalog/items/{sku}/datasheet", response_class=PlainTextResponse)
def datasheet(sku: str, user=Depends(get_current_user), db: Session = Depends(get_db)):
    """A small generated datasheet (Markdown) built from the catalogue specifications."""
    item = db.scalars(select(CatalogItem).where(CatalogItem.sku == sku)).first()
    if not item:
        raise NotFound("Item not found.")
    rows = "\n".join(f"| {k.replace('_', ' ').title()} | {v} |" for k, v in item.specifications.items())
    return PlainTextResponse(f"# {item.name} ({item.sku})\n\nCategory: {item.category}\n\n| Specification | Value |\n|---|---|\n{rows}\n"
                             f"\nTypical lead time: {item.lead_time_days} days.\nSynthetic demo datasheet.\n", media_type="text/markdown")


class QuoteIn(BaseModel):
    sku: str | None = None
    description: str = Field(min_length=3, max_length=300)
    quantity: int = Field(ge=1, le=100000)
    note: str = Field(default="", max_length=300)


@router.post("/quotes", status_code=201)
def request_quote(body: QuoteIn, user=Depends(require_roles("BUYER")), db: Session = Depends(get_db)):
    """PH-B6 / PH-H5: ask the account manager for a quote for something that is not on the contract.
    SIMULATED: the request is stored in the audit log; nothing is sent outside the demo."""
    audit(db, user.organization_id, user.id, "QUOTE_REQUESTED", "quote", None,
          f"{body.quantity} x {body.sku or body.description}: {body.note}")
    db.commit()
    return {"status": "RECEIVED", "message": "Your quote request was sent to your account manager (simulated)."}
