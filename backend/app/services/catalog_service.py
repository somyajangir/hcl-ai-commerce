"""Catalogue search for one company: items with that company's own price tiers."""
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import config
from app.models import CatalogItem, Organization
from app.money import money_str
from app.services import pricing_service


def stock_status(item: CatalogItem) -> str:
    if item.stock <= 0:
        return "OUT_OF_STOCK"
    return "LOW_STOCK" if item.stock < config.LOW_STOCK_BELOW else "IN_STOCK"      # PS PH-B4: fewer than 20


def item_to_dict(db: Session, org: Organization, item: CatalogItem, show_prices: bool = True) -> dict:
    tiers = pricing_service.tiers_for(db, org.id, item.sku) if show_prices else []
    return {
        "sku": item.sku, "name": item.name, "category": item.category,
        "specifications": item.specifications, "stock": item.stock, "stock_status": stock_status(item),
        "lead_time_days": item.lead_time_days, "supplier": item.supplier.name,
        "on_contract": bool(tiers),
        "tiers": [{"min_qty": t.min_qty, "unit_price": money_str(t.unit_price)} for t in tiers],
        # list price is shown only for off-contract items, so buyers know it is not a negotiated price
        "list_price": money_str(item.list_price) if show_prices else None,
    }


def search(db: Session, org: Organization, query: str = "", category: str = "") -> list[dict]:
    q = select(CatalogItem).where(CatalogItem.status == "ACTIVE")
    if category:
        q = q.where(CatalogItem.category == category)
    if query:
        like = f"%{query.lower()}%"
        q = q.where(or_(func.lower(CatalogItem.name).like(like), func.lower(CatalogItem.sku).like(like),
                        func.lower(CatalogItem.category).like(like)))
    items = db.scalars(q.order_by(CatalogItem.category, CatalogItem.name)).all()
    # A company that is not verified yet cannot see its prices (PH-A5)
    show = org.status == "ACTIVE"
    return [item_to_dict(db, org, i, show) for i in items]


def categories(db: Session) -> list[str]:
    return sorted(set(db.scalars(select(CatalogItem.category))))
