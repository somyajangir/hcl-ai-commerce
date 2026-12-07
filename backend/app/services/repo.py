"""Tenant-scoped database lookups ("repository" layer, kept thin on purpose).

Every function needs org_id and filters by it, so a developer cannot forget the company filter.
A record that belongs to another company is reported as NOT FOUND (404), never 403,
so we do not even reveal that the record exists.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import lock
from app.errors import NotFound
from app.models import (AuditLog, CostCenter, Invoice, PurchaseOrder, Requisition)


def audit(db: Session, org_id: int | None, actor_id: int | None, action: str, entity: str,
          entity_id: int | None, detail: str = "") -> None:
    db.add(AuditLog(organization_id=org_id, actor_id=actor_id, action=action, entity=entity,
                    entity_id=entity_id, detail=detail[:400]))


def get_cost_center(db: Session, org_id: int, cc_id: int, for_update: bool = False) -> CostCenter:
    q = select(CostCenter).where(CostCenter.id == cc_id, CostCenter.organization_id == org_id)
    cc = db.scalars(lock(q) if for_update else q).first()
    if not cc:
        raise NotFound("Cost center not found.")
    return cc


def get_requisition(db: Session, org_id: int, req_id: int, for_update: bool = False) -> Requisition:
    q = select(Requisition).where(Requisition.id == req_id, Requisition.organization_id == org_id)
    req = db.scalars(lock(q) if for_update else q).first()
    if not req:
        raise NotFound("Requisition not found.")
    return req


def get_po(db: Session, org_id: int, po_id: int) -> PurchaseOrder:
    po = db.scalars(select(PurchaseOrder).where(PurchaseOrder.id == po_id,
                                                PurchaseOrder.organization_id == org_id)).first()
    if not po:
        raise NotFound("Purchase order not found.")
    return po


def get_invoice(db: Session, org_id: int, invoice_id: int) -> Invoice:
    inv = db.scalars(select(Invoice).where(Invoice.id == invoice_id, Invoice.organization_id == org_id)).first()
    if not inv:
        raise NotFound("Invoice not found.")
    return inv
