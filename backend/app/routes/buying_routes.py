"""Catalogue, cart and requisitions (buyer side)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db, require_roles
from app.schemas import CartIn, RequisitionCreateIn, RequisitionUpdateIn
from app.services import cart_service, catalog_service, pricing_service, requisition_service

router = APIRouter(prefix="/api", tags=["buying"])


@router.get("/catalog/items")
def catalog(query: str = "", category: str = "", page: int = 1, page_size: int = 24,
            user=Depends(get_current_user), db: Session = Depends(get_db)):
    """Paginated (PS NFR): 24 items per page by default; `total` tells the screen how many pages exist."""
    found = catalog_service.search(db, user.organization, query, category)
    page, page_size = max(page, 1), min(max(page_size, 1), 100)
    return {"items": found[(page - 1) * page_size: page * page_size], "total": len(found), "page": page,
            "page_size": page_size, "categories": catalog_service.categories(db),
            "prices_visible": user.organization.status == "ACTIVE"}


@router.get("/catalog/items/{sku}/price")
def price(sku: str, qty: int = 1, user=Depends(get_current_user), db: Session = Depends(get_db)):
    p = pricing_service.price_item(db, user.organization_id, sku, max(qty, 1))
    return {"sku": sku, "quantity": qty, "unit_price": str(p.unit_price), "tier_min_qty": p.tier_min_qty,
            "on_contract": p.on_contract, "line_total": str(p.line_total)}


@router.get("/cart")
def get_cart(user=Depends(require_roles("BUYER")), db: Session = Depends(get_db)):
    out = cart_service.get_cart(db, user)
    db.commit()
    return out


@router.put("/cart")
def put_cart(body: CartIn, user=Depends(require_roles("BUYER")), db: Session = Depends(get_db)):
    out = cart_service.set_cart(db, user, [(i.sku, i.quantity) for i in body.items])
    db.commit()
    return out


@router.post("/requisitions", status_code=201)
def create_requisition(body: RequisitionCreateIn, user=Depends(require_roles("BUYER")), db: Session = Depends(get_db)):
    req = requisition_service.create_from_cart(db, user, body.cost_center_id, body.delivery_location,
                                               body.required_by, body.justification)
    db.commit()
    return requisition_service.to_dict(db, req)


@router.get("/requisitions")
def list_requisitions(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return [{"id": r.id, "req_no": r.req_no, "status": r.status, "subtotal": str(r.subtotal),
             "total": str(r.total), "lines": len(r.lines),
             "submitted_at": r.submitted_at.isoformat() if r.submitted_at else None}
            for r in requisition_service.list_for_user(db, user)]


@router.get("/requisitions/{req_id}")
def get_requisition(req_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    return requisition_service.to_dict(db, requisition_service.get_for_user(db, user, req_id))


@router.put("/requisitions/{req_id}")
def update_requisition(req_id: int, body: RequisitionUpdateIn, user=Depends(require_roles("BUYER")),
                       db: Session = Depends(get_db)):
    items = [(i.sku, i.quantity) for i in body.items] if body.items is not None else None
    req = requisition_service.update_draft(db, user, req_id, items, body.cost_center_id, body.delivery_location,
                                           body.required_by, body.justification)
    db.commit()
    return requisition_service.to_dict(db, req)


@router.post("/requisitions/{req_id}/submit")
def submit_requisition(req_id: int, user=Depends(require_roles("BUYER")), db: Session = Depends(get_db)):
    req = requisition_service.submit(db, user, req_id)
    db.commit()
    return requisition_service.to_dict(db, req)
