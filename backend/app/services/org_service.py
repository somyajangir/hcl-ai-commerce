"""Company registration, login and the 'who am I' summary."""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import BusinessRuleError, Conflict, Unauthorized
from app.models import AppUser, CostCenter, Organization
from app.money import money_str
from app.security import create_token, hash_password, verify_password
from app.services import budget_service
from app.services.repo import audit

GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
PAN_RE = re.compile(r"^[A-Z]{5}\d{4}[A-Z]$")


def validate_password(pw: str) -> None:
    if len(pw) < 8 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        raise BusinessRuleError("Password must be at least 8 characters and contain a letter and a digit.")


def simulated_gstin_check(gstin: str) -> bool:
    """SIMULATED verification (there is no real government API in this demo). Passes any well-formed GSTIN
    except ones containing 'FAIL' - handy for showing the pending state."""
    return "FAIL" not in gstin


def register(db: Session, data: dict) -> tuple[Organization, AppUser]:
    gstin, pan = data["gstin"].strip().upper(), data["pan"].strip().upper()
    if not GSTIN_RE.match(gstin):
        raise BusinessRuleError("GSTIN format is invalid (expected 15 characters, e.g. 27AABCM1234F1Z5).", "INVALID_GSTIN")
    if not PAN_RE.match(pan):
        raise BusinessRuleError("PAN format is invalid (expected e.g. AABCM1234F).", "INVALID_PAN")
    if gstin[2:12] != pan:
        raise BusinessRuleError("PAN does not match the PAN inside the GSTIN.", "PAN_GSTIN_MISMATCH")
    validate_password(data["password"])
    if db.scalars(select(Organization).where(Organization.gstin == gstin)).first():
        raise Conflict("A company with this GSTIN is already registered.")
    email = data["admin_email"].strip().lower()
    if db.scalars(select(AppUser).where(AppUser.email == email)).first():
        raise Conflict("This email is already in use.")

    short = "".join(c for c in data["legal_name"].upper() if c.isalpha())[:2] or "XX"
    org = Organization(legal_name=data["legal_name"].strip(), short_code=short,
                       company_type=data.get("company_type", "Private Limited"), gstin=gstin, pan=pan,
                       state=data.get("state", ""), address=data.get("address", ""),
                       payment_terms_days=30, credit_limit=0, status="PENDING_VERIFICATION",
                       requested_payment_terms_days=data.get("requested_payment_terms_days", 30))
    db.add(org)
    db.flush()
    org.org_code = f"{short}-{org.id:05d}"                    # e.g. HO-00004
    # The first user is ALWAYS an ADMIN. The role is never accepted from the registration form.
    admin = AppUser(organization_id=org.id, name=data["admin_name"].strip(), email=email,
                    mobile=data.get("admin_mobile", ""), password_hash=hash_password(data["password"]), role="ADMIN")
    db.add(admin)
    if simulated_gstin_check(gstin):
        org.status = "ACTIVE"
    audit(db, org.id, None, "ORG_REGISTERED", "organization", org.id, org.status)
    db.flush()
    return org, admin


def login(db: Session, email: str, password: str) -> dict:
    user = db.scalars(select(AppUser).where(AppUser.email == email.strip().lower())).first()
    # same message for "no such user" and "wrong password" so attackers learn nothing
    if not user or user.status != "ACTIVE" or not verify_password(password, user.password_hash):
        raise Unauthorized("Incorrect email or password.")
    home = {"BUYER": "/catalogue", "APPROVER": "/approvals", "FINANCE": "/invoices",
            "MANAGER": "/approvals", "ADMIN": "/dashboard"}[user.role]
    return {"access_token": create_token(user.id, user.organization_id, user.role),
            "token_type": "bearer", "role": user.role, "home": home}


def me(db: Session, user: AppUser) -> dict:
    org = user.organization
    ccs = db.scalars(select(CostCenter).where(CostCenter.organization_id == org.id).order_by(CostCenter.code)).all()
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role,
            "approver_level": user.approver_level, "cost_center_id": user.cost_center_id, "mobile_masked": user.mobile[:2] + "******" + user.mobile[-2:] if user.mobile else "",
            "organization": {"id": org.id, "name": org.legal_name, "status": org.status, "code": org.org_code,
                             "gstin": org.gstin, "payment_terms_days": org.payment_terms_days,
                             "credit_limit": money_str(org.credit_limit),
                             "credit_available": money_str(org.credit_limit - org.credit_used)},
            "cost_centers": [{"id": c.id, "code": c.code, "name": c.name,
                              "annual_budget": money_str(c.annual_budget), "spent": money_str(c.spent),
                              "remaining": money_str(budget_service.remaining(c))} for c in ccs]}
