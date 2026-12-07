"""Approvals, purchase orders, goods receipts, invoices (approver / buyer / finance side)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db, require_roles
from app.schemas import DecisionIn, InvoiceIn, ReceiptIn, ResolveIn
from app.services import approval_service, invoice_service, po_service, receipt_service, requisition_service
from app.services.repo import get_po

router = APIRouter(prefix="/api", tags=["workflow"])
FINANCE_ROLES = ("FINANCE", "ADMIN")


@router.get("/approvals")
def approvals(status: str = "pending", user=Depends(require_roles("APPROVER", "MANAGER")),
              db: Session = Depends(get_db)):
    return approval_service.inbox(db, user, only_pending=(status == "pending"))


@router.post("/approvals/{step_id}/decision")
def decide(step_id: int, body: DecisionIn, user=Depends(require_roles("APPROVER", "MANAGER")),
           db: Session = Depends(get_db)):
    req = approval_service.decide(db, user, step_id, body.decision, body.comment)
    db.commit()
    return requisition_service.to_dict(db, req)


@router.get("/purchase-orders")
def list_pos(user=Depends(require_roles("BUYER", "FINANCE", "ADMIN", "MANAGER", "APPROVER")),
             db: Session = Depends(get_db)):
    return po_service.list_pos(db, user.organization_id)


@router.get("/purchase-orders/{po_id}")
def get_one_po(po_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    return po_service.po_to_dict(db, get_po(db, user.organization_id, po_id))


@router.post("/purchase-orders/{po_id}/receipts", status_code=201)
def receive(po_id: int, body: ReceiptIn, user=Depends(require_roles("BUYER", "ADMIN")), db: Session = Depends(get_db)):
    po = receipt_service.record_receipt(db, user, po_id, [l.model_dump() for l in body.lines])
    db.commit()
    return po_service.po_to_dict(db, po)


@router.get("/invoices")
def list_invoices(status: str = "", user=Depends(require_roles(*FINANCE_ROLES, allow_finance_controller=True)),
                  db: Session = Depends(get_db)):
    return invoice_service.list_invoices(db, user.organization_id, status)


@router.post("/invoices", status_code=201)
def submit_invoice(body: InvoiceIn, user=Depends(require_roles(*FINANCE_ROLES, allow_finance_controller=True)),
                   db: Session = Depends(get_db)):
    """SIMULATED supplier submission: in real life the supplier would send this."""
    inv = invoice_service.create_invoice(db, user, body.po_id, body.invoice_no, body.issue_date,
                                         [l.model_dump() for l in body.lines])
    db.commit()
    return invoice_service.invoice_to_dict(db, inv)


@router.post("/invoices/{invoice_id}/release")
def release(invoice_id: int, user=Depends(require_roles(*FINANCE_ROLES, allow_finance_controller=True)),
            db: Session = Depends(get_db)):
    inv = invoice_service.release(db, user, invoice_id)
    db.commit()
    return invoice_service.invoice_to_dict(db, inv)


@router.post("/invoices/{invoice_id}/resolve")
def resolve(invoice_id: int, body: ResolveIn,
            user=Depends(require_roles(*FINANCE_ROLES, allow_finance_controller=True)), db: Session = Depends(get_db)):
    inv = invoice_service.resolve(db, user, invoice_id, body.action, body.note)
    db.commit()
    return invoice_service.invoice_to_dict(db, inv)
