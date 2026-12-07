"""Core business rules, checked with the official numbers from the problem statement."""
from decimal import Decimal

from app.models import ApprovalRule
from app.services import approval_service
from tests.conftest import login

MEERA = "suresh.menon@meridian-ind.example"       # the Department head of CC-PUN-IT
FOUR = ("VL-14", "CV-24", "DK-C1", "EL-T2")


def rules():
    return [ApprovalRule(sort_order=0, max_value=Decimal(50000), levels=[], auto_approve=True),
            ApprovalRule(sort_order=1, max_value=Decimal(500000), levels=["DEPT_HEAD"], auto_approve=False),
            ApprovalRule(sort_order=2, max_value=Decimal(2500000), levels=["DEPT_HEAD", "FINANCE_CONTROLLER"], auto_approve=False),
            ApprovalRule(sort_order=3, max_value=None, levels=["DEPT_HEAD", "FINANCE_CONTROLLER", "CFO"], auto_approve=False)]


def cc_id(client, headers, code="CC-PUN-IT"):
    me = client.get("/api/auth/me", headers=headers).json()
    return next(c for c in me["cost_centers"] if c["code"] == code)


def test_approval_matrix_boundaries():
    r = rules()
    assert approval_service.build_route(Decimal(50000), False, r) == {"auto": True, "levels": []}
    assert approval_service.build_route(Decimal("50000.01"), False, r)["levels"] == ["DEPT_HEAD"]
    assert approval_service.build_route(Decimal(500000), False, r)["levels"] == ["DEPT_HEAD"]
    assert approval_service.build_route(Decimal(500001), False, r)["levels"] == ["DEPT_HEAD", "FINANCE_CONTROLLER"]
    assert approval_service.build_route(Decimal(2500001), False, r)["levels"][-1] == "CFO"
    assert approval_service.build_route(Decimal(30000), True, r) == {"auto": False, "levels": ["PROCUREMENT_MANAGER"]}


def test_contract_price_tiers(client, rohan, anand):
    def price(h, q):
        return client.get(f"/api/catalog/items/VL-14/price?qty={q}", headers=h).json()["unit_price"]
    assert price(rohan, 20) == "52700.00" and price(rohan, 50) == "50500.00"
    assert price(anand, 20) == "53900.00"          # another company, another price


def test_cart_totals_and_budget_preview(client, rohan):
    cart = client.put("/api/cart", json={"items": [{"sku": s, "quantity": 20} for s in FOUR]}, headers=rohan).json()
    assert cart["subtotal"] == "1506000.00" and cart["gst"] == "271080.00" and cart["total"] == "1777080.00"
    cc = cc_id(client, rohan)
    assert cc["remaining"] == "1850000.00"
    req = client.post("/api/requisitions", headers=rohan, json={"cost_center_id": cc["id"],
                      "delivery_location": "Pune", "required_by": "2026-12-16"}).json()
    assert req["preview"]["budget_after"] == "344000.00"
    assert req["preview"]["route"] == ["Department head", "Finance controller"]


def test_over_budget_is_blocked(client, rohan):
    cc = cc_id(client, rohan)["id"]
    client.put("/api/cart", json={"items": [{"sku": "VL-14", "quantity": 40}, {"sku": "DK-C1", "quantity": 1}]}, headers=rohan)
    req = client.post("/api/requisitions", headers=rohan, json={"cost_center_id": cc, "delivery_location": "Pune"}).json()
    r = client.post(f"/api/requisitions/{req['id']}/submit", headers=rohan)
    assert r.status_code == 422 and r.json()["error"]["code"] == "BUDGET_EXCEEDED"


def test_full_workflow_to_po_and_budget_commit(client, rohan):
    """Submit -> two approvals -> PO created and budget committed in the same step."""
    cc = cc_id(client, rohan)["id"]
    client.put("/api/cart", json={"items": [{"sku": s, "quantity": 20} for s in FOUR]}, headers=rohan)
    req = client.post("/api/requisitions", headers=rohan, json={"cost_center_id": cc, "delivery_location": "Pune"}).json()
    sub = client.post(f"/api/requisitions/{req['id']}/submit", headers=rohan).json()
    assert sub["status"] == "SUBMITTED" and [s["level"] for s in sub["steps"]] == ["DEPT_HEAD", "FINANCE_CONTROLLER"]
    meera, kavita = login(client, MEERA), login(client, "kavita.rao@meridian-ind.example")
    # the Finance controller cannot act before the Department head
    assert all(i["req_no"] != sub["req_no"] for i in client.get("/api/approvals", headers=kavita).json())
    step1 = next(i["step_id"] for i in client.get("/api/approvals", headers=meera).json() if i["req_no"] == sub["req_no"])
    assert client.post(f"/api/approvals/{step1}/decision", json={"decision": "APPROVED"}, headers=meera).json()["status"] == "SUBMITTED"
    assert client.post(f"/api/approvals/{step1}/decision", json={"decision": "APPROVED"}, headers=meera).status_code == 409
    step2 = next(i["step_id"] for i in client.get("/api/approvals", headers=kavita).json() if i["req_no"] == sub["req_no"])
    done = client.post(f"/api/approvals/{step2}/decision", json={"decision": "APPROVED"}, headers=kavita).json()
    assert done["status"] == "ORDERED" and len(done["purchase_orders"]) == 1
    assert cc_id(client, rohan)["remaining"] == "344000.00"


def test_reject_needs_comment_and_buyer_cannot_approve(client, rohan):
    meera = login(client, MEERA)
    sid = next(i["step_id"] for i in client.get("/api/approvals", headers=meera).json() if i["req_no"] == "REQ-2026-0460")
    # (MEERA above is the Department head login)
    assert client.post(f"/api/approvals/{sid}/decision", json={"decision": "REJECTED", "comment": ""}, headers=meera).status_code == 422
    assert client.post(f"/api/approvals/{sid}/decision", json={"decision": "APPROVED"}, headers=rohan).status_code == 403


def test_goods_receipt_limits(client, rohan):
    """AS-11: PO-MI-26-00794 has 12 of 20 chairs received -> 8 on backorder; more than ordered is refused."""
    meera = login(client, "meera.pillai@meridian-ind.example")          # the requester of that purchase order
    po = next(p for p in client.get("/api/purchase-orders", headers=meera).json() if p["po_no"] == "PO-MI-26-00794")
    detail = client.get(f"/api/purchase-orders/{po['id']}", headers=meera).json()
    line = next(l for l in detail["lines"] if l["sku"] == "EL-T2")
    assert detail["status"] == "PARTLY_RECEIVED" and line["backorder"] == 8
    too_many = client.post(f"/api/purchase-orders/{po['id']}/receipts", headers=meera,
                           json={"lines": [{"po_line_id": line["id"], "qty_received": 9}]})
    assert too_many.status_code == 422
    ok = client.post(f"/api/purchase-orders/{po['id']}/receipts", headers=meera,
                     json={"lines": [{"po_line_id": line["id"], "qty_received": 8}]}).json()
    assert ok["status"] == "RECEIVED"


def test_official_invoice_results_and_tiles(client):
    """AS-12: the three invoices of PO-MI-26-00794 and the summary tiles of the PS (section 2.12)."""
    neeraj = login(client, "neeraj.bhat@meridian-ind.example")
    data = client.get("/api/invoices", headers=neeraj).json()
    inv = {i["invoice_no"]: i for i in data["items"]}
    assert inv["INV-26-7731"]["status"] == "MATCHED" and inv["INV-26-7731"]["amount"] == "1453760.00"
    assert inv["INV-26-7731"]["due_date"] == "2026-12-23"
    assert inv["INV-26-7742"]["status"] == "ON_HOLD" and inv["INV-26-7742"]["variance_pct"] == "2.00"
    assert inv["INV-26-7742"]["variance_amount"] == "3000.00" and inv["INV-26-7742"]["amount"] == "180540.00"
    assert inv["INV-26-7758"]["status"] == "MATCHED_PARTIAL" and inv["INV-26-7758"]["amount"] == "87792.00"
    s = data["summary"]
    assert (s["open_amount"], s["ready_amount"], s["hold_amount"], s["next_due"]) == (
        "1722092.00", "1541552.00", "180540.00", "2026-12-23")


def test_one_percent_tolerance_and_quantity_rule(client):
    """Exactly +1% passes, +1.01% is held, billing more than was received is held (our extra rule)."""
    from sqlalchemy import select
    from app.database import SessionLocal
    from app.models import Invoice, PurchaseOrder
    from app.services import matching_service
    with SessionLocal() as db:
        po = db.scalars(select(PurchaseOrder).where(PurchaseOrder.po_no == "PO-MI-26-00794")).first()
        held = db.scalars(select(Invoice).where(Invoice.invoice_no == "INV-26-7742")).first()   # re-check its line
        one = matching_service.match_invoice(db, po, [{"sku": "DK-C1", "quantity": 20, "unit_price": "7575.00"}], held.id)
        over = matching_service.match_invoice(db, po, [{"sku": "DK-C1", "quantity": 20, "unit_price": "7575.75"}], held.id)
        too_many = matching_service.match_invoice(db, po, [{"sku": "EL-T2", "quantity": 13, "unit_price": "6200"}])
    assert one["status"] == "MATCHED" and str(one["variance_pct"]) == "1.00"
    assert over["status"] == "ON_HOLD" and "Price variance" in over["reason"]
    assert too_many["status"] == "ON_HOLD" and "Quantity" in too_many["reason"]


def test_four_chairs_are_auto_approved(client, rohan):
    """AS-10: 4 chairs = INR 26,400 on contract and inside the budget -> approved and ordered without an approver."""
    cc = cc_id(client, rohan)["id"]
    client.put("/api/cart", json={"items": [{"sku": "EL-T2", "quantity": 4}]}, headers=rohan)
    req = client.post("/api/requisitions", headers=rohan, json={"cost_center_id": cc, "delivery_location": "Pune"}).json()
    assert req["subtotal"] == "26400.00"
    done = client.post(f"/api/requisitions/{req['id']}/submit", headers=rohan).json()
    assert done["status"] == "ORDERED" and done["steps"] == [] and len(done["purchase_orders"]) == 1


def test_low_stock_threshold_and_chairs(client, rohan):
    items = client.get("/api/catalog/items?query=ErgoLite", headers=rohan).json()["items"]
    chair = next(i for i in items if i["sku"] == "EL-T2")
    assert chair["stock"] == 12 and chair["stock_status"] == "LOW_STOCK"
    dock = next(i for i in client.get("/api/catalog/items?query=DockPro", headers=rohan).json()["items"] if i["sku"] == "DK-C1")
    assert dock["stock_status"] == "IN_STOCK"                           # 40 units is not "fewer than 20"


def test_release_and_resolve_rules(client):
    neeraj = login(client, "neeraj.bhat@meridian-ind.example")
    ids = {i["invoice_no"]: i["id"] for i in client.get("/api/invoices", headers=neeraj).json()["items"]}
    assert client.post(f"/api/invoices/{ids['INV-26-7742']}/release", headers=neeraj).status_code == 409   # held
    assert client.post(f"/api/invoices/{ids['INV-26-7731']}/release", headers=neeraj).json()["status"] == "PAID"
    assert client.post(f"/api/invoices/{ids['INV-26-7731']}/release", headers=neeraj).status_code == 409   # no double pay
    assert client.post(f"/api/invoices/{ids['INV-26-7742']}/resolve", headers=neeraj,
                       json={"action": "ACCEPT_VARIANCE"}).status_code == 403
    kavita = login(client, "kavita.rao@meridian-ind.example")
    ok = client.post(f"/api/invoices/{ids['INV-26-7742']}/resolve", headers=kavita,
                     json={"action": "ACCEPT_VARIANCE", "note": "freight"})
    assert ok.json()["status"] == "MATCHED"


def test_tenant_isolation(client, rohan, anand):
    po_id = next(p["id"] for p in client.get("/api/purchase-orders", headers=rohan).json())
    assert client.get(f"/api/purchase-orders/{po_id}", headers=anand).status_code == 404
    assert [p["po_no"] for p in client.get("/api/purchase-orders", headers=anand).json()] == ["PO-ZT-26-00112"]
    assert client.get("/api/requisitions", headers=anand).json()[0]["req_no"] == "REQ-2026-0440"


def test_registration_rules(client):
    body = {"legal_name": "Acme Traders", "gstin": "27AABCA1234F1Z5", "pan": "AABCA1234F", "admin_name": "Ann Admin",
            "admin_email": "ann@acme.example", "admin_mobile": "9876543210", "requested_payment_terms_days": 45,
            "password": "Passw0rdX"}
    assert client.post("/api/organizations/register", json=body).status_code == 201
    assert client.post("/api/organizations/register", json=body).status_code == 409                # duplicate GSTIN
    bad = {**body, "gstin": "27AABCB1234F1Z5", "admin_email": "b@x.example"}                       # PAN differs
    assert client.post("/api/organizations/register", json=bad).json()["error"]["code"] == "PAN_GSTIN_MISMATCH"
    weak = {**body, "gstin": "27AABCC1234F1Z5", "pan": "AABCC1234F", "admin_email": "c@x.example", "password": "short"}
    assert client.post("/api/organizations/register", json=weak).status_code == 422
    assert client.post("/api/auth/login", json={"email": "ann@acme.example", "password": "Passw0rdX"}).json()["role"] == "ADMIN"


def test_pending_company_cannot_see_prices(client):
    me = client.post("/api/auth/login", json={"email": "priya.kapoor@northwind.example", "password": "Demo@1234"}).json()
    cat = client.get("/api/catalog/items", headers={"Authorization": "Bearer " + me["access_token"]}).json()
    assert cat["prices_visible"] is False and cat["items"][0]["tiers"] == []


def test_wrong_login_is_generic(client):
    a = client.post("/api/auth/login", json={"email": "nobody@x.example", "password": "whatever1"})
    b = client.post("/api/auth/login", json={"email": "rohan.mehta@meridian-ind.example", "password": "wrongpass1"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()
