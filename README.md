# ProcureHub: B2B Procurement Portal (HCLTech AI Commerce Hackathon, Use Case 1)

Team: Somya Jangir, Piyush Kumar, Rajas Kadu, Ajay Kumar.

A buying company registers, sees **its own contract prices**, builds a cart, raises a requisition, gets it approved by the right people,
receives a purchase order, records goods received, and has supplier invoices checked by a **three-way match** before payment.
Two AI helpers sit on top: a **buying assistant** (AI-A) and a **knowledge assistant** (AI-B), plus optional operations **agents** (AI-C).

> **Stack note (Python version).** The written problem statement asks for a Java backend. The organizers said verbally in the briefing that any stack is
> allowed if we can explain it. This is the **Python version**: Python 3.10, FastAPI, SQLAlchemy, PostgreSQL, React + TypeScript + Tailwind.
> Reason: the team is strongest in Python and GenAI, and the AI parts are the most valuable part of the product.

## What is real and what is simulated

| Real (implemented and tested) | Simulated / sample |
|---|---|
| Contract pricing with volume tiers, cart, GST, budget check, approval matrix, PO, goods receipt, three-way match | GSTIN verification (no government lookup), payments (sandbox only), supplier invoice submission, supplier stock |
| Company isolation, roles, JWT login, bcrypt passwords | All data is a synthetic demo dataset |
| AI-A and AI-B (offline rules mode works without any key; an LLM can be plugged in) | Agent messages to suppliers (never really sent) |

## Quick start (Windows PowerShell)

```powershell
# 1. Python backend (from the project root)
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd backend
..\.venv\Scripts\python.exe -m app.seed              # builds the demo data (safe to re-run, it resets)
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 2. Frontend (second terminal)
cd frontend
npm install
npm run dev                                          # open http://localhost:5173
```

API documentation (Swagger): http://localhost:8000/docs. Every demo user has the password `Demo@1234`
(the login page lists them; click one to fill the form).

### Database
* No setup needed: without `DATABASE_URL` the app uses a local SQLite file (`backend/procurehub.db`).
* **PostgreSQL (the design target, recommended for the demo):** create a database, then copy `.env.example` to `.env` and set
  `DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/procurehub`, then run the seed again.
  `db/schema.sql` is the PostgreSQL schema (`python -m app.export_schema` regenerates it).
  Row locks (`SELECT ... FOR UPDATE`) are only effective on PostgreSQL; SQLite ignores them.

### AI configuration (`.env`) and Groq (free)
Create a file named `.env` in the project root (`D:\hcl-ai-commerce\.env`, same folder as `.env.example`; it is git-ignored and is never pushed):

```
LLM_PROVIDER=groq
LLM_API_KEY=gsk_your_key_here          # free key from https://console.groq.com/keys
LLM_MODEL=openai/gpt-oss-20b         # fast and a generous free daily allowance; openai/gpt-oss-120b is smarter but has a lower free limit. Groq retires models, so check https://console.groq.com/docs/models
```

* `LLM_PROVIDER=none` (default): **offline rules mode**. No internet or key needed. Prices, totals and answers still come from the database and documents.
* `groq`, `openai` or `anthropic` plus `LLM_API_KEY`: the model extracts the request (AI-A), writes reasons and writes AI-B answers from retrieved text. All model output is validated; on any failure the app falls back to offline mode.
* Knowledge search uses **all-MiniLM-L6-v2** embeddings (downloaded once, about 90 MB, cached in `backend/.model_cache`), paragraph chunking with overlap, filter-first retrieval and cited, confidence-rated answers.
* **Token control:** `AI_A_ROLES` (default BUYER), `AI_B_ROLES` (default BUYER,APPROVER,FINANCE) and `AI_DAILY_LIMIT_PER_USER` (default 40) limit who can use the AI and how much. See `docs/SAFETY_NOTES.md`.
* **Scope guardrail:** the assistants refuse anything that is not procurement ("I am built only to help with ProcureHub procurement ...").

## Run the tests

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
cd ..\frontend; npm run build        # type-checks and builds the UI
```

## Demo walk-through (about 5 minutes)

1. Sign in as **Rohan (buyer)** → Buying Assistant → "I need a 20-seat office setup, budget 16 lakh" → 4 items, subtotal ₹15,06,000, ₹94,000 under budget → **Add all to cart**.
2. Catalogue → **Create requisition** (CC-PUN-IT). The detail page shows budget after = ₹3,44,000 and the route *Department head → Finance controller*. **Submit**.
3. Sign in as **Suresh Menon (Department head of CC-PUN-IT)** → Approvals → Approve. Then **Kavita (Finance controller)** → Approve. A purchase order is created and the budget is committed in the same step.
4. Back as Rohan → Purchase Orders → open `PO-MI-26-00797` → record the 8 backordered chairs.
5. Sign in as **Neeraj (finance)** → Invoices: `INV-26-7731` matched, `INV-26-7742` **on hold (+2.0%)**, `INV-26-7758` matched (partial). Try to release the held one (blocked). Release a matched one.
6. **Kavita** can accept the price variance on `INV-26-7742`; Neeraj cannot.
7. Ask ProcureHub (any user): "What is the invoice price tolerance?" (sources shown), "What is the credit limit review process?" (not found, staff-only document is never used).
8. Sign in as **Zenith buyer (Anand)**: different prices (VL-14 at 20 units is ₹53,900), and Meridian's orders return 404.
9. **Vikram Shah (procurement manager)** → Agent Console → run the invoice agent (drafts a supplier query for the held invoice, waits for approval) and the "agent tries to approve" demo (blocked by guardrail G4).

## Project structure

```
backend/app/
  main.py config.py database.py deps.py security.py errors.py money.py schemas.py models.py seed.py
  routes/    URLs only: auth, buying (catalogue/cart/requisitions), workflow (approvals/PO/GRN/invoices), ai
  services/  ALL business rules: pricing, cart, budget, approval, requisition, po, receipt, matching, invoice, org, repo (tenant-scoped lookups)
  ai/        llm_client (only place that calls a model), ai_a, ai_b, embeddings, agents, masking
backend/tests/   pytest: core rules, tenant isolation, AI contract, injection, agents
frontend/src/    React app (pages/, ui.tsx, api.ts, auth.tsx)
db/schema.sql, db/seeds/knowledge/   schema and knowledge documents
docs/            design, evidence, requirements tracker, diagrams, AI usage log
```

## Key rules (all in code, never in the AI)

* Price = this company's contract tier with the largest `min_qty` ≤ quantity. The browser never sends prices or a company id.
* Budget check uses the subtotal **without GST**: pass if `subtotal ≤ annual budget − spent`.
* Approval (value without GST): ≤ ₹50,000 and all on contract = automatic; up to ₹5,00,000 Dept head; up to ₹25,00,000 plus Finance controller; above that plus CFO; any off-contract item adds the Procurement manager.
* Invoice price more than 1% above the PO price → **ON HOLD** (exactly 1% passes). Billing more than was received is also held (our extra rule).
* Final approval creates the PO(s) and commits the budget in one transaction, with a row lock and a re-check of the budget.

## Limitations (honest list)

* If the MiniLM model cannot be downloaded, retrieval falls back to hashed word vectors (weaker on paraphrases). Questions related to, but not covered by, a policy can return a partial MEDIUM/LOW answer. See `docs/AI_EVIDENCE.md`.
* Concurrency protection relies on PostgreSQL row locks. The automated tests run on SQLite and do not prove concurrent behaviour.
* No password reset, email, or real payment/verification integrations.
* Interpretations of unclear parts of the problem statement are listed in `docs/DESIGN.md` section 14 (marked [OURS]).

More: `docs/SAFETY_NOTES.md`, `docs/DESIGN.md`, `docs/ARCHITECTURE_FLOW_2PAGE.pdf`, `docs/AI_EVIDENCE.md`, `docs/EVALUATION_QA.md`, `docs/AI_USAGE_LOG.md`.
