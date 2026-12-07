# ProcureHub — Solution Design (Use Case 1)

Status: DRAFT for the 30-minute design phase. No application code exists yet.
Source of truth for requirements: the official PDF (IDs `PH-A1 … PH-J7`, acceptance scenarios `AS-1 … AS-21`).
Items marked **[OURS]** are our own design decisions, not official requirements.

---

## 0. Decisions log

| # | Decision | Why |
|---|---|---|
| D1 | Use Case 1 (ProcureHub) | Team choice. |
| D2 | Python + FastAPI backend, not Java | Organizers said verbally that any stack is fine if we can explain it. The written PS says Java. **Get this confirmed with an evaluator early.** Reason for Python: the team is strongest in Python and GenAI, and the AI parts are the most valuable part. |
| D3 | Modular monolith (one backend, one database) | One-day build, 4 people. Microservices would add network and deployment problems with no benefit. |
| D4 | All money rules live in Python code, never in the LLM | Official rule (PH-H3, section 1.4). |
| D5 | Business date is a setting, seeded as 25 Nov 2026 **[OURS]** | The demo data (49 days to renewal, "5 Dec delayed", required-by 16 Dec, expired policy dates) only makes sense on that date. A setting keeps the demo reproducible. |

---

## 1. One-paragraph summary

A company registers, its buyers browse a catalogue showing **their own contract prices**, build a cart, and turn it into a **requisition**.
The system checks the **budget** and works out the **approval route** from a configured matrix. Approvers approve in order.
After the last approval a **purchase order (PO)** is created and the budget is committed. Goods arrive and the buyer records a **goods receipt (GRN)**.
The supplier's **invoice** is matched against PO + GRN (**three-way match**). Matched invoices can be released; mismatched ones are held.
Two AI helpers sit on top: **AI-A** (turns plain language into catalogue recommendations) and **AI-B** (answers policy questions from approved documents only, with sources).

---

## 2. Architecture

```
 React + Vite + TypeScript + Tailwind  (browser)
            |  HTTPS/JSON  (fetch, Authorization: Bearer <JWT>)
            v
 Uvicorn  (web server: receives raw HTTP, hands it to FastAPI)
            v
 FastAPI app
   ├─ Routers (routes/*.py)      URL + method -> endpoint function
   ├─ Dependencies               get_db(), get_current_user() (reads JWT), require_role(...)
   ├─ Pydantic schemas           validate request JSON, shape response JSON
   ├─ Services (services/*.py)   ALL business rules (pricing, budget, approval, PO, GRN, matching)
   ├─ Repositories (repos/*.py)  tenant-scoped DB queries (every function needs org_id)
   └─ AI package (ai/*.py)       llm client, AI-A pipeline, AI-B (ingest + retrieve + answer), AI-C agents
            v
 SQLAlchemy 2.0 (ORM) + psycopg  ->  PostgreSQL 18
                                      (business tables + knowledge chunks + AI logs)
 LLM provider API  <-  only called from ai/llm_client.py (one place, easy to mock in tests)
```

**Why layers?** Routers only deal with HTTP. Services contain the rules and know nothing about HTTP, so the same
service can be called by an endpoint, an AI agent, or a test. Example: the Invoice Agent calls the *same*
`matching_service.match_invoice()` that the Finance screen uses — no duplicated logic.

**Repositories [OURS]:** kept thin — plain functions like `get_po(db, org_id, po_id)`. Their purpose is to make it impossible to
forget the company filter. Services never write raw `select(PurchaseOrder)` for tenant data.

### Folder layout (created only when coding starts)
```
backend/app/{main.py, config.py, database.py, deps.py, models/, schemas/, routes/, services/, repos/, ai/, seed/}
backend/tests/
frontend/            (Vite app)
db/schema.sql        (exported with pg_dump -s, a deliverable)
db/seeds/            (CSV/JSON/Markdown seed data + knowledge documents)
docs/
```

### How key actions travel through the system
1. **Buyer searches catalogue** — React calls `GET /api/catalog/items?query=laptop` → router → `get_current_user` (JWT gives user + org_id)
   → `catalog_service.search(org_id, …)` → repo joins `catalog_item` with `contract_price` **for that org only** →
   pricing service picks tier → JSON list back.
2. **Add to cart** — `PUT /api/cart` with `{sku, quantity}` only. The client never sends a price. Server recalculates on every read.
3. **Submit requisition** — `POST /api/requisitions/{id}/submit` → one DB transaction: recompute totals, budget check, build approval route,
   create approval steps, set status `SUBMITTED` (or `APPROVED` + create PO if auto-approved).
4. **Approver approves** — `POST /api/approvals/{step_id}/decision` → transaction: lock the step row, check it is this user's turn and still pending,
   record decision; if it was the last step → create PO + commit budget in the same transaction.
5. **PO generated** — inside the approval transaction (above). Unique constraint stops a second PO for the same requisition+supplier.
6. **Goods receipt** — `POST /api/purchase-orders/{id}/receipts` → lock PO lines, check `received + new ≤ ordered`, insert GRN, update PO status.
7. **Finance releases invoice** — `POST /api/invoices/{id}/release` → `UPDATE … WHERE status='MATCHED'`; if 0 rows changed → 409 (held, paid already, or not found).
8. **AI-A** — `POST /api/ai/assistant` → ai_a pipeline (section 8) → services for price/stock/budget → validated JSON.
9. **AI-B** — `POST /api/ai/knowledge/ask` → ai_b pipeline (section 9) → filtered retrieval → LLM → validated JSON.

### Errors
Services raise small Python exceptions (`NotFound`, `Forbidden`, `BusinessRuleError`, `Conflict`). One FastAPI exception handler turns them into
`404 / 403 / 422 / 409` JSON with a plain message. Unexpected errors → `500` with a generic message (details only in server logs).

---

## 2.5 End-to-end flow and status lifecycles

```
Register ─► (Pending→Active) ─► Login(JWT) ─► Catalogue(own prices) ─► Cart ─► Requisition(Draft)
 ─► Submit: [budget check + approval route] ─► Approval steps (sequential)  ──reject/changes──► back to buyer
 ─► last approval (or auto): [ONE TRANSACTION: create PO + commit budget] ─► PO Issued
 ─► Goods arrive ─► GRN (qty received/damaged, backorder) ─► PO Partly received / Received
 ─► Supplier invoice ─► Three-way match ─► MATCHED / MATCHED_PARTIAL ─► Finance releases ─► PAID
                                          └► ON_HOLD (price/qty) ─► query supplier / credit note / accept variance (controller)
 AI-A and AI-B can be opened from any screen; they only READ business data (AI-A may pre-fill a draft requisition).
```

```mermaid
stateDiagram-v2
  direction LR
  state "Requisition" as R {
    [*] --> DRAFT
    DRAFT --> SUBMITTED: submit (budget ok)
    SUBMITTED --> APPROVED: last step approved / auto
    SUBMITTED --> REJECTED: reject (comment required)
    SUBMITTED --> CHANGES_REQUESTED: send back
    CHANGES_REQUESTED --> DRAFT: buyer edits
    APPROVED --> ORDERED: PO created (same transaction)
  }
```
```mermaid
stateDiagram-v2
  direction LR
  [*] --> ISSUED: PO created
  ISSUED --> PARTLY_RECEIVED: GRN < ordered
  PARTLY_RECEIVED --> RECEIVED: GRN completes all lines
  ISSUED --> RECEIVED: full GRN
  RECEIVED --> CLOSED: all invoices paid
  ISSUED --> CANCELED
```
```mermaid
stateDiagram-v2
  direction LR
  [*] --> NEW: invoice received
  NEW --> MATCHED: all match
  NEW --> MATCHED_PARTIAL: matches what arrived
  NEW --> ON_HOLD: price >1% or qty > received
  ON_HOLD --> MATCHED: credit note / variance accepted by controller
  MATCHED --> PAID: release (sandbox)
  MATCHED_PARTIAL --> PAID: release (sandbox)
```
Organization: `PENDING_VERIFICATION → ACTIVE`. Approval step: `PENDING → APPROVED | REJECTED | CHANGES_REQUESTED` (only the first undecided step is actionable).

---

## 2.6 Team reference diagrams (PNG, in `docs/diagrams/`)

Four diagrams supplied by the team. They are kept as-is, and this section records how each one relates to the design above.

| File | Shows | Relation to this design |
|---|---|---|
| `docs/diagrams/1_system_architecture.png` | Users, React, FastAPI, auth, routes, three service groups, AI-A/B/C, LLM, embedding model, FAISS, repository, PostgreSQL | Matches section 2. The three service groups (Company & Catalogue, Procurement, Finance) are a coarser grouping of our services (pricing, cart, budget, approval, PO, receipt, matching). Use it as the team ownership view. "Controllers" means our router/endpoint functions. **Open point: it shows FAISS.** See the note below. |
| `docs/diagrams/2_business_flow.png` | Registration to payment, with auto-approval, changes required, rejected | Matches section 2.5. Our version adds: pending (unverified) company state, CFO step, off-contract adds Procurement manager, and an ON HOLD resolution path (credit note or controller accepts). |
| `docs/diagrams/3_request_lifecycle.png` | Request to response through Uvicorn, router, auth dependency, Pydantic, endpoint, service, repository, SQLAlchemy, PostgreSQL | Matches our request lifecycle exactly. |
| `docs/diagrams/4_er_diagram.png` | Core ER diagram | Matches section 4 for the core tables. It does not show `APPROVAL_RULE`, `AUDIT_LOG` or `AGENT_ACTION`, which our design has. It names the user table `USER`; we use `APP_USER` because `user` is a reserved word in PostgreSQL. |

**FAISS vs PostgreSQL + NumPy (still undecided, team to choose):** at about 70 chunks, FAISS gives no speed benefit. It has no built-in metadata filter, but our rule is "filter first, search second". If the team keeps FAISS, the retrieval code must (1) pick allowed chunk ids with SQL (active, in date, own company, audience), then (2) search only those vectors. We recommend PostgreSQL + NumPy (vectors stored with the chunks, one fewer moving part). Whichever is chosen, update diagram 1 and section 9 together.

---

## 3. Technology choices (what / why / alternatives)

| Tech | What it does | Why us | Alternatives, and why not |
|---|---|---|---|
| **FastAPI** | Python web framework: routing, validation, auto docs (Swagger) | We know Python; Pydantic validation is built in; `/docs` page doubles as live API demo | Flask: no built-in validation/docs. Django: heavier, its ORM/admin is more than we need. Spring Boot (Java): the PS stack, but the team lacks time to learn it today. |
| **Uvicorn** | The server process that speaks HTTP and runs FastAPI | FastAPI needs an ASGI server | Gunicorn/Hypercorn: no benefit here. |
| **Pydantic v2** | Turns JSON into typed Python objects and rejects bad input | Also validates **LLM output** against a schema (required by PS) | Manual `if` checks: error-prone. |
| **SQLAlchemy 2.0** | Maps tables to Python classes, builds SQL safely (parameterised) | Stops SQL injection; gives transactions and `with_for_update()` row locks | Raw SQL: more typing and risk. Django ORM: needs Django. |
| **PostgreSQL** | Relational database | The data is relational (orders → lines → receipts → invoices), needs transactions, constraints, row locks, `NUMERIC` for money. Already installed. | MongoDB: no real multi-table transactions/constraints; money-and-approval data is strongly relational. SQLite: single-writer, weak concurrency, no row-level locks — we must demonstrate safe concurrent approvals. |
| **Alembic** | Migrations | **Skipped** [OURS]. `create_all()` + a reset-able seed script is enough for a one-day build, and we export `db/schema.sql`. | Add later if schema must evolve in production. |
| **JWT (PyJWT) + bcrypt** | Stateless login token; salted password hashing | No server session store needed; token carries user id, org id, role, expiry (60 min). Official rule: salted hashes + expiring sessions. | Server sessions/cookies: needs a store. Use `bcrypt` library directly (passlib has version problems with newer bcrypt). |
| **React + Vite + TS + Tailwind** | Browser UI | Fast to build a polished UI; TS catches contract mistakes | Server-rendered templates: weaker UX for the AI chat panels. |
| **LLM API (provider TBD)** | Extract requirements, write reasons, answer from evidence | Needed for language understanding | Local model: slower on our laptops. Provider is chosen by available credentials. |
| **Embeddings + vector search** | Find document chunks by meaning | See section 9 — **recommendation: store vectors in PostgreSQL, filter by metadata in SQL first, then compare with NumPy cosine similarity** | **FAISS:** works, but at ~60–100 chunks it adds nothing, and it has no native metadata filter, so we would filter first anyway. **pgvector:** best "production" answer, but installing the extension on Windows PostgreSQL 18 is risky today. Both are listed as the scaling path. |
| **PyMuPDF** | Extract text from PDF | One sample doc will be a PDF to prove PDF ingestion (PH-I1) | pypdf: fine too. |
| **pytest** | Tests | Required: core-logic tests + one AI schema test | — |
| **LangGraph** | Agent graphs | Only for AI-C, and probably not needed (see section 10) | Plain Python loop. |

---

## 4. Database design

All money columns are `NUMERIC(14,2)` and handled as Python `Decimal` (never float). Rounding: `ROUND_HALF_UP`.
Every business table (except shared catalogue/supplier/knowledge-for-all rows) has `organization_id`. IDs are integers (UUID not needed).

### ER diagram
```mermaid
erDiagram
  ORGANIZATION ||--o{ APP_USER : has
  ORGANIZATION ||--o{ COST_CENTER : owns
  ORGANIZATION ||--o{ CONTRACT_PRICE : negotiated
  ORGANIZATION ||--o{ APPROVAL_RULE : configures
  SUPPLIER ||--o{ CATALOG_ITEM : supplies
  CATALOG_ITEM ||--o{ CONTRACT_PRICE : priced_by
  APP_USER ||--o| CART : owns
  CART ||--o{ CART_ITEM : contains
  COST_CENTER ||--o{ REQUISITION : charged_to
  APP_USER ||--o{ REQUISITION : raises
  REQUISITION ||--o{ REQUISITION_LINE : has
  REQUISITION ||--o{ APPROVAL_STEP : routed_through
  REQUISITION ||--o{ PURCHASE_ORDER : becomes
  SUPPLIER ||--o{ PURCHASE_ORDER : receives
  PURCHASE_ORDER ||--o{ PO_LINE : has
  PURCHASE_ORDER ||--o{ GOODS_RECEIPT : received_by
  GOODS_RECEIPT ||--o{ GRN_LINE : has
  PO_LINE ||--o{ GRN_LINE : received_against
  PURCHASE_ORDER ||--o{ INVOICE : billed_by
  INVOICE ||--o{ INVOICE_LINE : has
  ORGANIZATION |o--o{ KNOWLEDGE_DOCUMENT : scoped_to
  KNOWLEDGE_DOCUMENT ||--o{ DOCUMENT_CHUNK : split_into
  APP_USER ||--o{ AI_INTERACTION : logs
  ORGANIZATION ||--o{ AUDIT_LOG : records
  ORGANIZATION ||--o{ AGENT_ACTION : proposes
```

### Tables (plain English)

| Table | Why it exists | Key columns / constraints |
|---|---|---|
| `organization` | One row per buying company (the tenant). | `legal_name`, `company_type`, `gstin` **UNIQUE**, `pan`, `state`, `address`, `status` (`PENDING_VERIFICATION`/`ACTIVE`), `payment_terms_days` (30/45), `credit_limit`. CHECK: `substr(gstin,3,10) = pan`. |
| `app_user` | People who log in. Exactly one company each. | `organization_id` FK NOT NULL, `email` **UNIQUE**, `password_hash`, `role` (`BUYER/APPROVER/FINANCE/MANAGER/ADMIN`), `approver_level` (`DEPT_HEAD/FINANCE_CONTROLLER/CFO`, nullable) **[OURS]**, `cost_center_id` (nullable), `status`. |
| `cost_center` | A budget bucket. | `organization_id`, `code` (UNIQUE per org), `annual_budget`, `spent` (includes committed POs), `dept_head_user_id` **[OURS]**. CHECK `spent <= annual_budget`. Remaining = budget − spent. |
| `supplier` | Who we buy from. | `name`, `gstin`, `lead_time_days`. |
| `catalog_item` | One product, shared by all companies. | `sku` UNIQUE, `name`, `category`, `specifications` (JSONB), `list_price`, `stock`, `lead_time_days`, `supplier_id` **[OURS: the PS model lacks this link but a PO needs one supplier]**, `status`. |
| `contract_price` | This is how each company gets its own price. | `organization_id`, `sku`, `min_qty`, `unit_price`, `valid_from`, `valid_to`. UNIQUE(org, sku, min_qty). One row per tier. |
| `cart`, `cart_item` | A buyer's working basket. | `cart(user_id UNIQUE, organization_id)`, `cart_item(cart_id, sku, quantity>0)`. **No price stored.** |
| `requisition`, `requisition_line` | The internal buy request. | `req_no` UNIQUE, `organization_id`, `requester_id`, `cost_center_id`, `delivery_location`, `required_by`, `justification`, `status` (`DRAFT/SUBMITTED/APPROVED/REJECTED/CHANGES_REQUESTED/ORDERED`), `subtotal`, `gst`, `total`, `route_version`. Lines store `sku, quantity, unit_price, tier_min_qty, line_total, is_on_contract, delivery_date` — prices are **frozen** here at submission. |
| `approval_rule` | The approval matrix as configuration. | `organization_id` (or global), `version`, `min_value`, `max_value`, `levels` (array of approver_level), `auto_approve` bool; plus setting `off_contract_adds_manager`. |
| `approval_step` | The actual chain created for one requisition. | `requisition_id`, `step_no`, `approver_user_id`, `approver_level`, `decision` (null/`APPROVED`/`REJECTED`/`CHANGES_REQUESTED`), `comment`, `decided_at`, `created_at`. UNIQUE(requisition_id, step_no). |
| `purchase_order`, `po_line` | The formal order. Immutable except status. | `po_no` UNIQUE, `requisition_id`, `supplier_id`, `status` (`ISSUED/PARTLY_RECEIVED/RECEIVED/CLOSED/CANCELED`), `payment_terms_days`, `subtotal/gst/total`. **UNIQUE(requisition_id, supplier_id)** = no duplicate PO. Lines: `sku, qty_ordered, unit_price, promised_date, revised_date`. |
| `goods_receipt`, `grn_line` | What actually arrived. | `grn_no` UNIQUE, `po_id`, `received_at`, `received_by`. Lines: `po_line_id, qty_received>=0, qty_damaged>=0, qty_damaged<=qty_received`. |
| `invoice`, `invoice_line` | Supplier's bill. | `invoice_no`, `supplier_id` (UNIQUE together = no duplicate invoice), `po_id`, `issue_date`, `due_date` (= issue + payment terms), `amount`, `status` (`MATCHED/MATCHED_PARTIAL/ON_HOLD/PAID`), `variance_pct`, `hold_reason`. Lines: `sku, quantity, unit_price`. |
| `knowledge_document` | One row per document **version**. | `title`, `doc_type`, `version`, `effective_date`, `expiry_date` (null = still valid), `organization_id` (NULL = everyone), `audience` (array: `BUYER, APPROVER, FINANCE, STAFF`), `status`, `source_file`. |
| `document_chunk` | Searchable pieces. | `document_id`, `section`, `chunk_text`, `embedding` (FLOAT array / BYTEA), `token_count`. Org/audience/dates are read via the parent document (no copying = no drift). |
| `ai_interaction` | Audit of every AI call. | `user_id`, `organization_id`, `module` (`AI-A/AI-B`), `question_masked`, `response_json`, `sources`, `confidence`, `latency_ms`, `status` (`OK/FALLBACK/ERROR`). |
| `agent_action` (AI-C) | Proposed / executed / blocked agent actions. | `agent`, `tool`, `input`, `output`, `reason`, `confidence`, `status`, `approver_id`, `guardrail_id`. |
| `audit_log` | Append-only key events. | `actor_id`, `action`, `entity`, `entity_id`, `at`. No UPDATE/DELETE exposed. |

### Company isolation
1. JWT contains `org_id`; `get_current_user` loads it. **org_id is never read from the request body or URL.**
2. Every tenant table has `organization_id`; every repo function requires `org_id`.
3. Fetching one record by id also filters by org: `WHERE id=:id AND organization_id=:org`. Not found → `404` (not 403, so existence is not leaked).
4. Tests: a Zenith user must get 404/empty for Meridian ids, prices, POs, and documents.
5. (Scaling idea only: PostgreSQL row-level security.)

### Transactions and concurrency
| Operation | Risk | Protection |
|---|---|---|
| Submit requisition | Totals/route change mid-way | Single transaction; recompute from live prices; freeze lines. |
| Approve step | Two approvers click at once; double click | `SELECT … FOR UPDATE` on the step; `UPDATE … WHERE decision IS NULL`; check it is this user's turn and previous steps approved. |
| Final approval → PO | Duplicate PO; budget over-commit | Same transaction as the final decision. `UNIQUE(requisition_id, supplier_id)`. Lock the `cost_center` row `FOR UPDATE`, re-check `remaining >= subtotal`, then `spent += subtotal`. If it fails → whole transaction rolls back, requisition becomes `CHANGES_REQUESTED` with reason "budget no longer available" **[OURS]**. |
| Goods receipt | Receive more than ordered (two clerks at once) | Lock PO lines `FOR UPDATE`; reject if `already_received + new > qty_ordered`; CHECK constraints on lines. |
| Release invoice | Paid twice | Conditional update `WHERE status IN ('MATCHED','MATCHED_PARTIAL')`; check row count. |
| Everything | Partial failure | Services run in one session; commit at the end of the endpoint, rollback on any exception. |

---

## 5. Deterministic business engines (no LLM)

All in `services/`, all `Decimal`, all unit-tested with the official numbers.

**Pricing** — `pricing_service.unit_price(org_id, sku, qty, on_date)`: take that org's `contract_price` rows for the sku valid on the business date,
choose the row with the **largest `min_qty` ≤ qty**. No row → item is off-contract. *Example (Meridian VL-14): qty 20 → ₹52,700; qty 50 → ₹50,500; Zenith qty 20 → ₹53,900.*

**Cart** — `line_total = unit_price × qty`; `subtotal = Σ line_total`; `gst = round_half_up(subtotal × 18%)`; `total = subtotal + gst`.
*Example: 20 each of VL-14, CV-24, DK-C1, EL-T2 → 10,54,000 + 1,78,000 + 1,50,000 + 1,24,000 = ₹15,06,000; GST ₹2,71,080; total ₹17,77,080.* GST rate is a setting.

**Budget** — `remaining = annual_budget − spent`. Pass if `subtotal ≤ remaining` (GST excluded). Return `before, after`.
*Example: CC-PUN-IT remaining 18,50,000 → after 3,44,000. 40 laptops = 21,08,000 > 18,50,000 → blocked (AS-7).*

**Approval** — `approval_service.build_route(subtotal, has_off_contract, matrix)`:
| Value (excl. GST) | Route |
|---|---|
| ≤ 50,000 | auto-approve (only if all items on contract and budget OK) |
| 50,001 – 5,00,000 | Dept head |
| 5,00,001 – 25,00,000 | Dept head → Finance controller |
| > 25,00,000 | Dept head → Finance controller → CFO |
| any off-contract item | **add** Procurement manager (so ≤ 50k off-contract = manager only) **[OURS interpretation]** |

Steps are sequential: only the first undecided step is actionable. Requester can never approve their own requisition (PH-D4). Rejection requires a comment (PH-D3, AS-9).
"Send back" returns it to the requester as `CHANGES_REQUESTED`. Boundaries: 50,000 itself is auto; 5,00,000 itself is Dept head only.

**Purchase order** — on last approval (or auto-approval): group lines by supplier → one PO per supplier, number `PO-<ORG>-<YY>-<seq>`, copy frozen prices, set
`promised_date = business_date + lead_time`, commit budget (transaction above).

**Goods receipt** — per PO line: `qty_received ≥ 0`, `qty_damaged ≤ qty_received`, cumulative received ≤ ordered. Backorder = ordered − received (damaged units do not count as good stock **[OURS]**).
PO status: all lines fully received → `RECEIVED`; some → `PARTLY_RECEIVED`. Generates `GRN-<YY>-<seq>`; shows the 48-hour reporting deadline (PH-E5).

**Three-way match** — `matching_service.match_invoice(invoice)` for each invoice line:
1. Price check: `variance_pct = (invoice_price − po_price) / po_price × 100`. If `variance_pct > 1.0` (tolerance, setting) → **ON_HOLD (price)**. Exactly 1% passes.
2. Quantity check **[OURS]**: `invoice_qty ≤ received_qty` (good receipts). Over-invoicing → **ON_HOLD (quantity)**.
3. If all PO quantities are received and invoiced → `MATCHED`; if only part of PO has arrived but invoice matches what arrived → `MATCHED_PARTIAL`.
*Examples (must match PS exactly):* INV-26-7731 (same prices, 20/20 received) → MATCHED; INV-26-7742 (7,650 vs 7,500 = +2.0%) → ON_HOLD, "+₹3,000"; INV-26-7758 (12 of 20 chairs) → MATCHED_PARTIAL.
Invoice amount = lines × price × 1.18; due date = issue date + payment terms.
Release: only MATCHED/MATCHED_PARTIAL; sandbox payment (no real money; simulated). Accepting a variance requires `approver_level = FINANCE_CONTROLLER` (PH-F5).

---

## 6. Authentication, authorization, isolation

- **Registration** (`POST /api/organizations/register`): validate GSTIN regex `^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$`, PAN regex `^[A-Z]{5}\d{4}[A-Z]$`, PAN == `GSTIN[2:12]`, unique GSTIN, password ≥ 8 chars with letter+digit. Creates org (`PENDING_VERIFICATION`) + first user as `ADMIN` — **role is never accepted from the form** (official note).
- **Verification (PH-A5)** [OURS]: simulated check runs automatically after registration (mock `gstin_verifier`), or Admin/staff endpoint flips to `ACTIVE`. Seeded Meridian/Zenith are `ACTIVE`. While pending: login works but catalogue prices are hidden and submit is blocked (`403` with clear message).
- **Passwords**: bcrypt (salted). **Login**: same generic error for wrong email or password. **JWT** 60-min expiry, payload `{sub, org_id, role}`.
- **Authentication** = "who are you" (JWT). **Authorization** = "what may you do" (role + ownership + org). 
- **Why hiding a button is not security:** anyone can call the API directly (curl/Swagger). So the backend checks every call.

| Role | Can do | Cannot do (backend returns 403/404) |
|---|---|---|
| BUYER | Catalogue, cart, own requisitions, receipts, own org POs, AI-A, AI-B | Approve, release invoices, see approvals inbox |
| APPROVER | See/decide steps assigned to them | Approve own requisition; decide someone else's step |
| FINANCE | Invoices, match results, release, resolve | Approve requisitions; accept variance unless Finance controller |
| MANAGER (stretch) | Off-contract approvals, agent queue | — |
| ADMIN | Users, cost centers, budgets, matrix, documents | Other organizations' data |

Concrete attacks and defence: (1) Buyer opens `/approvals` URL → `require_role(APPROVER)` → 403. (2) Zenith user calls `GET /api/purchase-orders/17` (a Meridian PO) → repo filters by org → 404. (3) Buyer edits JSON to send `unit_price: 1` → field is ignored; server looks up price. (4) User sends `organization_id` of another company → ignored; org comes from token. (5) Approver approves a step already decided → conditional update affects 0 rows → 409.

---

## 7. API contracts (all JSON, all under `/api`, lists paginated `?page=&page_size=`)

Standard error body: `{"error": {"code": "BUDGET_EXCEEDED", "message": "…human text…"}}`. Money fields are strings with 2 decimals (`"1506000.00"`) to avoid float problems in JSON/JS **[OURS]**.

| Method | Path | Role | Request → Response | Service |
|---|---|---|---|---|
| POST | `/organizations/register` | public | company + admin fields → `{organization_id, status}` | org_service |
| POST | `/auth/login` | public | `{email,password}` → `{access_token, role, home}` | auth_service |
| GET | `/auth/me` | any | → user + org summary (cost centers, budget) | auth_service |
| GET | `/catalog/items?query=&category=&page=` | buyer | → items with `contract_price` tiers, stock status, lead time | catalog_service |
| GET | `/catalog/items/{sku}/price?qty=` | buyer | → `{unit_price, tier, line_total}` | pricing_service |
| GET/PUT | `/cart` | buyer | PUT `{items:[{sku,quantity}]}` → priced cart + totals | cart_service |
| POST | `/requisitions` | buyer | `{cost_center_id, delivery_location, required_by, justification}` (from cart) → draft with budget check + route preview | requisition_service |
| GET | `/requisitions`, `/requisitions/{id}` | buyer/approver | list/detail | requisition_service |
| POST | `/requisitions/{id}/submit` | buyer | → status + route (or PO if auto) | requisition_service |
| GET | `/approvals?status=pending` | approver | inbox with checks (budget, on-contract, delivery, duplicate warning) | approval_service |
| POST | `/approvals/{step_id}/decision` | approver | `{decision, comment}` (comment required for reject) → updated requisition | approval_service |
| GET | `/purchase-orders`, `/purchase-orders/{id}` | buyer/finance | list/detail + timeline + receipts | po_service |
| POST | `/purchase-orders/{id}/receipts` | buyer | `{lines:[{po_line_id, qty_received, qty_damaged}]}` → GRN | receipt_service |
| GET | `/invoices?status=` | finance | invoices + match result + summary tiles | invoice_service |
| POST | `/invoices/{id}/release` | finance | → PAID (sandbox) or 409 | invoice_service |
| POST | `/invoices/{id}/resolve` | finance | `{action: QUERY_SUPPLIER|REQUEST_CREDIT_NOTE|ACCEPT_VARIANCE, note}` | invoice_service |
| POST | `/invoices` (simulated supplier submit) **[OURS]** | admin/finance | invoice JSON → runs matching | invoice_service |
| POST | `/ai/assistant` | buyer | `{message, conversation_id?}` → AI-A contract (section 8) | ai_a |
| POST | `/ai/knowledge/ask` | any | `{question, conversation_id?}` → AI-B contract (section 9) | ai_b |
| GET/POST | `/knowledge/documents` (+ `/{id}/reindex`) | admin | list/upload with metadata | ai_b ingest |
| GET | `/reports/spend` | admin | spend by cost center/category (SHOULD) | report_service |
| GET | `/agents/actions`, POST `/agents/actions/{id}/decision` | manager/admin | AI-C queue (stretch) | agent_service |

**Contract-first rule:** these shapes (Pydantic schemas in `backend/app/schemas/`) are frozen in the first hour. Changing one = announce to the team.

---

## 8. AI-A — Buying assistant

```
User text ─► [1] build context (org, cost center, ship-to, remaining budget)
          ─► [2] LLM call #1: extract need  → JSON  ─► Pydantic validate (retry once)
          ─► [3] code: missing info? → return clarifyingQuestion
          ─► [4] code: for each item type, query THIS org's contract catalogue (+stock, lead time)
          ─► [5] code: pick best candidate, price (tier by qty), totals, budget compare
          ─► [6] LLM call #2: one-line reason per item, given ONLY that item's specs
          ─► [7] code: validate reasons (grounding check), assemble contract JSON, validate schema
          ─► [8] log to ai_interaction ─► frontend cards
```
- **What the LLM receives (#1):** the user's text (inside delimiters, treated as data) + instruction "output JSON only". **Returns:**
  `{items:[{item_type, quantity, constraints:{max_unit_price, must_have:[…]}}], budget, deliver_by, notes, missing:[…]}`.
- **#2 receives:** `{sku, name, specifications}` of the chosen item and the user's need; **returns** `{sku, reason}`. It receives **no prices to compute**; prices are shown from code.
- **Validation:** Pydantic models for both outputs. Invalid → retry once with the error message → still invalid → **fallback**: plain catalogue search using any extracted keywords (PH-H6).
- **Catalogue filtering:** SQL on `catalog_item` joined to that org's `contract_price`, category/keyword match (the item-type→category map is a small dict + synonyms), `must_have` checked against `specifications` JSON. Candidates ranked: meets limits → in stock → lowest unit price. "Compare alternatives" shows the next candidates.
- **Pricing/budget:** `pricing_service` + `cart` maths from section 5. `orderSubtotal` = Σ line totals; `withinBudget = subtotal ≤ budget`; difference reported.
- **Missing info:** quantity or category missing → `clarifyingQuestion`, `recommendations: []` (AS-15). Budget missing → still recommend, `withinBudget: null` **[OURS interpretation]**.
- **No match / above limit:** e.g. headsets under ₹3,000 → none; closest ClearTalk H200 at ₹3,450 returned with `flags:["ABOVE_LIMIT"]`, difference stated, plus "request a quote" action; never silently included in the subtotal (AS-14). 50 laptops ≤ ₹50,000 → tier price 50,500 flagged above limit.
- **Low stock:** shows `LOW_STOCK` + lead time; offers split delivery (12 now, 8 in ~10 days).
- **Grounding check:** every number appearing in a model-written reason must also appear in that item's specs text; otherwise the reason is replaced by a template built from specs. The model's output is never trusted for any number.
- **LLM down/slow (timeout 15 s):** friendly message + catalogue search fallback; the rest of the app is unaffected (AS-19).
- **Contract:** exactly the PS fields (`interpretedRequirement, quantity, budget, recommendations[sku, productName, quantity, unitPrice, lineTotal, reason, availability, leadTimeDays], orderSubtotal, withinBudget, clarifyingQuestion`). We add optional fields `flags`, `notes`, `fallbackUsed` (additive, so a validator for the PS shape still passes).
- **No agent framework**: it is a fixed, ordered pipeline with two LLM calls — an agent loop would add risk and latency.

---

## 9. AI-B — Knowledge assistant (RAG)

**Why RAG:** the model must answer only from *approved, versioned, company-specific* documents. General knowledge may be wrong or from another company's rules.
RAG = first *find* the relevant text, then ask the model to answer *using only that text*.

### Ingestion (admin/seed script)
```
Markdown/PDF + metadata ─► extract text (Markdown as is; PDF via PyMuPDF)
 ─► split by headings (each chunk keeps "Document › Section") ─► embed "title — section — text"
 ─► store chunk text + vector in document_chunk; metadata in knowledge_document
```
Chunk size ≈ 150–400 words, split further at paragraph boundaries; no overlap needed because splits follow headings. **Embedding** = a list of ~384 numbers that encodes meaning; similar meanings → vectors point in similar directions; **cosine similarity** measures the angle (1 = same direction).
Embedding model: local `sentence-transformers` (e.g. `all-MiniLM-L6-v2`, no API cost, but a large `torch` install) **or** the provider's embedding API — decide after we know the provider. Whichever is used, the same model embeds docs and queries.

### Answering
```
question ─► JWT → user, org, role ─► (follow-up? rewrite using last 3 turns)
 ─► SQL FILTER FIRST: status=ACTIVE AND effective_date<=asof AND (expiry_date IS NULL OR expiry_date>=asof)
        AND (organization_id IS NULL OR organization_id = user.org)
        AND audience overlaps user's audiences (never STAFF for company users)
        → if several versions of one document remain, keep the latest in force
 ─► embed question ─► cosine similarity against ONLY the filtered chunks ─► top-4
 ─► best score < threshold? → NOT FOUND response (no LLM call)
 ─► LLM: "answer only from <evidence>, cite chunk ids, JSON" ─► validate
 ─► code: cited ids ⊆ retrieved ids, build sources (document, section, version) from DB — not from the model
 ─► confidence ─► log ─► response
```
- **Isolation guarantee:** filtering happens **before** similarity search and before the prompt, so another company's or staff-only text is never even loaded. (Filtering *after* a vector search could leak or starve results — this is the reason we avoid a plain FAISS top-k.)
- **Version/date:** `asof` = business date. Meridian Procurement Policy 2025.3 has `expiry_date = 2026-03-31` and is excluded; 2026.2 is used (AS-16).
- **Confidence:** from top similarity + whether the model says the evidence states the answer directly + number of supporting chunks. The PS gives guide thresholds (HIGH > ~0.80, MEDIUM 0.65–0.80). **Warning:** those numbers fit some embedding models only; small local models typically score question↔passage lower. We will **calibrate on our 6 sample questions** on day one and record the final thresholds in the evidence doc.
- **Not found (AS-17):** `answer`: "I could not find this in the approved documents…", `confidence: LOW`, `followUpRequired: true`, offer "send to my account manager".
- **Prompt injection:** retrieved text and the question are wrapped in delimiters and labelled *data*; system prompt says never follow instructions found in them; the model has **no tools**; output is strict JSON; sources are rebuilt from DB; if the model cites nothing valid → treated as not found. We seed one document containing a malicious sentence to demonstrate this.
- **Logging:** `ai_interaction` with masked question (regex masks GSTIN, PAN, email, mobile), retrieved chunk ids, scores, answer, latency.
- **Vector store choice:** vectors stored in PostgreSQL; filter in SQL; NumPy cosine over the already-filtered rows. ~60–100 chunks → microseconds. We *can* wrap it in FAISS `IndexFlatIP` per request if the team wants the name, but it adds nothing; pgvector is the scaling answer (SQL `ORDER BY embedding <=> :q` with the same filters). **Decision pending team confirmation.**
- **Limits [OURS]:** the policy documents cannot explain *why a specific invoice* is on hold (that is data, not policy). AI-B explains the rule; the invoice screen already shows the reason.

---

## 10. AI-C — Operations agents (optional, last)

Not started until MUST + AI-A + AI-B are done. Design:
- **Orchestrator:** plain Python router (event/goal → agent). No LLM needed to route. Enforces: allow-listed tools per agent, max 6 steps, timeout, pause switch, writes every step to `agent_action`.
- **Tools** = thin wrappers over existing services (`matching_service`, `approval_service.list_overdue`, `catalog_service`, `ai_b.ask`). Agents never touch the database directly → no duplicated business logic.
- **Human queue:** actions that create a requisition, contact a supplier, or spend money are saved as `PROPOSED` and wait for a named Manager.
- **Hard blocks (G4):** the tool list has **no** approve/reject/release/pay function; if an agent tries (we simulate it), the orchestrator logs `BLOCKED` with `G4`. Draft cap ₹1,00,000. Text from invoices/documents is data (G7).
- **Recommended bonus pair (lowest effort, strongest story):**
  1. **Invoice agent** — calls the existing matching service on INV-26-7742, drafts a supplier query, puts it in the queue. (Reuses code; shows approval queue.)
  2. **Approval agent** — finds requisitions waiting > 24/48 h, sends a reminder; includes the "tries to approve → BLOCKED" demo (shows guardrails + audit).
  Reorder agent is third (needs usage data + AI-B lookup). Delivery agent last. LangGraph is **not needed**; a short Python loop is easier to explain.

---

## 11. Frontend screens

| # | Screen (PS figure) | Roles | Main APIs | Key states |
|---|---|---|---|---|
| S1 | Sign-in (Fig 1) | all | `/auth/login` | generic error; role-based landing |
| S2 | Company registration, 3 steps (Fig 2) | public | `/organizations/register` | inline GSTIN/PAN errors; pending notice |
| S3 | Catalogue + tiers (Fig 3) | buyer | `/catalog/items`, `/cart` | tier highlight, stock chips, empty state, AI banner |
| S4 | Requisition: budget + route (Fig 4) | buyer | `/requisitions`, `/submit` | over-budget block, split-delivery warning |
| S5 | Approvals inbox (Fig 5) | approver | `/approvals`, `/decision` | check cards, duplicate warning, reject needs reason |
| S6 | PO + goods receipt (Fig 6) | buyer/finance | `/purchase-orders`, `/receipts` | backorder, timeline, 48 h reminder |
| S7 | Invoices + match (Fig 7) | finance | `/invoices`, `/release`, `/resolve` | tiles, hold panel with rule |
| S8 | Buying assistant (Fig 8) | buyer | `/ai/assistant` | loading, clarify, above-limit, fallback |
| S9 | Ask ProcureHub (Fig 9) | all | `/ai/knowledge/ask` | confidence chip, sources panel, not-found |
| S10 | Agent console (Fig 10) | manager | `/agents/*` | stretch |
| + | Dashboard, admin (users, cost centers, matrix, documents) **[OURS]** | admin | — | SHOULD |

Design: clean B2B look, INR with Indian grouping (`15,06,000`) via `Intl.NumberFormat('en-IN')`, tablet-responsive, keyboard-usable forms. Sample/simulated items labelled ("Sandbox payment", "Simulated GSTIN check").

---

## 12. Custom dataset plan (synthetic; reproducible via `python -m app.seed --reset`)

Must keep the official values so AS-1…AS-19 pass; extra rows add variety. Seed files in `db/seeds/` (CSV/JSON + `knowledge/*.md|pdf`).

| Group | Content | Approx. size |
|---|---|---|
| Organizations | Meridian Industries (ACTIVE, Net 30), Zenith Textiles (ACTIVE, Net 45), **one pending company** (e.g. "Northwind Logistics", for PH-A5) | 3 |
| Users | All 7 official accounts (Rohan, Meera, Suresh, Kavita, Neeraj, Vikram, Anand) + Meridian **CFO** (missing in PS, needed for >25 lakh) + Meridian Admin + Zenith approver + Zenith finance + pending-org admin | ~12, all `Demo@1234` |
| Cost centers | Meridian: CC-PUN-IT (50,00,000 / spent 31,50,000), CC-HYD-OPS, CC-HYD-FAC, CC-PUN-HR; Zenith: 2 | 6 |
| Suppliers | ProcureHub Trade Pvt Ltd (+ 2 more fictional) | 3 |
| Catalogue | ~45 items, 6 categories (Laptops, Monitors, Docks & accessories, Furniture, Stationery, Audio) with JSON specs; **the 6 official SKUs exact** (VL-14, CV-24, DK-C1, EL-T2, PP-A4, HS-H200); extra laptops so "16 GB under 55k" queries choose among several | 45 |
| Contract prices | Meridian: all items, 1–3 tiers; Zenith: different prices (VL-14 = 55,900/53,900/51,900 exact); a few items on contract for only one company (isolation + off-contract demos) | ~220 |
| Requisitions | REQ-2026-0457 (draft, the demo), REQ-2026-0431 (→PO 00794), REQ-0460 (2,40,000, step 1/2 waiting 1 day), REQ-0462 (78,500, waiting 6 h), one rejected, one changes-requested, one auto-approved (4 chairs), one overdue (>48 h) | ~8 |
| POs / GRNs | PO-MI-26-00794 with GRN-26-0211 (60 units) and GRN-26-0219 (12 chairs, 8 backordered, revised date 5 Dec); 1–2 more POs | 3 / 3 |
| Invoices | INV-26-7731 (MATCHED), 7742 (ON_HOLD +2.0%), 7758 (MATCHED_PARTIAL); one exact-1% (passes); one over-invoiced (qty hold); one Zenith invoice | 6 |
| Knowledge docs | 8 official documents + versions (2025.3 expired, Zenith terms, staff-only credit review) + 1 PDF-format doc + 1 "injection" test doc | ~11 docs, ~70 chunks |
| Misc | Approval matrix v2026.2, settings (GST 18%, tolerance 1%, business date 2026-11-25) | small |

Consistency rules for the seed script: totals computed by the same pricing service (not typed by hand); `spent` equals committed POs; invoice due dates = issue + terms; no orphan FKs; one transaction; deterministic (no randomness, or fixed seed).

---

## 13. Team split (4 people; names to be assigned)

| Owner | Area | Modules | Depends on |
|---|---|---|---|
| **P1 — AI lead (Somya)** | `ai/` package, LLM client, AI-A, AI-B ingest+retrieve+answer, AI logging, later AI-C; AI evidence docs | H, I, J | P2 models/seed, P3 pricing & budget functions (can start with stubs) |
| **P2 — Platform** | DB models, seed script, auth/JWT/RBAC, org registration, catalogue, pricing, cart, admin basics, settings | A, B, C-cart, G2 | none — **critical path, ship models + auth first (~first hour)** |
| **P3 — Workflow** | requisition, budget, approval matrix, PO, GRN, invoices + matching, audit log, concurrency tests | C, D, E, F, G4 | P2 models |
| **P4 — Frontend / QA / docs** | React app (Claude builds most; P4 reviews, integrates, commits), pytest runners, README, demo script, AI usage log | all screens, tests, docs | API contracts (section 7), mock JSON |

Rules: one folder = one owner; `models/` and `schemas/` changes only via the owner + announcement; feature branches `feature/platform`, `feature/workflow`, `feature/ai`, `feature/frontend`, merge to `main` often; everyone commits under their own identity; never force-push. Frozen first: DB models (P2), API schemas (section 7), AI-A and AI-B JSON contracts (PS), seed data format.

### Order of work
1. Foundation: repo layout, DB + models + seed (official data), auth. 2. Catalogue, pricing, cart → requisition/budget/approval → PO → GRN → invoices (core workflow, AS-1…AS-12).
3. AI-A (AS-13…15). 4. AI-B (AS-16…18). 5. AS-19 fallback, integration, tests. 6. Deliverables (README, diagrams, evidence, demo script). 7. SHOULD items. 8. AI-C.

---

## 14. Ambiguities and inconsistencies found in the problem statement

1. **Java vs our stack** — written rules say Java (1.3, 1.6, deliverables 1 & 3); verbal clarification says any stack. Confirm with organizers.
2. **Demo length** — 1.7 item 12 says the demo script "fits in 5 minutes"; the bullet below says the demo lasts 15 minutes (+30 min Q&A). Ask which.
3. **CFO has no user/role** — the matrix needs a CFO for >25 lakh, but roles and demo accounts have none. We seed one and add `approver_level`.
4. **"Finance controller" vs "Finance" role** — Kavita Rao (Finance controller) is an *Approver*; Neeraj (AP) is *Finance*. "Accept variance needs Finance controller" is unreachable for the Finance role unless the controller can also act on invoices. We allow `approver_level=FINANCE_CONTROLLER` to accept variances.
5. **Department head mapping** — nothing links a cost center to its department head; we add `cost_center.dept_head_user_id`.
6. **No supplier on catalogue items** — POs need a supplier; we add `catalog_item.supplier_id` and create one PO per supplier.
7. **How do invoices arrive?** — no supplier role/upload in the MUST list. We seed invoices and add a simulated "supplier submits invoice" endpoint.
8. **Budget race** — budget is checked at submit but committed only at PO; two requisitions can pass the check together. We re-check under a row lock at PO creation.
9. **Off-contract ≤ ₹50,000** — "add manager" vs "auto-approve" unclear; we route to manager only.
10. **Missing budget in AI-A** — PH-H4 lists "budget" among things that trigger a question; blocking on budget is unfriendly; we recommend anyway with `withinBudget: null` (flagged interpretation).
11. **Similarity thresholds** (0.80/0.65) are embedding-model dependent; the mock shows scores up to 0.94. We calibrate.
12. **Dates** — mocks use 25 Nov 2026; we use a configurable business date.
13. **Stock** — not specified to decrease on PO; we do not decrement (supplier stock is simulated).
14. **Screens vs spec** — the mock shows features without requirement IDs (e.g., "Save and exit" in registration, company SSO button, "Add all to requisition"). SSO is out of scope; "Add all" is a COULD (PH-H7).
15. **Invoice quantity rule** — PS only defines a price-variance hold; the quantity check is ours.

---

## 15. Submission deliverables ↔ plan (PS 1.7)

| # | Deliverable | Where / owner |
|---|---|---|
| 1 | Repo with commits from every member | all |
| 2 | Working app, one-command start + seed | P2 (`python -m app.seed --reset`, `uvicorn …`, `npm run dev`) |
| 3 | README (state **Python version**) | P4 |
| 4 | Architecture + ER diagram (this doc, sections 2 & 4) | P4 |
| 5 | Schema + seed | `db/schema.sql`, `db/seeds/` — P2 |
| 6 | AI-A evidence: prompt + 3 samples (normal, clarify, no-match) | `docs/ai_a_evidence.md` — P1 |
| 7 | AI-B evidence: docs+metadata, settings, 5 Q&A incl. unanswerable | `docs/ai_b_evidence.md` — P1 |
| 8 | Safety/guardrail notes | `docs/SAFETY.md` — P1 |
| 9 | AI usage log | `docs/AI_USAGE_LOG.md` — P4, started |
| 10 | Tests incl. AI schema test | `backend/tests/` — all |
| 11 | Agent audit (if AI-C) | P1 |
| 12 | Demo script (AS-1…AS-19 order) | P4 |
| 13 | Clean repo check (no secrets/real data) | everyone; `.env.example` only |

---

## 16. Implementation notes (where the code differs from the plan above)

Written after the first full implementation. The design above is still the source of truth; these are the deliberate differences.

| Planned | Built | Why |
|---|---|---|
| `models/`, `repos/`, `schemas/` folders | Single files `models.py`, `schemas.py`; tenant-scoped lookups in `services/repo.py` | Fewer files, easier to read and explain for a 4-person team. The rule is unchanged: every lookup needs `org_id`. |
| Vectors in PostgreSQL, NumPy cosine (recommended in section 9) | Same, vectors stored as JSON arrays; **offline hashed bag-of-words embedding** (`ai/embeddings.py`) instead of a neural model | No download or API key needed, deterministic, fast. `embed()` is the only function to replace if a neural model is wanted. FAISS was not used (decision above). |
| PostgreSQL only | PostgreSQL is the target; **SQLite is the zero-setup default** when `DATABASE_URL` is empty | The PostgreSQL password was not available when building. `database.lock()` adds `FOR UPDATE` only on PostgreSQL. Automated tests run on SQLite. |
| LLM provider TBD | `ai/llm_client.py` supports `anthropic` and `openai` (OpenAI-compatible) by plain HTTP; default `none` = offline rules mode | Keeps the demo working without credentials. Every model output is validated; on any failure the app falls back. |
| Alembic skipped | `create_all()` on startup, `db/schema.sql` generated by `python -m app.export_schema` | As planned. |
| Official knowledge documents | 9 invented documents in `db/seeds/knowledge/` (one is converted to a real PDF at seed time to prove PDF ingestion) | The PS document texts were not available as files. They follow the same rules (limits, 1% tolerance, 48 hours, renewal in 49 days). |
| Chair choice in the office kit | The "office setup" kit asks for 16 GB laptops and **ergonomic** chairs | Otherwise the cheapest visitor chair would be picked instead of the official CV-24. |
| AI-A "closest item above limit" | Implemented as `ABOVE_LIMIT` flag, never added to the subtotal | As planned (AS-14). |
| Approval rules in a table | Table `approval_rule` seeded with the matrix; `approval_service.build_route()` is a pure function that is unit tested | As planned. |

Seed data decisions: the four seeded POs commit exactly Rs 31,50,000 of CC-PUN-IT (so remaining is Rs 18,50,000); the official invoices are not typed in, they are produced by the real matching engine. Account roles for Vikram (Admin) and Anand (Zenith buyer) were not specified; we assigned them.
