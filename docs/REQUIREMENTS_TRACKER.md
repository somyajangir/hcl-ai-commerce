# ProcureHub — Requirement Tracker (modules A–J)

IDs, priorities and wording come from the official PDF. "Plain English" is our explanation. Owners: P1 AI, P2 Platform, P3 Workflow, P4 Frontend/QA/docs (see DESIGN.md §13).
Screens: S1 Sign-in, S2 Registration, S3 Catalogue, S4 Requisition, S5 Approvals, S6 PO/GRN, S7 Invoices, S8 Buying assistant, S9 Ask ProcureHub, S10 Agent console, ADM Admin pages [ours].
AS-n = official acceptance scenario n (PS section 2.11). Status: ☐ not started.

Counts check against the PS: MUST 28, SHOULD 19, COULD 19 = 66.

---

## Module A — Company account and user management
**Purpose:** let a company join, prove who it is, and let its people sign in safely. **Roles:** Admin (registers), all (sign in). **In:** company + first-user form. **Out:** an organization (pending), an Admin user, a login token.
**Connects:** everything else needs a signed-in user with an org. **Example:** Meridian registers with GSTIN `36ABCDE1234F1Z5`; PAN `ABCDE1234F` must equal GSTIN characters 3–12. **Failures:** 14-char GSTIN, PAN mismatch, duplicate GSTIN, weak password → inline errors, nothing saved.

| ID | Plain English | Pri | Owner | Backend | Screen | Test | Status |
|---|---|---|---|---|---|---|---|
| PH-A1 | Registration form with format validation (GSTIN 15, PAN 10, password strength) | MUST | P2 | org_service, schemas | S2 | AS-1, AS-2 | ☐ |
| PH-A2 | PAN must match GSTIN chars 3–12; duplicate GSTIN rejected | MUST | P2 | org_service | S2 | AS-1, AS-2 | ☐ |
| PH-A3 | Login by email+password; generic error; role-based landing page | MUST | P2 | auth_service | S1 | AS-3 | ☐ |
| PH-A4 | Hashed passwords, expiring sessions, every query scoped to company | MUST | P2 | auth, repos, deps | all | AS-3, AS-4 | ☐ |
| PH-A5 | New company stays Pending until simulated GSTIN check; no prices/submit meanwhile | SHOULD | P2 | org_service, gstin_verifier(mock) | S2, S3 | AS-1 | ☐ |
| PH-A6 | Admin invites users, assigns roles & cost centers, deactivates | SHOULD | P2 | user_service | ADM | manual | ☐ |
| PH-A7 | Simulated OTP + forgot password | COULD | P2 | auth_service | S1 | — | ☐ |

## Module B — Catalogue and contract pricing
**Purpose:** show each company *its own negotiated* price, cheaper as quantity grows. **Roles:** Buyer. **In:** search text, category, quantity. **Out:** items with tier prices, stock chip, lead time.
**Connects:** feeds cart (C) and AI-A (H). **Example:** VL-14 laptop: Meridian pays ₹52,700 for 20 units, ₹50,500 for 50+; Zenith pays ₹53,900 / ₹51,900. **Failures:** SKU not on this company's contract → not shown (off-contract); pending company → prices hidden.

| ID | Plain English | Pri | Owner | Backend | Screen | Test | Status |
|---|---|---|---|---|---|---|---|
| PH-B1 | Catalogue with search + category filter; SKU, specs, contract & list price, stock, lead time | MUST | P2 | catalog_service | S3 | AS-4 | ☐ |
| PH-B2 | Prices are per company; another company sees different prices | MUST | P2 | catalog_service, repos | S3 | AS-4 | ☐ |
| PH-B3 | Volume tiers per line quantity; cart shows applied tier | MUST | P2 | pricing_service | S3, S4 | AS-5 | ☐ |
| PH-B4 | Stock status In/Low(<20)/Out + expected delivery when low | SHOULD | P2 | catalog_service | S3 | manual | ☐ |
| PH-B5 | Product detail with spec table + datasheet download | SHOULD | P2/P4 | catalog_service | S3 | manual | ☐ |
| PH-B6 | Request quote for off-contract item (manager approval) | COULD | P3 | requisition_service | S3 | — | ☐ |
| PH-B7 | Admin uploads contract price CSV | COULD | P2 | price_import | ADM | — | ☐ |

## Module C — Requisition and cart
**Purpose:** turn "I need these things" into a formal, budget-checked request. **Roles:** Buyer. **In:** cart items, cost center, delivery place, date, justification. **Out:** a draft/submitted requisition with totals, budget check and approval route.
**Connects:** after B, before D. **Example:** REQ-2026-0457: subtotal ₹15,06,000, GST ₹2,71,080, total ₹17,77,080; budget left ₹3,44,000; route Dept head → Finance controller. **Failures:** over budget → cannot submit (AS-7).

| ID | Plain English | Pri | Owner | Backend | Screen | Test | Status |
|---|---|---|---|---|---|---|---|
| PH-C1 | Cart: change qty, remove; subtotal, GST 18% (config), total | MUST | P2 | cart_service | S3, S4 | AS-5 | ☐ |
| PH-C2 | Create requisition from cart (Draft → Submitted) | MUST | P3 | requisition_service | S4 | AS-6 | ☐ |
| PH-C3 | Budget check in code; show remaining before/after; block if exceeded | MUST | P3 | budget_service | S4 | AS-6, AS-7 | ☐ |
| PH-C4 | Show approval route before submit | MUST | P3 | approval_service.build_route | S4 | AS-6 | ☐ |
| PH-C5 | Split delivery when stock short; show both dates | SHOULD | P3 | requisition_service | S4 | manual | ☐ |
| PH-C6 | Duplicate-order warning (same items/qty/location recently) | SHOULD | P3 | requisition_service | S4, S5 | manual | ☐ |
| PH-C7 | Save as template / reorder from past PO | COULD | P3 | requisition_service | S4 | — | ☐ |

## Module D — Approval workflow
**Purpose:** the right people approve, in order, with a record. **Roles:** Approver, system. **In:** requisition + matrix. **Out:** decisions; final approval triggers PO.
**Connects:** after C; final approval → E. **Example:** ₹15.06 lakh → Suresh (Dept head) then Kavita (Finance controller); ₹26,400 on-contract → auto-approved (AS-10). **Failures:** reject without comment refused (AS-9); approver cannot approve own requisition; double-click → no double decision.

| ID | Plain English | Pri | Owner | Backend | Screen | Test | Status |
|---|---|---|---|---|---|---|---|
| PH-D1 | Approver inbox: requester, cost center, value, budget status, waiting time | MUST | P3 | approval_service | S5 | AS-8 | ☐ |
| PH-D2 | Route from configured matrix (auto, 1–2 approvers, extra above limit, manager if off-contract) | MUST | P3 | approval_service | S4, S5 | AS-6, AS-8, AS-10 | ☐ |
| PH-D3 | Approve / reject (reason required) / send back; store who, when, comment; notify requester | MUST | P3 | approval_service | S5 | AS-8, AS-9 | ☐ |
| PH-D4 | No self-approval; sequential approvals | SHOULD | P3 | approval_service | S5 | unit test | ☐ |
| PH-D5 | 24 h reminder, 48 h overdue flag | SHOULD | P3 | approval_service | S5 | unit test | ☐ |
| PH-D6 | Delegate approvals while away | COULD | P3 | approval_service | S5 | — | ☐ |

## Module E — Purchase order and delivery
**Purpose:** the formal order to the supplier and proof of what arrived. **Roles:** system, Buyer. **In:** approved requisition; delivery quantities. **Out:** PO, GRN, backorder.
**Connects:** after D; feeds F. **Example:** 20 chairs ordered, 12 arrive → PO "Partly received", 8 on backorder, GRN generated (AS-11). **Failures:** receiving more than ordered is refused; duplicate PO prevented.

| ID | Plain English | Pri | Owner | Backend | Screen | Test | Status |
|---|---|---|---|---|---|---|---|
| PH-E1 | On last approval create PO with unique number, supplier, lines, dates, terms; commit budget | MUST | P3 | po_service | S6 | AS-8, AS-10 | ☐ |
| PH-E2 | PO list/detail, status, timeline | MUST | P3 | po_service | S6 | AS-11 | ☐ |
| PH-E3 | Goods receipt per line (received/damaged), GRN no., update status, backorder | MUST | P3 | receipt_service | S6 | AS-11 | ☐ |
| PH-E4 | Backorder tracking: original vs revised date | SHOULD | P3 | po_service | S6 | manual | ☐ |
| PH-E5 | Report short/damaged within 48 h; show deadline | SHOULD | P3 | receipt_service | S6 | manual | ☐ |
| PH-E6 | Return/replacement request from a receipt line | COULD | P3 | receipt_service | S6 | — | ☐ |
| PH-E7 | PO as PDF | COULD | P3/P4 | po_service | S6 | — | ☐ |

## Module F — Invoices and payments
**Purpose:** pay only what was ordered **and** received. **Roles:** Finance. **In:** supplier invoice. **Out:** Matched / Matched-partial / On hold; release.
**Connects:** after E. **Example:** INV-26-7742 bills dock ₹7,650 vs PO ₹7,500 = +2.0% > 1% → On hold, cannot release (AS-12). **Failures:** release of held/paid invoice → 409.

| ID | Plain English | Pri | Owner | Backend | Screen | Test | Status |
|---|---|---|---|---|---|---|---|
| PH-F1 | Invoice list, status, due date from payment terms (Net 30) | MUST | P3 | invoice_service | S7 | AS-12 | ☐ |
| PH-F2 | Three-way match in code; price tolerance 1% | MUST | P3 | matching_service | S7 | AS-12 | ☐ |
| PH-F3 | Release matched invoice (sandbox); held cannot be released; show why | MUST | P3 | invoice_service | S7 | AS-12 | ☐ |
| PH-F4 | Summary tiles: open, ready, on hold, next due | SHOULD | P3 | invoice_service | S7 | AS-12 | ☐ |
| PH-F5 | Resolve hold: query supplier / credit note / accept variance (controller only) | SHOULD | P3 | invoice_service | S7 | manual | ☐ |
| PH-F6 | Credit notes reduce amount payable | COULD | P3 | invoice_service | S7 | — | ☐ |

## Module G — Reporting and administration
**Purpose:** see spend and manage settings. **Roles:** Admin. **In/Out:** reports, configuration screens.

| ID | Plain English | Pri | Owner | Backend | Screen | Test | Status |
|---|---|---|---|---|---|---|---|
| PH-G1 | Spend by cost center/category with budget used | SHOULD | P3 | report_service | ADM | manual | ☐ |
| PH-G2 | Admin screens for users, cost centers, budgets, approval matrix (config, not hard-coded) | SHOULD | P2 | admin routes | ADM | manual | ☐ |
| PH-G3 | Supplier on-time rate; CSV export | COULD | P3 | report_service | ADM | — | ☐ |
| PH-G4 | Audit log of key events | COULD | P3 | audit_service | ADM | — | ☐ |

## Module H — AI buying assistant (AI-A)
**Purpose:** plain language → real catalogue items with code-computed prices. **Roles:** Buyer. **In:** free text. **Out:** JSON contract (DESIGN §8). **Connects:** reads B (prices), C (budget).
**Example:** "20-seat Pune centre … ₹16 lakh before GST … by 16 Dec" → 4 items, subtotal ₹15,06,000, ₹94,000 under budget (AS-13). **Failures:** missing quantity → question (AS-15); no item under ₹3,000 headset → closest labelled above limit (AS-14); LLM down → catalogue search (AS-19).

| ID | Plain English | Pri | Owner | Backend | Screen | Test | Status |
|---|---|---|---|---|---|---|---|
| PH-H1 | Accept free text, return structured response per PS contract | MUST | P1 | ai/ai_a.py | S8 | AS-13 | ☐ |
| PH-H2 | Only this company's contract items; reasons cite real specs; never invent SKU/price/stock | MUST | P1 | ai_a + catalog_service | S8 | AS-13, AS-14 | ☐ |
| PH-H3 | Prices, totals, budget compare computed in code | MUST | P1/P2 | pricing_service | S8 | AS-13 | ☐ |
| PH-H4 | Ask clarifying question when info missing | SHOULD | P1 | ai_a | S8 | AS-15 | ☐ |
| PH-H5 | Nothing meets limit → say so, show closest labelled above limit / offer quote | SHOULD | P1 | ai_a | S8 | AS-14 | ☐ |
| PH-H6 | Validate JSON; retry once; fall back to catalogue search | SHOULD | P1 | ai_a | S8 | AS-19, schema test | ☐ |
| PH-H7 | "Add all to requisition" one click | COULD | P1/P4 | requisition_service | S8 | — | ☐ |

## Module I — Knowledge assistant, RAG (AI-B)
**Purpose:** answer policy questions only from approved documents, with sources. **Roles:** all. **In:** question. **Out:** answer, confidence, sources, follow-up flag.
**Connects:** reads knowledge tables; may later serve AI-C. **Example:** "Who approves ₹15 lakh?" → Dept head then Finance controller, HIGH, Policy v2026.2 (AS-16). **Failures:** "letter of credit?" not in docs → honest not-found (AS-17); other company's/staff-only docs never retrieved (AS-18).

| ID | Plain English | Pri | Owner | Backend | Screen | Test | Status |
|---|---|---|---|---|---|---|---|
| PH-I1 | Ingest Markdown/PDF with metadata (title, type, version, effective date, org, audience) | MUST | P1 | ai/ingest.py | ADM | AS-16 | ☐ |
| PH-I2 | Section-aware chunks, embeddings, stored with metadata | MUST | P1 | ai/ingest.py | — | unit test | ☐ |
| PH-I3 | Retrieve top chunks; answer only from evidence | MUST | P1 | ai/ai_b.py | S9 | AS-16 | ☐ |
| PH-I4 | Show source doc/section/version, confidence, follow-up flag | MUST | P1 | ai/ai_b.py | S9 | AS-16 | ☐ |
| PH-I5 | Not-covered → say so, offer account manager | MUST | P1 | ai/ai_b.py | S9 | AS-17 | ☐ |
| PH-I6 | Filters: organization, audience, doc type, effective date (version in force wins) | SHOULD | P1 | ai/retrieval.py | S9 | AS-16, AS-18 | ☐ |
| PH-I7 | Short conversation memory for follow-ups | SHOULD | P1 | ai/ai_b.py | S9 | manual | ☐ |
| PH-I8 | Admin list of documents/versions/index status, re-index | COULD | P1 | ai/ingest.py | ADM | — | ☐ |

## Module J — Procurement agents (AI-C, stretch)
**Purpose:** helpers that watch and *propose*; humans decide. **Do last.** Plan in DESIGN §10 (Invoice agent + Approval agent first).

| ID | Plain English | Pri | Owner | Backend | Screen | Test | Status |
|---|---|---|---|---|---|---|---|
| PH-J1 | Orchestrator routes events to agents with allow-listed tools | COULD | P1 | agents/orchestrator | S10 | AS-20 | ☐ |
| PH-J2 | Approval agent: remind, propose escalation; never approves | COULD | P1 | agents/approval_agent | S10 | AS-21 | ☐ |
| PH-J3 | Reorder agent: stock cover → draft requisition within cap | COULD | P1 | agents/reorder_agent | S10 | AS-20 | ☐ |
| PH-J4 | Invoice agent: run match, draft supplier query; never pays | COULD | P1 | agents/invoice_agent | S10 | manual | ☐ |
| PH-J5 | Delivery agent: late shipments, propose expedite | COULD | P1 | agents/delivery_agent | S10 | — | ☐ |
| PH-J6 | Approval queue for requisition/supplier/spend actions | COULD | P1/P3 | agent_service | S10 | AS-20 | ☐ |
| PH-J7 | Audit trail + guardrails (allow-list, ₹1,00,000 cap, 6 steps, pause) | COULD | P1 | agent_service | S10 | AS-21 | ☐ |

## Acceptance scenarios not tied to one requirement
AS-3 (role pages/403), AS-4 (tenant isolation), AS-19 (AI off → core still works) — cross-cutting; owned by P4 as end-to-end checks.
