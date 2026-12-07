"""FastAPI 'dependencies': small functions FastAPI runs BEFORE an endpoint and injects the result.

  get_db()            -> a database session for this request (rolled back on any error)
  get_current_user()  -> reads the JWT from the Authorization header and loads the user
  require_roles(...)  -> endpoint-level role check (hiding a button is NOT security; this is)
"""
from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.errors import Forbidden, Unauthorized
from app.models import AppUser
from app.security import decode_token


def get_db():
    db = SessionLocal()
    try:
        yield db         # endpoints that change data call db.commit() themselves at the end (one transaction)
    except Exception:
        db.rollback()    # any error -> undo everything this request did
        raise
    finally:
        db.close()


def get_current_user(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> AppUser:
    if not authorization.lower().startswith("bearer "):
        raise Unauthorized("Please sign in.")
    claims = decode_token(authorization[7:])
    user = db.get(AppUser, int(claims["sub"]))
    # the organization comes from the DATABASE row, which matches the signed token; never from the request body
    if not user or user.status != "ACTIVE" or user.organization_id != claims["org_id"]:
        raise Unauthorized("Please sign in again.")
    return user


def require_roles(*roles: str, allow_finance_controller: bool = False):
    """Build a dependency that only lets the given roles through (else 403)."""
    def checker(user: AppUser = Depends(get_current_user)) -> AppUser:
        ok = user.role in roles or (allow_finance_controller and user.approver_level == "FINANCE_CONTROLLER")
        if not ok:
            raise Forbidden("You do not have permission to do this.")
        return user
    return checker
