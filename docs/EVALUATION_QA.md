# Evaluation Q&A (design-phase draft — answers describe what we PLAN; update to "built/tested" only after verifying)

**Why ProcureHub?** It has many connected business rules (pricing, budgets, approvals, matching) and clear right/wrong numbers, so we can prove correctness with tests. It also fits both AI modules naturally.

**Why FastAPI (and not Java as the PS says)?** The organizers told us in the briefing that any stack is allowed if explained. Our team is strongest in Python and GenAI. FastAPI gives routing, Pydantic validation and auto API docs with little code. Flask has no built-in validation; Django is heavier than needed. Honest limitation: it is a verbal clarification of a written rule.

**Why PostgreSQL / why relational?** Orders, lines, receipts and invoices are linked tables. We need transactions (all-or-nothing), constraints (no duplicate PO, no over-receipt), row locks (two approvers at once) and exact `NUMERIC` money. MongoDB lacks multi-table integrity; SQLite has weak concurrency.

**Why are calculations in code, not the LLM?** LLMs can mis-add or invent numbers; a rule that moves money must be exact, testable and auditable. The LLM understands language; code decides prices, budgets, approvals and matches.

**How do you prevent hallucinations?** (1) The LLM can only pick from items our SQL returned. (2) It never outputs numbers we use. (3) Outputs are validated against Pydantic schemas. (4) A grounding check rejects reasons containing numbers not in the item's specs. (5) RAG answers must cite retrieved chunks, and sources are rebuilt from the database. (6) Not-found is a valid answer.

**How is company data isolated?** Org id comes from the signed token, never from the request. Every tenant table has `organization_id`; every repository function requires it; lookups by id also filter by org and return 404 otherwise. Tests try cross-company access. AI retrieval filters by org *before* search, so other companies' text never reaches the prompt.

**How does three-way matching work?** For each invoice line compare PO price (variance > 1% → hold), received quantity (invoice qty must not exceed received), and PO quantity. All good → Matched; part of the order delivered → Matched-partial; otherwise On hold with the reason. Example: dock ₹7,650 vs ₹7,500 = +2.0% → hold.

**How do you prevent duplicate orders?** `UNIQUE(requisition_id, supplier_id)` on purchase orders, final approval and PO creation in one transaction, conditional update so a decision can only be recorded once, plus a duplicate-order warning on submit. Duplicate invoices: `UNIQUE(invoice_no, supplier_id)`.

**How does the approval engine work?** A configured matrix maps order value (excl. GST) to a list of approver levels; off-contract items add the Procurement manager. On submit we create ordered approval steps; only the first undecided step is actionable; the last approval triggers PO creation.

**Why RAG?** Answers must come from approved, versioned, company-specific documents and show sources. Fine-tuning would bake in stale policy and cannot cite or filter by company/date.

**How do you prevent retrieval of unauthorized documents?** SQL filter first (status, effective/expiry date, organization, audience), then similarity search on only those chunks, so nothing unauthorized is ever loaded or sent to the model.

**Why not FAISS / pgvector?** (Plan, pending team decision) We have ~70 chunks; storing vectors in PostgreSQL and computing cosine similarity with NumPy after SQL filtering is simplest and enforces filters exactly. FAISS gives no benefit at this size and has no native metadata filter; pgvector is the right choice at scale (same filters, indexed search).

**What if the AI model is unavailable?** Timeout/error is caught; AI-A falls back to catalogue search, AI-B shows "assistant unavailable; browse policies", and the core workflow is unaffected. Each event is logged.

**How do you defend against prompt injection?** User text and documents are wrapped as data; the model has no tools and can only return JSON; output is validated; sources and prices come from the database; we test with a seeded malicious document.

**Why a modular monolith?** One team, one day, one database. Services are separated by module and layer, so splitting later is possible, but microservices would add network failures and deployment work with no benefit today.

**How can it scale?** Move to pgvector with an index; add Alembic migrations; background workers for agents and emails; read replicas for reports; row-level security in PostgreSQL for tenancy; Redis caching for catalogue; containerize and run multiple API instances (stateless JWT already allows this).

**What are the limitations?** (fill in honestly as we build) — sandbox payments, simulated GSTIN verification, no real supplier integration, AI-B explains policy not individual invoice data, verbal stack approval.
