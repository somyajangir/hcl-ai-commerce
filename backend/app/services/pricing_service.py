"""Contract pricing. The price is NEVER taken from the browser or the AI: it is looked up here.

Each company has its own rows in contract_price, one row per volume tier.
Rule: take the tier with the LARGEST min_qty that is <= the quantity ordered.
Example (Meridian, VL-14): qty 20 -> 52,700 ; qty 50 -> 50,500.
No tier row at all -> the item is "off-contract" (we fall back to the list price and flag it).
"""
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.errors import NotFound
from app.models import CatalogItem, ContractPrice
from app.money import q2


@dataclass
class PriceResult:
    unit_price: Decimal
    tier_min_qty: int
    on_contract: bool
    line_total: Decimal


def get_item(db: Session, sku: str) -> CatalogItem:
    item = db.scalars(select(CatalogItem).where(CatalogItem.sku == sku, CatalogItem.status == "ACTIVE")).first()
    if not item:
        raise NotFound(f"Item {sku} not found in the catalogue.")
    return item


def tiers_for(db: Session, org_id: int, sku: str) -> list[ContractPrice]:
    """This company's valid price tiers for a SKU on the business date, smallest quantity first."""
    today = config.BUSINESS_DATE
    q = (select(ContractPrice)
         .where(ContractPrice.organization_id == org_id, ContractPrice.sku == sku,
                ContractPrice.valid_from <= today, ContractPrice.valid_to >= today)
         .order_by(ContractPrice.min_qty))
    return list(db.scalars(q))


def pick_tier(tiers: list[ContractPrice], qty: int) -> ContractPrice | None:
    """Pure function (easy to unit-test): the tier with the largest min_qty <= qty."""
    best = None
    for t in tiers:
        if t.min_qty <= qty and (best is None or t.min_qty > best.min_qty):
            best = t
    return best


def price_item(db: Session, org_id: int, sku: str, qty: int) -> PriceResult:
    item = get_item(db, sku)
    tier = pick_tier(tiers_for(db, org_id, sku), qty)
    if tier is None:  # off-contract: use list price, flag it (adds Procurement manager to approvals)
        unit, min_qty, on_contract = Decimal(item.list_price), 1, False
    else:
        unit, min_qty, on_contract = Decimal(tier.unit_price), tier.min_qty, True
    return PriceResult(q2(unit), min_qty, on_contract, q2(unit * qty))
