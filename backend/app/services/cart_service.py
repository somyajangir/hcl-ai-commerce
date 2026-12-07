"""Cart: the client sends only {sku, quantity}. Prices and totals are recalculated here on every read."""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import BusinessRuleError
from app.models import AppUser, Cart, CartItem
from app.money import gst_on, money_str, q2
from app.services import pricing_service


def _get_or_create(db: Session, user: AppUser) -> Cart:
    cart = db.scalars(select(Cart).where(Cart.user_id == user.id)).first()
    if not cart:
        cart = Cart(user_id=user.id, organization_id=user.organization_id)
        db.add(cart)
        db.flush()
    return cart


def price_lines(db: Session, org_id: int, items: list[tuple[str, int]]) -> dict:
    """Shared by cart, requisition and AI-A: price a list of (sku, qty) and add totals."""
    lines, subtotal = [], Decimal("0")
    for sku, qty in items:
        item = pricing_service.get_item(db, sku)
        p = pricing_service.price_item(db, org_id, sku, qty)
        subtotal += p.line_total
        lines.append({"sku": sku, "name": item.name, "quantity": qty, "unit_price": p.unit_price,
                      "tier_min_qty": p.tier_min_qty, "line_total": p.line_total, "on_contract": p.on_contract})
    subtotal = q2(subtotal)
    gst = gst_on(subtotal)
    return {"lines": lines, "subtotal": subtotal, "gst": gst, "total": q2(subtotal + gst)}


def _view(priced: dict) -> dict:
    return {
        "lines": [{**l, "unit_price": money_str(l["unit_price"]), "line_total": money_str(l["line_total"])}
                  for l in priced["lines"]],
        "subtotal": money_str(priced["subtotal"]), "gst": money_str(priced["gst"]),
        "total": money_str(priced["total"]),
    }


def get_cart(db: Session, user: AppUser) -> dict:
    cart = _get_or_create(db, user)
    return _view(price_lines(db, user.organization_id, [(i.sku, i.quantity) for i in cart.items]))


def set_cart(db: Session, user: AppUser, items: list[tuple[str, int]]) -> dict:
    if user.organization.status != "ACTIVE":
        raise BusinessRuleError("Your company is not verified yet.")
    merged: dict[str, int] = {}
    for sku, qty in items:
        if qty <= 0:
            raise BusinessRuleError("Quantity must be at least 1.")
        merged[sku] = merged.get(sku, 0) + qty
    for sku in merged:
        pricing_service.get_item(db, sku)  # 404 if the SKU does not exist
    cart = _get_or_create(db, user)
    cart.items.clear()
    for sku, qty in merged.items():
        cart.items.append(CartItem(sku=sku, quantity=qty))
    db.flush()
    return get_cart(db, user)
