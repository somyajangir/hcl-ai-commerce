"""Reproducible SYNTHETIC demo data.   Run from the backend folder:   python -m app.seed

It wipes the tables and rebuilds everything the same way every time (no randomness).
The official sample data of the problem statement (section 2.12) is kept exactly: the demo accounts, Meridian and
Zenith Textiles, the six sample SKUs and their tier prices, CC-PUN-IT with INR 18,50,000 left, purchase order
PO-MI-26-00794 with its goods receipts, and the three invoices INV-26-7731 / 7742 / 7758.
Everything else (about 125 extra products, extra people, older orders, documents) is invented for this demo.

Totals are never typed by hand: they come from the same pricing / matching services the app uses.
"""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select

from app import config
from app.ai import ai_b
from app.database import Base, SessionLocal, engine
from app.models import (ApprovalRule, AppUser, CatalogItem, ContractPrice, CostCenter, GoodsReceipt, GrnLine,
                        OfficeStock, Organization, PurchaseOrder, Requisition, RequisitionLine, Supplier)
from app.money import q2
from app.security import hash_password
from app.seed_catalog import ITEMS, OFFICIAL_MERIDIAN_PRICES, OFFICIAL_ZENITH_PRICES
from app.services import approval_service, cart_service, invoice_service, po_service, requisition_service

PASSWORD = "Demo@1234"
D = Decimal

SUPPLIERS = [("ProcureHub Trade Pvt Ltd", "27AABCP1234H1Z6", 7), ("Nexa Office Supplies", "27AAECN5678J1Z3", 5),
             ("Orbit IT Distribution", "29AAFCO9012K1Z1", 10)]

# Company key used inside this file and in the knowledge documents' "organization:" line.
OFFICIAL_PRICES = {"Meridian Industries": OFFICIAL_MERIDIAN_PRICES, "Zenith Textiles": OFFICIAL_ZENITH_PRICES}
# Every other item gets a price list made from its list price: (min_qty, share of list price)
GENERIC_TIERS = {"Meridian Industries": [(1, D("0.96")), (10, D("0.93")), (25, D("0.90"))],
                 "Zenith Textiles": [(1, D("0.98")), (10, D("0.95")), (25, D("0.93"))]}
# Items that are on only one company's contract (isolation + off-contract demos). Meridian has no speakerphone contract.
NOT_ON_CONTRACT = {"Meridian Industries": {"AV-04"}, "Zenith Textiles": {"LP-04", "LP-08", "MN-05"}}
CONTRACT_END = {"Meridian Industries": date(2027, 1, 13), "Zenith Textiles": date(2026, 12, 31)}

# (key, legal name, short code for PO numbers, shown Org ID, GSTIN, PAN, state, city, status, terms days,
#  credit limit, credit used)
ORGS = [("Meridian Industries", "Meridian Industries Private Limited", "MI", "MI-00418", "36ABCDE1234F1Z5", "ABCDE1234F",
         "Telangana", "Hyderabad", "ACTIVE", 30, 5000000, 1240000),            # available = 37,60,000 (PS 2.12)
        ("Zenith Textiles", "Zenith Textiles Private Limited", "ZT", "ZT-00207", "24AAACZ5678K1Z2", "AAACZ5678K",
         "Gujarat", "Surat", "ACTIVE", 45, 3000000, 800000),
        ("Northwind Logistics", "Northwind Logistics Private Limited", "NW", "NW-00455", "29AAACN9012P1Z8", "AAACN9012P",
         "Karnataka", "Bengaluru", "PENDING_VERIFICATION", 30, 0, 0)]

M, Z, N = "Meridian Industries", "Zenith Textiles", "Northwind Logistics"
# (org, name, email, mobile, role, approver_level, cost_center_code)   - first six Meridian rows + Zenith buyer = PS accounts
USERS = [
    (M, "Rohan Mehta", "rohan.mehta@meridian-ind.example", "9876500101", "BUYER", None, "CC-PUN-IT"),
    (M, "Meera Pillai", "meera.pillai@meridian-ind.example", "9876500102", "BUYER", None, "CC-HYD-OPS"),
    (M, "Suresh Menon", "suresh.menon@meridian-ind.example", "9876500103", "APPROVER", "DEPT_HEAD", None),
    (M, "Kavita Rao", "kavita.rao@meridian-ind.example", "9876500104", "APPROVER", "FINANCE_CONTROLLER", None),
    (M, "Neeraj Bhat", "neeraj.bhat@meridian-ind.example", "9876500105", "FINANCE", None, None),
    (M, "Vikram Shah", "vikram.shah@meridian-ind.example", "9876500106", "MANAGER", None, None),
    (M, "Pooja Reddy", "pooja.reddy@meridian-ind.example", "9876500107", "APPROVER", "DEPT_HEAD", None),
    (M, "Harish Menon", "harish.menon@meridian-ind.example", "9876500108", "APPROVER", "CFO", None),
    (M, "Isha Verma", "isha.verma@meridian-ind.example", "9876500109", "ADMIN", None, None),
    (Z, "Anand Kulkarni", "anand.kulkarni@zenith-tex.example", "9876500201", "BUYER", None, "CC-SUR-OPS"),
    (Z, "Farhan Qureshi", "farhan.qureshi@zenith-tex.example", "9876500202", "APPROVER", "DEPT_HEAD", None),
    (Z, "Dinesh Shah", "dinesh.shah@zenith-tex.example", "9876500203", "APPROVER", "FINANCE_CONTROLLER", None),
    (Z, "Mahesh Zaveri", "mahesh.zaveri@zenith-tex.example", "9876500204", "APPROVER", "CFO", None),
    (Z, "Reena Patel", "reena.patel@zenith-tex.example", "9876500205", "MANAGER", None, None),
    (Z, "Latha Pillai", "latha.pillai@zenith-tex.example", "9876500206", "FINANCE", None, None),
    (Z, "Nikhil Jain", "nikhil.jain@zenith-tex.example", "9876500207", "ADMIN", None, None),
    (N, "Priya Kapoor", "priya.kapoor@northwind.example", "9876500301", "ADMIN", None, None),
]
SURESH, POOJA = "suresh.menon@meridian-ind.example", "pooja.reddy@meridian-ind.example"
# (org, code, name, annual budget, dept head email)
COST_CENTERS = [
    (M, "CC-PUN-IT", "Pune IT", 5000000, SURESH),                  # PS: annual 50,00,000, spent 31,50,000
    (M, "CC-PUN-HR", "Pune HR", 800000, POOJA),
    (M, "CC-HYD-OPS", "Hyderabad Operations", 6000000, SURESH),
    (M, "CC-HYD-FAC", "Hyderabad Facilities", 1200000, POOJA),
    (Z, "CC-SUR-OPS", "Surat Operations", 2000000, "farhan.qureshi@zenith-tex.example"),
    (Z, "CC-SUR-ADM", "Surat Admin", 600000, "farhan.qureshi@zenith-tex.example"),
]


def clock(days_ago: int = 0, hours_ago: int = 0) -> datetime:
    """A timestamp relative to the demo 'now' (business date, 10:00)."""
    return datetime.combine(config.BUSINESS_DATE, time(10, 0)) - timedelta(days=days_ago, hours=hours_ago)


def seed(db) -> None:
    pw = hash_password(PASSWORD)  # one hash reused for all demo users (each real user would get its own salt)
    orgs = {}
    for key, legal, short, code, gstin, pan, state, city, status, terms, limit, used in ORGS:
        o = Organization(legal_name=legal, short_code=short, org_code=code, gstin=gstin, pan=pan, state=state,
                         status=status, payment_terms_days=terms, requested_payment_terms_days=terms,
                         credit_limit=D(limit), credit_used=D(used), address=f"{city}, {state}, India")
        db.add(o)
        orgs[key] = o
    suppliers = [Supplier(name=n, gstin=g, lead_time_days=l) for n, g, l in SUPPLIERS]
    db.add_all(suppliers)
    db.flush()

    ccs = {}
    for org, code, name, budget, _ in COST_CENTERS:
        cc = CostCenter(organization_id=orgs[org].id, code=code, name=name, annual_budget=D(budget), spent=D(0))
        db.add(cc)
        ccs[code] = cc
    db.flush()

    users = {}
    for org, name, email, mobile, role, level, cc_code in USERS:
        u = AppUser(organization_id=orgs[org].id, name=name, email=email, mobile=mobile, password_hash=pw, role=role,
                    approver_level=level, cost_center_id=ccs[cc_code].id if cc_code else None)
        db.add(u)
        users[email] = u
    db.flush()
    for org, code, name, budget, head in COST_CENTERS:
        ccs[code].dept_head_user_id = users[head].id

    # catalogue + contract prices
    for sku, name, cat, specs, price, stock, lead, sup in ITEMS:
        db.add(CatalogItem(sku=sku, name=name, category=cat, specifications=specs, list_price=D(price), stock=stock,
                           lead_time_days=lead, supplier_id=suppliers[sup].id))
    for org_name, org in orgs.items():
        if org_name not in GENERIC_TIERS:
            continue                      # the pending company gets no prices
        for sku, _n, _c, _s, list_price, *_ in ITEMS:
            if sku in NOT_ON_CONTRACT[org_name]:
                continue
            tiers = OFFICIAL_PRICES.get(org_name, {}).get(sku)
            if tiers is None:
                tiers = {q: int(round(D(list_price) * f / 10) * 10) for q, f in GENERIC_TIERS[org_name]}
            for min_qty, price in tiers.items():
                db.add(ContractPrice(organization_id=org.id, sku=sku, min_qty=min_qty, unit_price=D(price),
                                     valid_from=date(2026, 1, 1), valid_to=CONTRACT_END[org_name]))

    # approval matrix v2026.2  (max_value None = no upper limit)
    for i, (mx, levels, auto) in enumerate([(50000, [], True), (500000, ["DEPT_HEAD"], False),
                                            (2500000, ["DEPT_HEAD", "FINANCE_CONTROLLER"], False),
                                            (None, ["DEPT_HEAD", "FINANCE_CONTROLLER", "CFO"], False)]):
        db.add(ApprovalRule(sort_order=i, max_value=D(mx) if mx else None, levels=levels, auto_approve=auto))
    db.flush()

    seed_orders(db, orgs, ccs, users)
    seed_office_stock(db, orgs, ccs)
    seed_knowledge(db, orgs)


# ------------------------------------------------------------------ history: requisitions, POs, receipts, invoices
def make_requisition(db, user, cc, items, req_no, status="DRAFT", location="Pune Office", required_by=None,
                     justification="", submitted_at=None, note="") -> Requisition:
    req = Requisition(req_no=req_no, organization_id=user.organization_id, requester_id=user.id,
                      cost_center_id=cc.id, delivery_location=location, required_by=required_by,
                      justification=justification, status=status, status_note=note, submitted_at=submitted_at)
    db.add(req)
    db.flush()
    requisition_service._set_lines(db, req, items)
    return req


def make_po(db, req, po_no, issue_date, receipts):
    """Create the PO with the real service (so budget is committed), then fix the official number/date.
    receipts = [(grn_no, received_at, [(sku, good qty, damaged qty)])]"""
    req.status = "APPROVED"
    po = po_service.create_pos_for_requisition(db, req)[0]
    req.status = "ORDERED"
    po.po_no, po.issue_date = po_no, issue_date
    for line in po.lines:
        line.promised_date = issue_date + timedelta(days=12)
    db.flush()
    for grn_no, when, lines in receipts:
        g = GoodsReceipt(grn_no=grn_no, po_id=po.id, received_at=when, received_by=req.requester_id)
        for sku, got, bad in lines:
            pl = next(l for l in po.lines if l.sku == sku)
            g.lines.append(GrnLine(po_line_id=pl.id, qty_received=got, qty_damaged=bad))
        db.add(g)
    db.flush()
    after = po_service.received_by_line(db, po)
    po.status = "RECEIVED" if all(after.get(l.id, {"received": 0})["received"] >= l.qty_ordered for l in po.lines) else "PARTLY_RECEIVED"
    return po


def add_done_steps(db, req, cc, levels):
    approval_service.create_steps(db, req, cc, levels)
    for s in req.steps:
        s.decision, s.decided_at, s.comment = "APPROVED", req.submitted_at + timedelta(hours=5), "Approved"


FOUR = [("VL-14", 20), ("CV-24", 20), ("DK-C1", 20), ("EL-T2", 20)]       # the PS worked example: 15,06,000


def seed_orders(db, orgs, ccs, users):
    rohan, meera = users["rohan.mehta@meridian-ind.example"], users["meera.pillai@meridian-ind.example"]
    neeraj = users["neeraj.bhat@meridian-ind.example"]
    anand = users["anand.kulkarni@zenith-tex.example"]
    pun_it, hyd_ops = ccs["CC-PUN-IT"], ccs["CC-HYD-OPS"]
    both = ["DEPT_HEAD", "FINANCE_CONTROLLER"]

    # ---- three older, fully received Pune IT orders. Together they commit exactly 31,50,000 of CC-PUN-IT
    #      (15,81,000 + 9,79,000 + 5,90,000), leaving the PS figure of 18,50,000.
    r = make_requisition(db, rohan, pun_it, [("VL-14", 30)], "REQ-2026-0420", submitted_at=clock(60),
                         location="Pune Office", justification="Laptops for the new analytics floor")
    add_done_steps(db, r, pun_it, both)
    make_po(db, r, "PO-MI-26-00775", date(2026, 9, 28), [("GRN-26-0201", datetime(2026, 10, 6, 11, 0), [("VL-14", 30, 0)])])
    r = make_requisition(db, rohan, pun_it, [("VL-14", 10), ("DK-C1", 20), ("CV-24", 20), ("EL-T2", 20)], "REQ-2026-0425",
                         submitted_at=clock(50), location="Pune Office", justification="Desk setup for the support team")
    add_done_steps(db, r, pun_it, both)
    make_po(db, r, "PO-MI-26-00781", date(2026, 10, 8),
            [("GRN-26-0205", datetime(2026, 10, 16, 11, 0), [("VL-14", 10, 0), ("DK-C1", 20, 0), ("CV-24", 20, 0), ("EL-T2", 20, 0)])])
    r = make_requisition(db, rohan, pun_it, [("VL-14", 10), ("PP-A4", 60)], "REQ-2026-0428", submitted_at=clock(45),
                         location="Pune Office", justification="Laptop replacements and printing paper")
    add_done_steps(db, r, pun_it, both)
    make_po(db, r, "PO-MI-26-00788", date(2026, 10, 14),
            [("GRN-26-0207", datetime(2026, 10, 22, 11, 0), [("VL-14", 10, 0), ("PP-A4", 60, 0)])])

    # ---- the PS purchase order PO-MI-26-00794 (REQ-2026-0431, Hyderabad office expansion, by Meera Pillai)
    r = make_requisition(db, meera, hyd_ops, FOUR, "REQ-2026-0431", submitted_at=clock(30), location="Hyderabad Office",
                         justification="Hyderabad office expansion")
    add_done_steps(db, r, hyd_ops, both)
    po794 = make_po(db, r, "PO-MI-26-00794", date(2026, 10, 27), [
        ("GRN-26-0211", datetime(2026, 11, 16, 11, 0), [("VL-14", 20, 0), ("CV-24", 20, 0), ("DK-C1", 20, 0)]),   # 60 units
        ("GRN-26-0219", datetime(2026, 11, 22, 11, 0), [("EL-T2", 12, 0)])])                                      # 12 chairs
    for line in po794.lines:
        line.promised_date = date(2026, 11, 28) if line.sku == "EL-T2" else date(2026, 11, 14)
        if line.sku == "EL-T2":
            line.revised_date = date(2026, 12, 5)      # the 8 backordered chairs slipped to 5 Dec

    # ---- the three official invoices (status comes from the real matching engine, not typed in)
    def invoice(user, po, no, issue, lines):
        invoice_service.create_invoice(db, user, po.id, no, issue, lines)

    invoice(neeraj, po794, "INV-26-7731", date(2026, 11, 23),
            [{"sku": "VL-14", "quantity": 20, "unit_price": D("52700")}, {"sku": "CV-24", "quantity": 20, "unit_price": D("8900")}])
    invoice(neeraj, po794, "INV-26-7742", date(2026, 11, 24), [{"sku": "DK-C1", "quantity": 20, "unit_price": D("7650")}])
    invoice(neeraj, po794, "INV-26-7758", date(2026, 11, 25), [{"sku": "EL-T2", "quantity": 12, "unit_price": D("6200")}])

    # ---- Zenith: one PO and its invoice (for the isolation tests)
    zr = make_requisition(db, anand, ccs["CC-SUR-OPS"], [("VL-14", 2)], "REQ-2026-0440", submitted_at=clock(20),
                          location="Surat Warehouse")
    add_done_steps(db, zr, ccs["CC-SUR-OPS"], ["DEPT_HEAD"])
    zpo = make_po(db, zr, "PO-ZT-26-00112", date(2026, 11, 6),
                  [("GRN-26-0214", datetime(2026, 11, 13, 11, 0), [("VL-14", 2, 0)])])
    invoice(users["latha.pillai@zenith-tex.example"], zpo, "INV-Z-26-0041", date(2026, 11, 15),
            [{"sku": "VL-14", "quantity": 2, "unit_price": D("55900")}])

    # ---- requisitions in other states (these use the real submit / decide services)
    make_requisition(db, rohan, pun_it, FOUR, "REQ-2026-0457", location="Pune Delivery Center, Hinjewadi",
                     required_by=date(2026, 12, 16), justification="Equipment for the new 20-seat Pune delivery center "
                                                                    "(split delivery)")

    # waiting more than 48 hours with the Department head -> the approval agent proposes an escalation
    r = make_requisition(db, rohan, pun_it, [("VL-14", 10)], "REQ-2026-0460", location="Pune Office",
                         required_by=date(2026, 12, 20), justification="Replacement laptops for support team")
    requisition_service.submit(db, rohan, r.id)
    r.submitted_at = clock(2, 4)
    # waiting 26 hours -> only a reminder (due at 24 hours)
    r = make_requisition(db, meera, hyd_ops, [("DK-C1", 10)], "REQ-2026-0462", location="Hyderabad Office",
                         required_by=date(2026, 12, 18), justification="Docks for the control room")
    requisition_service.submit(db, meera, r.id)
    r.submitted_at = clock(1, 2)

    r = make_requisition(db, meera, hyd_ops, [("VL-14", 20), ("DK-C1", 20)], "REQ-2026-0455", location="Hyderabad Office",
                         justification="Laptop refresh")
    requisition_service.submit(db, meera, r.id)
    approval_service.decide(db, users[SURESH], r.steps[0].id, "REJECTED",
                            "Duplicate of REQ-2026-0431, please reuse the existing order.")
    r.submitted_at = clock(5)

    r = make_requisition(db, meera, hyd_ops, [("EL-T2", 10), ("AV-04", 1)], "REQ-2026-0456", location="Hyderabad Office",
                         justification="Chairs and a speakerphone for the meeting room")
    requisition_service.submit(db, meera, r.id)      # AV-04 is off-contract -> Procurement manager is added
    approval_service.decide(db, users[SURESH], r.steps[0].id, "CHANGES_REQUESTED",
                            "Please split the speakerphone into a separate off-contract request.")
    r.submitted_at = clock(3)

    cart_service._get_or_create(db, rohan)           # make sure Rohan has an (empty) cart row
    db.flush()


def seed_office_stock(db, orgs, ccs):
    """What the Reorder agent reads. PS example: PaperPlus A4 has 14 boxes at Pune and ~4.5 boxes are used a day."""
    org = orgs[M].id
    for sku, loc, on_hand, usage in [("PP-A4", "Pune Delivery Center", 14, "4.5"), ("ST-02", "Pune Delivery Center", 320, "6"),
                                     ("ST-05", "Pune Delivery Center", 90, "2"), ("PR-04", "Pune Delivery Center", 12, "0.4"),
                                     ("PP-A4", "Hyderabad Office", 400, "5")]:
        db.add(OfficeStock(organization_id=org, cost_center_id=ccs["CC-PUN-IT" if "Pune" in loc else "CC-HYD-OPS"].id,
                           sku=sku, location=loc, on_hand=on_hand, daily_usage=D(usage)))


# ------------------------------------------------------------------ knowledge documents (AI-B)
def make_sample_pdf(path, title: str, body: str) -> None:
    import pymupdf as fitz
    doc = fitz.open()
    page = doc.new_page()
    lines = [title.upper(), ""]
    for line in body.splitlines():
        lines.append(line[3:].upper() if line.startswith("## ") else line)
    page.insert_textbox(fitz.Rect(50, 50, 545, 790), "\n".join(lines), fontsize=10)
    doc.save(str(path))


def seed_knowledge(db, orgs):
    folder = config.SEED_DIR / "knowledge"
    gen = folder / "generated"
    gen.mkdir(exist_ok=True)
    for path in sorted(folder.glob("*.md")):
        meta, body = ai_b.parse_markdown(path.read_text(encoding="utf-8"))
        org = orgs.get(meta.get("organization", ""))
        source = path.name
        if meta.get("format") == "pdf":     # prove PDF ingestion: write a real PDF, then read it back
            pdf = gen / (path.stem + ".pdf")
            make_sample_pdf(pdf, meta["title"], body)
            body = ai_b.pdf_to_markdown(ai_b.extract_pdf_text(str(pdf)))
            body = body.split("\n", 1)[1] if body.startswith("## ") else body   # drop the title line
            source = pdf.name
        ai_b.ingest(db, meta, body, org.id if org else None, source)


def run(reset: bool = True) -> None:
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
        db.commit()
    print("Seed complete. Demo password for every user:", PASSWORD)


if __name__ == "__main__":
    run()
