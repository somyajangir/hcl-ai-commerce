"""Public + login endpoints."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db
from app.schemas import LoginIn, RegisterIn
from app.services import org_service

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/organizations/register", status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    org, _admin = org_service.register(db, body.model_dump())
    db.commit()
    note = ("Company verified (simulated check). You can sign in." if org.status == "ACTIVE"
            else "Registered. Verification is pending: you can sign in but cannot see prices or submit requisitions yet.")
    return {"organization_id": org.id, "status": org.status, "message": note}


@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    return org_service.login(db, body.email, body.password)


@router.get("/auth/me")
def me(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return org_service.me(db, user)
