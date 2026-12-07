# ProcureHub — Design Presentation (for evaluators)

Full detail lives in `DESIGN.md`. Requirement mapping: `REQUIREMENTS_TRACKER.md`. Likely questions: `EVALUATION_QA.md`.
Status: design only. Nothing below is claimed as built or tested yet.

---
## 1. Problem
Companies buy through email, spreadsheets and chat: duplicate orders, prices drifting from contracts, unchecked deliveries, invoices paid without a proper match.
**ProcureHub** controls the whole path: register → catalogue (own contract prices) → requisition → budget check → approvals → purchase order → goods receipt → invoice → three-way match → pay or hold. Two AI helpers: **AI-A** buying assistant, **AI-B** policy assistant (RAG). Optional **AI-C** agents.

## 2. Users
Buyer (requests) · Approver (Dept head / Finance controller / CFO) · Finance (invoices, payment) · Admin (company setup) · Procurement manager (off-contract, agent queue; stretch).

## 3. User journey (one example: 20-seat Pune centre, Meridian Industries)
1. Admin registers the company (GSTIN/PAN validated) → verified.
2. Buyer logs in.
3. Catalogue shows Meridian's own prices (VL-14 laptop ₹52,700 at qty 20).
4. Cart: 20 each of laptop, monitor, dock, chair = ₹15,06,000 + 18% GST ₹2,71,080 = ₹17,77,080.
5. Requisition: budget ₹18,50,000 left → ₹3,44,000 after.
6. Route: Dept head → Finance controller.
7. PO issued, budget committed.
8. 12 of 20 chairs arrive: GRN, 8 on backorder.
9. Invoices: 7731 matched; 7742 dock ₹7,650 vs ₹7,500 = +2.0% > 1% → on hold; 7758 matched, partial.

## 4. Architecture (modular monolith)
```
React + Vite + TS + Tailwind
   │ JSON/HTTP + JWT
Uvicorn ─► FastAPI
   Routers ─► Dependencies (db, current user/org, role check) ─► Pydantic validation
   ─► Services (all business rules) ─► Repositories (org-scoped queries) ─► PostgreSQL
   AI package: llm_client · AI-A · AI-B (ingest/retrieve/answer) · AI-C agents
   (AI modules reuse the same pricing / catalogue / budget / matching services)
```
Why a monolith: one team, one day, one database; clean layers allow splitting later.

## 5. Technology and why
| Choice | Why | Not chosen because |
|---|---|---|
| Python + FastAPI | Team strength (Python/GenAI); validation + API docs built in | Flask lacks validation; Django heavier; Java (written PS) — organizers allowed any stack verbally |
| PostgreSQL + SQLAlchemy | Relational data, transactions, constraints, row locks, exact NUMERIC money | MongoDB (no multi-table integrity), SQLite (weak concurrency) |
| Pydantic | Validates API input **and** LLM output | manual checks |
| JWT + bcrypt | Expiring stateless auth, salted hashes | server sessions need a store |
| React/Vite/TS/Tailwind | Fast polished UI, typed contracts | server templates |
| Vectors in PostgreSQL + SQL filter + NumPy cosine | ~70 chunks; filtering before search is exact and safe | FAISS (no native filter, no benefit at this size); pgvector (scaling path; Windows install risk) — **pending team decision** |
| LLM API (provider TBD) | language understanding | local model slower |

## 6. Data model (ER summary)
Organization → Users, CostCenters, ContractPrices (per company), Requisitions → Lines, ApprovalSteps → PurchaseOrders → PO lines, GoodsReceipts → GRN lines, Invoices → Invoice lines.
Shared: CatalogItem (→ Supplier), Supplier. Knowledge: KnowledgeDocument (org nullable = everyone) → DocumentChunk (embedding). Logs: AiInteraction, AuditLog, AgentAction. Full ER + columns: `DESIGN.md` §4.
Key constraints: GSTIN unique; `UNIQUE(requisition, supplier)` on PO (no duplicate order); invoice `UNIQUE(invoice_no, supplier)`; GRN line `damaged ≤ received`; money `NUMERIC(14,2)`.

## 7. Business engines (no LLM)
- **Pricing:** org's contract rows → largest `min_qty ≤ qty`.
- **Cart:** line = price×qty; subtotal; GST 18% (config, half-up); total.
- **Budget:** subtotal (excl. GST) ≤ remaining; re-checked under row lock when the PO is created.
- **Approval:** ≤₹50,000 auto · to ₹5,00,000 Dept head · to ₹25,00,000 +Finance controller · above +CFO · off-contract adds Procurement manager. Sequential, no self-approval, reject needs a reason.
- **PO:** one transaction = create PO + commit budget + set requisition ORDERED.
- **GRN:** cumulative received ≤ ordered; backorder = ordered − received.
- **Three-way match:** price variance > 1% → hold; invoice qty ≤ received (our rule); partial delivery → Matched, partial.

## 8. Security and isolation
Org id comes from the token, never the request. Every table and query is org-scoped; other company's ids return 404. Role checks on the server for every endpoint (hiding buttons is not security). bcrypt hashes; generic login errors; JWT expiry. Registration can only create Admin of a new pending company. AI-B filters documents by org/audience/date **before** retrieval.

## 9. AI-A — Buying assistant
text → LLM extracts JSON → Pydantic validates → code asks if quantity/category missing → SQL on this org's contract catalogue → code prices tiers, totals, budget → LLM writes one-line reason from specs only → grounding check → contract JSON → log → UI.
Behaviours: missing info → question; above limit → closest item labelled "above limit"; low stock → lead time/split delivery; invalid output → retry once → catalogue-search fallback; LLM down → core app unaffected.

## 10. AI-B — Knowledge assistant (RAG)
Ingest: Markdown/PDF + metadata → section-aware chunks → embeddings → stored.
Answer: user/org from JWT → SQL filter (active, in force on date, org or all, audience) → embed question → cosine on filtered chunks only → below threshold = honest not-found → LLM answers from evidence and cites → validate citations, rebuild sources (document, section, version) from DB → confidence → log.
Injection defence: retrieved text is data, model has no tools, JSON-only output, sources from DB.

## 11. AI-C — agents (optional, last)
Orchestrator (plain Python) routes events to allow-listed tools that wrap existing services. Humans approve anything that creates, contacts a supplier or spends. Hard blocks: agents can never approve/reject/release/pay (G4). Audit every step. Best bonus pair: **Invoice agent** + **Approval agent**.

## 12. Custom dataset
3 companies (one pending), ~12 users, 6 cost centers, ~45 items / 6 categories, ~220 contract prices, ~8 requisitions, 3 POs/GRNs, 6 invoices, ~11 knowledge documents. All official sample values preserved so acceptance scenarios pass. Reproducible: `python -m app.seed --reset`.

## 13. Team and plan
P1 AI (AI-A, AI-B, AI-C) · P2 Platform (models, seed, auth, catalogue, pricing, cart) · P3 Workflow (requisition → invoices) · P4 Frontend/QA/docs.
Order: MUST + core workflow → AI-A → AI-B → integration/tests → deliverables → SHOULD → AI-C.

## 14. Risks and assumptions
Stack clarification is verbal-only · embedding thresholds need calibration · budget race handled by lock · simulated: GSTIN check, payments, supplier invoices · 15 PS ambiguities and our interpretations: `DESIGN.md` §14.
