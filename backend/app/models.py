"""Database tables (one Python class = one table). See docs/DESIGN.md section 4.

Rules used everywhere:
  * Money is NUMERIC(14,2) / Decimal, never float.
  * Every company-owned table has organization_id (multi-tenant isolation).
  * Prices on requisition/PO lines are COPIED (frozen) so later price changes do not rewrite history.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric,
                        String, Text, UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

Money = Numeric(14, 2)


class Organization(Base):
    __tablename__ = "organization"
    id: Mapped[int] = mapped_column(primary_key=True)
    legal_name: Mapped[str] = mapped_column(String(200))
    short_code: Mapped[str] = mapped_column(String(4))  # used in PO numbers, e.g. MI -> PO-MI-26-00794
    company_type: Mapped[str] = mapped_column(String(50), default="Private Limited")
    gstin: Mapped[str] = mapped_column(String(15), unique=True)
    pan: Mapped[str] = mapped_column(String(10))
    state: Mapped[str] = mapped_column(String(60), default="")
    address: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(30), default="PENDING_VERIFICATION")  # or ACTIVE
    payment_terms_days: Mapped[int] = mapped_column(Integer, default=30)          # agreed terms (set by staff)
    requested_payment_terms_days: Mapped[int | None] = mapped_column(Integer, nullable=True)  # asked at registration
    credit_limit: Mapped[Decimal] = mapped_column(Money, default=0)
    credit_used: Mapped[Decimal] = mapped_column(Money, default=0)                # available = limit - used
    org_code: Mapped[str] = mapped_column(String(20), default="")                 # shown to users, e.g. MI-00418
    __table_args__ = (CheckConstraint("substr(gstin, 3, 10) = pan", name="ck_pan_matches_gstin"),)


class AppUser(Base):
    __tablename__ = "app_user"  # "user" is a reserved word in PostgreSQL
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organization.id"))
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    mobile: Mapped[str] = mapped_column(String(15), default="")
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20))  # BUYER APPROVER FINANCE MANAGER ADMIN
    approver_level: Mapped[str | None] = mapped_column(String(30), nullable=True)  # DEPT_HEAD / FINANCE_CONTROLLER / CFO
    cost_center_id: Mapped[int | None] = mapped_column(ForeignKey("cost_center.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    organization: Mapped["Organization"] = relationship()


class CostCenter(Base):
    __tablename__ = "cost_center"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organization.id"))
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(120), default="")
    annual_budget: Mapped[Decimal] = mapped_column(Money)
    spent: Mapped[Decimal] = mapped_column(Money, default=0)  # includes committed POs
    dept_head_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # plain int: avoids a circular FK
    __table_args__ = (UniqueConstraint("organization_id", "code"),
                      CheckConstraint("spent <= annual_budget", name="ck_budget_not_exceeded"))


class Supplier(Base):
    __tablename__ = "supplier"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    gstin: Mapped[str] = mapped_column(String(15), default="")
    lead_time_days: Mapped[int] = mapped_column(Integer, default=7)


class CatalogItem(Base):
    """Shared by all companies. Each company's price is in ContractPrice."""
    __tablename__ = "catalog_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(60))
    specifications: Mapped[dict] = mapped_column(JSON, default=dict)
    list_price: Mapped[Decimal] = mapped_column(Money)
    stock: Mapped[int] = mapped_column(Integer, default=0)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=7)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("supplier.id"))
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    supplier: Mapped["Supplier"] = relationship()


class ContractPrice(Base):
    """One row per volume tier: 'from min_qty units, this company pays unit_price'."""
    __tablename__ = "contract_price"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organization.id"))
    sku: Mapped[str] = mapped_column(String(30))
    min_qty: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[Decimal] = mapped_column(Money)
    valid_from: Mapped[date] = mapped_column(Date)
    valid_to: Mapped[date] = mapped_column(Date)
    __table_args__ = (UniqueConstraint("organization_id", "sku", "min_qty"),)


class Cart(Base):
    __tablename__ = "cart"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organization.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"), unique=True)
    items: Mapped[list["CartItem"]] = relationship(cascade="all, delete-orphan")


class CartItem(Base):
    __tablename__ = "cart_item"  # no price stored on purpose: price is looked up on every read
    id: Mapped[int] = mapped_column(primary_key=True)
    cart_id: Mapped[int] = mapped_column(ForeignKey("cart.id"))
    sku: Mapped[str] = mapped_column(String(30))
    quantity: Mapped[int] = mapped_column(Integer)
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_cart_qty_positive"),)


class Requisition(Base):
    __tablename__ = "requisition"
    id: Mapped[int] = mapped_column(primary_key=True)
    req_no: Mapped[str] = mapped_column(String(30), unique=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organization.id"))
    requester_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"))
    cost_center_id: Mapped[int] = mapped_column(ForeignKey("cost_center.id"))
    delivery_location: Mapped[str] = mapped_column(String(200), default="")
    required_by: Mapped[date | None] = mapped_column(Date, nullable=True)
    justification: Mapped[str] = mapped_column(Text, default="")
    # DRAFT SUBMITTED APPROVED REJECTED CHANGES_REQUESTED ORDERED
    status: Mapped[str] = mapped_column(String(30), default="DRAFT")
    status_note: Mapped[str] = mapped_column(String(300), default="")
    subtotal: Mapped[Decimal] = mapped_column(Money, default=0)
    gst: Mapped[Decimal] = mapped_column(Money, default=0)
    total: Mapped[Decimal] = mapped_column(Money, default=0)
    route_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lines: Mapped[list["RequisitionLine"]] = relationship(cascade="all, delete-orphan", order_by="RequisitionLine.id")
    steps: Mapped[list["ApprovalStep"]] = relationship(cascade="all, delete-orphan", order_by="ApprovalStep.step_no")


class RequisitionLine(Base):
    __tablename__ = "requisition_line"
    id: Mapped[int] = mapped_column(primary_key=True)
    requisition_id: Mapped[int] = mapped_column(ForeignKey("requisition.id"))
    sku: Mapped[str] = mapped_column(String(30))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Money)
    tier_min_qty: Mapped[int] = mapped_column(Integer, default=1)
    line_total: Mapped[Decimal] = mapped_column(Money)
    is_on_contract: Mapped[bool] = mapped_column(Boolean, default=True)


class ApprovalRule(Base):
    """The approval matrix as data. First rule (by sort_order) with subtotal <= max_value wins."""
    __tablename__ = "approval_rule"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(20), default="2026.2")
    sort_order: Mapped[int] = mapped_column(Integer)
    max_value: Mapped[Decimal | None] = mapped_column(Money, nullable=True)  # None = no upper limit
    levels: Mapped[list] = mapped_column(JSON, default=list)  # e.g. ["DEPT_HEAD", "FINANCE_CONTROLLER"]
    auto_approve: Mapped[bool] = mapped_column(Boolean, default=False)


class ApprovalStep(Base):
    __tablename__ = "approval_step"
    id: Mapped[int] = mapped_column(primary_key=True)
    requisition_id: Mapped[int] = mapped_column(ForeignKey("requisition.id"))
    step_no: Mapped[int] = mapped_column(Integer)
    approver_user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"))
    approver_level: Mapped[str] = mapped_column(String(30))
    decision: Mapped[str | None] = mapped_column(String(30), nullable=True)  # APPROVED REJECTED CHANGES_REQUESTED
    comment: Mapped[str] = mapped_column(String(500), default="")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    approver: Mapped["AppUser"] = relationship()
    __table_args__ = (UniqueConstraint("requisition_id", "step_no"),)


class PurchaseOrder(Base):
    __tablename__ = "purchase_order"
    id: Mapped[int] = mapped_column(primary_key=True)
    po_no: Mapped[str] = mapped_column(String(30), unique=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organization.id"))
    requisition_id: Mapped[int] = mapped_column(ForeignKey("requisition.id"))
    supplier_id: Mapped[int] = mapped_column(ForeignKey("supplier.id"))
    status: Mapped[str] = mapped_column(String(20), default="ISSUED")
    payment_terms_days: Mapped[int] = mapped_column(Integer, default=30)
    issue_date: Mapped[date] = mapped_column(Date)
    subtotal: Mapped[Decimal] = mapped_column(Money)
    gst: Mapped[Decimal] = mapped_column(Money)
    total: Mapped[Decimal] = mapped_column(Money)
    supplier: Mapped["Supplier"] = relationship()
    lines: Mapped[list["PoLine"]] = relationship(cascade="all, delete-orphan", order_by="PoLine.id")
    receipts: Mapped[list["GoodsReceipt"]] = relationship(cascade="all, delete-orphan", order_by="GoodsReceipt.id")
    # one PO per requisition+supplier: the database itself stops duplicate orders
    __table_args__ = (UniqueConstraint("requisition_id", "supplier_id"),)


class PoLine(Base):
    __tablename__ = "po_line"
    id: Mapped[int] = mapped_column(primary_key=True)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_order.id"))
    sku: Mapped[str] = mapped_column(String(30))
    qty_ordered: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Money)
    promised_date: Mapped[date] = mapped_column(Date)
    revised_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class GoodsReceipt(Base):
    __tablename__ = "goods_receipt"
    id: Mapped[int] = mapped_column(primary_key=True)
    grn_no: Mapped[str] = mapped_column(String(30), unique=True)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_order.id"))
    received_at: Mapped[datetime] = mapped_column(DateTime)
    received_by: Mapped[int] = mapped_column(ForeignKey("app_user.id"))
    lines: Mapped[list["GrnLine"]] = relationship(cascade="all, delete-orphan", order_by="GrnLine.id")


class GrnLine(Base):
    __tablename__ = "grn_line"
    id: Mapped[int] = mapped_column(primary_key=True)
    grn_id: Mapped[int] = mapped_column(ForeignKey("goods_receipt.id"))
    po_line_id: Mapped[int] = mapped_column(ForeignKey("po_line.id"))
    qty_received: Mapped[int] = mapped_column(Integer)
    qty_damaged: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (CheckConstraint("qty_received >= 0 AND qty_damaged >= 0 AND qty_damaged <= qty_received",
                                      name="ck_grn_quantities"),)


class Invoice(Base):
    __tablename__ = "invoice"
    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_no: Mapped[str] = mapped_column(String(40))
    organization_id: Mapped[int] = mapped_column(ForeignKey("organization.id"))
    supplier_id: Mapped[int] = mapped_column(ForeignKey("supplier.id"))
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_order.id"))
    issue_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Money)  # includes GST
    status: Mapped[str] = mapped_column(String(20))  # MATCHED MATCHED_PARTIAL ON_HOLD PAID
    variance_pct: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=0)
    variance_amount: Mapped[Decimal] = mapped_column(Money, default=0)
    hold_reason: Mapped[str] = mapped_column(String(400), default="")
    resolution_note: Mapped[str] = mapped_column(String(400), default="")
    po: Mapped["PurchaseOrder"] = relationship()
    supplier: Mapped["Supplier"] = relationship()
    lines: Mapped[list["InvoiceLine"]] = relationship(cascade="all, delete-orphan", order_by="InvoiceLine.id")
    # the same supplier cannot send the same invoice number twice
    __table_args__ = (UniqueConstraint("invoice_no", "supplier_id"),)


class InvoiceLine(Base):
    __tablename__ = "invoice_line"
    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoice.id"))
    sku: Mapped[str] = mapped_column(String(30))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Money)


class KnowledgeDocument(Base):
    """One row per document VERSION. organization_id NULL means 'visible to every company'."""
    __tablename__ = "knowledge_document"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    doc_type: Mapped[str] = mapped_column(String(50))
    version: Mapped[str] = mapped_column(String(20))
    effective_date: Mapped[date] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organization.id"), nullable=True)
    audience: Mapped[list] = mapped_column(JSON, default=list)  # BUYER APPROVER FINANCE STAFF
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    source_file: Mapped[str] = mapped_column(String(200), default="")
    source_text: Mapped[str] = mapped_column(Text, default="")      # the cleaned text, kept so the document can be re-indexed
    chunks: Mapped[list["DocumentChunk"]] = relationship(cascade="all, delete-orphan")


class DocumentChunk(Base):
    __tablename__ = "document_chunk"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("knowledge_document.id"))
    section: Mapped[str] = mapped_column(String(200))
    chunk_text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list] = mapped_column(JSON)  # list of floats (see ai/embeddings.py)
    token_count: Mapped[int] = mapped_column(Integer, default=0)      # words in the chunk (rough size)
    embedding_model: Mapped[str] = mapped_column(String(60), default="")
    document: Mapped["KnowledgeDocument"] = relationship(overlaps="chunks")


class AiInteraction(Base):
    __tablename__ = "ai_interaction"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"))
    organization_id: Mapped[int] = mapped_column(ForeignKey("organization.id"))
    module: Mapped[str] = mapped_column(String(10))  # AI-A or AI-B
    question_masked: Mapped[str] = mapped_column(Text)
    response_json: Mapped[dict] = mapped_column(JSON)
    sources: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[str] = mapped_column(String(10), default="")
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(15), default="OK")  # OK FALLBACK ERROR
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AgentAction(Base):
    """AI-C: what an agent proposed / did / was blocked from doing."""
    __tablename__ = "agent_action"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organization.id"))
    agent: Mapped[str] = mapped_column(String(30))
    tool: Mapped[str] = mapped_column(String(50))
    input: Mapped[dict] = mapped_column(JSON, default=dict)
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    reason: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(15))  # PROPOSED APPROVED REJECTED EXECUTED BLOCKED
    approver_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    guardrail_id: Mapped[str] = mapped_column(String(10), default="")
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)   # 0.00 - 1.00 (PS: AgentAction.confidence)
    sources: Mapped[list] = mapped_column(JSON, default=list)                          # documents the agent relied on (G5)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AgentSetting(Base):
    """Kill switch (guardrail G8). agent = 'ALL' or one agent name; paused agents refuse to run."""
    __tablename__ = "agent_setting"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organization.id"))
    agent: Mapped[str] = mapped_column(String(30))
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("organization_id", "agent", name="uq_agent_setting"),)


class OfficeStock(Base):
    """Stock held at a company site plus daily usage. Only the Reorder agent reads it (days of cover)."""
    __tablename__ = "office_stock"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organization.id"))
    cost_center_id: Mapped[int] = mapped_column(ForeignKey("cost_center.id"))
    sku: Mapped[str] = mapped_column(String(30))
    location: Mapped[str] = mapped_column(String(80))
    on_hand: Mapped[int] = mapped_column(Integer)
    daily_usage: Mapped[Decimal] = mapped_column(Numeric(8, 2))


class AuditLog(Base):
    """Append-only list of key events. Nothing in the app updates or deletes these rows."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actor_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[str] = mapped_column(String(400), default="")
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
