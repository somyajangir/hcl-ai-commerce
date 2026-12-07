"""Request bodies (Pydantic). FastAPI rejects bad JSON with a 422 before our code runs.
Note: no price, no organization_id and no role field exists in any request - the server decides those."""
from datetime import date

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    legal_name: str = Field(min_length=2, max_length=200)
    company_type: str = "Private Limited"
    gstin: str
    pan: str
    state: str = ""
    address: str = ""
    admin_name: str = Field(min_length=2)
    admin_email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    admin_mobile: str = Field(pattern=r"^(\+91[- ]?)?[6-9]\d{9}$")          # Indian 10-digit mobile
    requested_payment_terms_days: int = Field(default=30, ge=0, le=120)
    password: str


class LoginIn(BaseModel):
    email: str
    password: str


class CartItemIn(BaseModel):
    sku: str
    quantity: int = Field(ge=1, le=100000)


class CartIn(BaseModel):
    items: list[CartItemIn]


class RequisitionCreateIn(BaseModel):
    cost_center_id: int
    delivery_location: str = Field(min_length=2, max_length=200)
    required_by: date | None = None
    justification: str = Field(default="", max_length=1000)


class RequisitionUpdateIn(BaseModel):
    items: list[CartItemIn] | None = None
    cost_center_id: int | None = None
    delivery_location: str | None = None
    required_by: date | None = None
    justification: str | None = None


class DecisionIn(BaseModel):
    decision: str  # APPROVED | REJECTED | CHANGES_REQUESTED
    comment: str = Field(default="", max_length=500)


class ReceiptLineIn(BaseModel):
    po_line_id: int
    qty_received: int = Field(ge=0)
    qty_damaged: int = Field(default=0, ge=0)


class ReceiptIn(BaseModel):
    lines: list[ReceiptLineIn]


class InvoiceLineIn(BaseModel):
    sku: str
    quantity: int = Field(ge=1)
    unit_price: float = Field(gt=0)


class InvoiceIn(BaseModel):
    po_id: int
    invoice_no: str = Field(min_length=3, max_length=40)
    issue_date: date
    lines: list[InvoiceLineIn]


class ResolveIn(BaseModel):
    action: str  # QUERY_SUPPLIER | REQUEST_CREDIT_NOTE | ACCEPT_VARIANCE
    note: str = Field(default="", max_length=300)


class AssistantIn(BaseModel):
    message: str = Field(min_length=2, max_length=1000)
    cost_center_id: int | None = None


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    history: list[str] = Field(default_factory=list, max_length=6)  # previous questions, for follow-ups
    doc_type: str | None = Field(default=None, max_length=20)       # optional filter: POLICY, CONTRACT, PROCEDURE, MANUAL
