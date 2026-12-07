# ProcureHub: code walkthrough, file by file

This explains every source file: what it does, its important functions, who calls it, and what it calls.
It is written from the code itself. Open it in VS Code and press `Ctrl+Shift+V` for the formatted view.

---

## Part 1. How the files connect

```
frontend/src/pages/*.tsx          screens
        |  use
frontend/src/api.ts               sends HTTP requests to /api with the login token
        |  (vite.config.ts forwards /api to port 8000)
backend/app/main.py               receives the request
        |  picks
backend/app/routes/*.py           one function per URL
        |  first runs
backend/app/deps.py               who are you? is your role allowed?  (uses security.py)
        |  then calls
backend/app/services/*.py         business rules          backend/app/ai/*.py   AI features
        |                                                        |  also call services
backend/app/models.py             database tables  <-------------+
backend/app/database.py           the database connection
```

The rule that keeps it clean: **routes** only deal with HTTP, **services** hold the rules, **models** hold the data.
The AI files call the same services as the screens, so a price or a budget rule exists in one place only.

### Example: one click traced through the files

Rohan clicks **Submit** on a requisition.

1. `pages/Requisitions.tsx` calls `api.post("/requisitions/5/submit")`.
2. `api.ts` adds `Authorization: Bearer <token>` and sends it.
3. `main.py` passes it to `routes/buying_routes.py` → `submit_requisition`.
4. `deps.py` → `require_roles("BUYER")` → `get_current_user` → `security.decode_token` → loads the user.
5. `services/requisition_service.submit`:
   - `repo.get_requisition` (only inside Rohan's company, row locked)
   - `cart_service.price_lines` → `pricing_service.price_item` (fresh prices)
   - `budget_service.check`
   - `approval_service.build_route`, then `create_steps`
   - `repo.audit`
6. The route calls `db.commit()` and returns `requisition_service.to_dict(...)`.
7. The page reloads and shows the approval steps.

---

## Part 2. Backend foundation (`backend/app/`)

### `main.py`: the application
- Creates the FastAPI app. `uvicorn app.main:app` starts here.
- `lifespan` creates any missing tables at startup.
- Allows the frontend address `localhost:5173` (CORS).
- Three error handlers: our `AppError` → clean JSON with the right status; bad input → 422; anything unexpected → a safe 500 message, with details only in the server log.
- `/api/health` answers `{"status":"ok"}`.
- Registers the five route files.
- **Connects to:** `database.py`, `errors.py`, all of `routes/`.

### `config.py`: all settings
- Loads `.env` from the project root.
- Database URL (empty means a local SQLite file), JWT secret and 60-minute expiry.
- Business date `2026-11-25` (the demo data only makes sense on that date).
- GST 18%, price tolerance 1%, low stock below 20.
- Agent limits: draft cap ₹1,00,000, 6 steps, reminder at 24 h, escalation at 48 h.
- LLM provider, key, model, 15 s timeout.
- AI roles and daily limit.
- **Used by:** almost every file.

### `database.py`: the connection
- `engine` and `SessionLocal` (one session per request).
- `Base`: every table class inherits from it.
- `lock(query)`: adds `SELECT ... FOR UPDATE` on PostgreSQL. SQLite has no row locks, so it does nothing there.

### `models.py`: the 25 tables
| Group | Classes |
|---|---|
| Companies and people | `Organization`, `AppUser`, `CostCenter`, `Supplier` |
| Products | `CatalogItem` (shared by all), `ContractPrice` (per company, per quantity tier), `OfficeStock` |
| Buying | `Cart`, `CartItem`, `Requisition`, `RequisitionLine`, `ApprovalRule`, `ApprovalStep` |
| Orders and invoices | `PurchaseOrder`, `PoLine`, `GoodsReceipt`, `GrnLine`, `Invoice`, `InvoiceLine` |
| AI and records | `KnowledgeDocument`, `DocumentChunk`, `AiInteraction`, `AgentAction`, `AgentSetting`, `AuditLog` |

Safety built into the database:
- `spent <= annual_budget` on a cost centre.
- One PO per requisition and supplier (no duplicate orders).
- The same supplier cannot send the same invoice number twice.
- PAN must match the PAN inside the GSTIN.
- Cart items store **no price**. Requisition and PO lines **copy** the price, so later price changes do not rewrite history.

### `schemas.py`: shape of incoming data
Pydantic classes such as `LoginIn`, `CartIn`, `DecisionIn`, `ReceiptIn`, `AssistantIn`, `AskIn`.
No request has a price, company id or role field (except admin user management, which has its own classes in `admin_routes.py`).

### `security.py`: passwords and tokens
`hash_password`, `verify_password` (bcrypt), `create_token`, `decode_token` (JWT with user id, company id, role).

### `deps.py`: checks that run before an endpoint
- `get_db`: opens a session; rolls back on any error.
- `get_current_user`: reads the token and loads the user; rejects inactive users.
- `require_roles(...)`: returns 403 for the wrong role. `allow_finance_controller=True` lets a Finance controller (an APPROVER) work on invoices.

### `errors.py`
`NotFound` 404, `Unauthorized` 401, `Forbidden` 403, `BusinessRuleError` 422, `Conflict` 409, `TooManyRequests` 429. Services raise them; `main.py` turns them into JSON.

### `money.py`
`q2` (round half-up to 2 places), `gst_on`, `money_str` (money is sent as text so JavaScript cannot distort it).

### `export_schema.py`
Writes `db/schema.sql` (PostgreSQL) from `models.py`. Run: `python -m app.export_schema`.

---

## Part 3. Routes (`backend/app/routes/`)

Every route does the same three things: check access, call a service, commit.

### `auth_routes.py`
| URL | Does |
|---|---|
| `POST /api/organizations/register` | register a company (public) |
| `POST /api/auth/login` | login, returns the token |
| `GET /api/auth/me` | your profile, company and cost centres |

### `buying_routes.py`
| URL | Who | Does |
|---|---|---|
| `GET /api/catalog/items` | any user | search, 24 per page, your prices |
| `GET /api/catalog/items/{sku}/price` | any user | price for a quantity |
| `GET`, `PUT /api/cart` | BUYER | read or replace the cart |
| `POST /api/requisitions` | BUYER | create from cart |
| `GET /api/requisitions`, `/{id}` | any user | only the ones you may see |
| `PUT /api/requisitions/{id}` | BUYER | edit a draft |
| `POST /api/requisitions/{id}/submit` | BUYER | submit |

### `workflow_routes.py`
| URL | Who | Does |
|---|---|---|
| `GET /api/approvals` | APPROVER, MANAGER | your inbox |
| `POST /api/approvals/{step_id}/decision` | APPROVER, MANAGER | approve, reject, send back |
| `GET /api/purchase-orders`, `/{id}` | company users | list and detail |
| `POST /api/purchase-orders/{id}/receipts` | BUYER, ADMIN | record goods received |
| `GET`, `POST /api/invoices` | FINANCE, ADMIN, Finance controller | list; submit a **simulated** supplier invoice |
| `POST /api/invoices/{id}/release` | same | pay (sandbox) |
| `POST /api/invoices/{id}/resolve` | same | query supplier, credit note, accept variance |

Note: there is no screen for submitting a new invoice. Use `POST /api/invoices` from `http://localhost:8000/docs` if you want to show it.

### `admin_routes.py`
- ADMIN: users (list, invite, update), cost centres (list, update), approval matrix (read only).
- ADMIN, MANAGER, FINANCE: spend report, CSV, supplier performance, audit log.
- Any user: datasheet download (generated from the product's specifications).
- BUYER: quote request (**simulated**: only written to the audit log).

### `ai_routes.py`
- `POST /api/ai/assistant`: `guardrails.check_access` then `ai_a.run`.
- `POST /api/ai/assistant/requisition`: "Add all to requisition" → `requisition_service.create_draft`.
- `POST /api/ai/knowledge/ask`: `check_access` then `ai_b.ask`.
- Knowledge documents (ADMIN): list, paste text, upload `.md` or `.pdf` (max 2 MB), reindex. Uploads belong to the admin's own company.
- Agents (MANAGER, ADMIN): run, list actions, approve or reject, status, pause.

---

## Part 4. Services (`backend/app/services/`): the business rules

### `repo.py`
`get_cost_center`, `get_requisition`, `get_po`, `get_invoice`: every one filters by company id. Another company's record is "not found". `audit(...)` adds an audit row.
**Used by:** nearly all services.

### `pricing_service.py`
- `tiers_for`: this company's valid price tiers for a product.
- `pick_tier`: the tier with the largest `min_qty` not above the quantity.
- `price_item`: returns unit price, line total and whether it is on contract. With no tier, it uses the list price and marks it **off-contract**.
- **Used by:** catalogue, cart, requisitions, AI-A, reorder agent.

### `catalog_service.py`
`search` (name, code or category), `item_to_dict`, `stock_status`. A company not yet verified sees no prices.

### `cart_service.py`
`price_lines` is the shared "price a list of items and add GST" function. `get_cart`, `set_cart`.
**Used by:** requisition service.

### `budget_service.py`
`remaining = annual budget − spent`. `check` passes if the subtotal (without GST) fits.

### `requisition_service.py`
- `create_from_cart`: manual path; empties the cart.
- `create_draft`: from a list of items; used by AI-A and the reorder agent.
- `update_draft`: only your own draft or returned requisition.
- `submit`: re-price → budget check → approval route → auto-approve (creates PO at once) or create steps.
- `preview`: budget before and after, route, split delivery, lead-time and duplicate-order warnings.
- `list_for_user`: BUYER sees own; APPROVER sees own and assigned; others see all of the company.

### `approval_service.py`
- `build_route`: reads the approval matrix; adds the Procurement manager for off-contract items.
- `_find_approver`: Department head comes from the cost centre; Finance controller and CFO by level; Procurement manager is the MANAGER user.
- `decide`: checks that the step is yours, it is not your own request, earlier steps are approved, and a comment exists when rejecting.
- `_finish_approval`: after the last approval, creates POs and commits budget in the same transaction. If the budget is gone, everything is undone and it returns to the buyer.
- `inbox`, `checks_for`: budget, contract, delivery and duplicate checks, plus hours waiting.

### `po_service.py`
- `create_pos_for_requisition`: locks the budget row, re-checks, makes **one PO per supplier**, adds the amount to `spent`.
- `next_po_number` (for example `PO-MI-26-00794`), `received_by_line`, `po_to_dict`, `list_pos`.

### `receipt_service.py`
`record_receipt`: locks the PO lines; you cannot receive more than ordered or mark more damaged than received. PO becomes `RECEIVED` or `PARTLY_RECEIVED`.

### `matching_service.py`
- `match_invoice`: price more than 1% over the PO → `ON_HOLD`; billed more than the good quantity received (counting earlier invoices) → `ON_HOLD`.
- Otherwise `MATCHED`, or `MATCHED_PARTIAL` if a billed line still has a backorder.

### `invoice_service.py`
- `create_invoice`: rejects duplicates, runs the match, sets the due date from payment terms.
- `list_invoices`: items plus the money tiles (open, ready, on hold, next due).
- `release`: a conditional update, so only a matched invoice can become `PAID`.
- `resolve`: supplier query, credit note, or accept variance (Finance controller only, price variance only).

### `org_service.py`
`register` (GSTIN and PAN format checks, **simulated** verification, first user is always ADMIN), `login` (same message for wrong email or password; returns the home page for the role), `me`.

### `admin_service.py`
Users (an approver needs a level; you cannot remove your own admin role), cost centres (budget cannot go below spent), spend report and CSV, supplier on-time rate, audit log.

---

## Part 5. AI (`backend/app/ai/`)

### `llm_client.py`: the only door to the LLM
- `is_configured`: provider and key present.
- `complete_json(system, user)`: calls Groq (or OpenAI-compatible, or Anthropic) with temperature 0 and returns a dictionary.
- Any problem raises `LlmUnavailable`, and callers fall back.
- **Used by:** `ai_a.py`, `ai_b.py`.

### `embeddings.py`: text to numbers
`embed`, `embed_many` (all-MiniLM-L6-v2, 384 numbers), `cosine_scores`. If the model cannot load, a hashed word-count vector is used.
**Used by:** `ai_a.py` (products) and `ai_b.py` (documents).

### `ai_a.py`: buying assistant
`run()` is the entry point:
1. `guardrails.check_question`.
2. `understand`: LLM returns intent (`BUY`, `HELP`, `OTHER`), items, quantity, limit, budget and other names. If it fails, `read_offline` reads numbers and uses embeddings to spot product words. In offline mode "N-seat office" means laptop, monitor, dock and chair.
3. `choose_items`: `shortlist` (8 closest contract products by embedding) then the LLM picks; without an LLM, `same_kind` keeps the best match's category.
4. `_ask_quantity` (quantity missing: asks and shows up to 3 options) or `_recommend`.
5. `find_candidates` prices them (in stock first, then cheapest); `pick` respects the price limit.
6. `write_reasons`: one sentence each; `grounded` rejects invented numbers.
7. Saves an `AiInteraction` row.

### `ai_b.py`: knowledge assistant (RAG)
Loading a document:
- `parse_markdown` (settings block at the top), `extract_pdf_text`, `pdf_to_markdown`.
- `split_sections` (cut at `##`), `chunk_section` (about 140 words, 35 overlap, under 25 merged).
- `ingest`, `_make_chunks` (embeds `title. section. text`), `reindex`.

Answering (`ask`):
1. `check_question`.
2. `allowed_documents`: active, in date, your company or shared, your role's audience, newest version.
3. `retrieve`: cosine score, +0.08 for heading words, +0.05 for own company, top 4.
4. Drop below 0.30. `clean_evidence` removes instruction-like lines.
5. `llm_answer`, or `offline_answer` (closest sentences).
6. Keep only citations to chunks actually sent.
7. `confidence_for`: HIGH, MEDIUM, LOW.
8. `guardrails.check_answer`, then log.

**Also used by:** the reorder agent, which reads the reorder rule through `retrieve`.

### `guardrails.py`
- `check_access`: role allowed and daily limit.
- `check_question`: GR1 injection or too long, GR2 bulk data, GR4 secrets, GR6 off-topic, GR3 other company.
- `check_answer`: masks personal data, hides other company names, blocks prompt leaks (GR5).
- `record_hit` (audit), `refuse_result`.

### `masking.py`
`mask`: replaces GSTIN, PAN, email and phone before logging.

### `agents.py`: four agents
- `Run.call` is the single door: tool must be on the agent's list (G1, G4), step and time limit (G3), risky tools become `PROPOSED` (G2), every call is saved (G6).
- `run_reorder_agent`: days of cover = stock ÷ daily use; the limit comes from the policy; drafts 20 days of usage, capped at ₹1,00,000.
- `run_invoice_agent`: drafts a supplier query for each held invoice.
- `run_approval_agent`: reminder at 24 h, proposed escalation at 48 h.
- `run_delivery_agent`: late or slipped backorders → notify requester, propose expedite.
- `orchestrate` sends the request to an agent and respects the pause switch (G8).
- `decide` / `_execute`: after a human approves a reorder, it creates **and submits** a requisition for that cost centre's buyer, which then follows normal approvals. Other actions are marked sent (**simulated**).

---

## Part 6. Data, seed and tests

### `seed.py`
Deletes and rebuilds all data: companies, suppliers, cost centres, users, catalogue, contract prices, approval matrix, past orders and receipts, the three official invoices, requisitions in different states, office stock, and the knowledge documents (one is turned into a real PDF and read back). It uses the real services, so statuses are computed, not typed in.

### `seed_catalog.py`
About 132 products: the official ones plus generated ones with no randomness.

### `db/seeds/knowledge/*.md`
The policy, contract and procedure documents AI-B reads.

### `tests/`
| File | What |
|---|---|
| `conftest.py` | fresh test database and logged-in users |
| `test_core.py` | approval boundaries, price tiers, budget, full workflow, receipts, invoices, 1% rule, isolation, registration |
| `test_ai.py` | AI-A and AI-B scenarios, chunking, guardrails, agents, role and daily limits |
| `make_evidence.py` | writes `docs/AI_EVIDENCE.md` |
| `probe_ai.py` | helper for tuning thresholds |

---

## Part 7. Frontend (`frontend/`)

### Setup files
- `vite.config.ts`: port 5173, forwards `/api` to `127.0.0.1:8000`.
- `src/main.tsx`: starts React with the router and the login provider.
- `src/index.css`: Tailwind.

### Shared files
- `src/App.tsx`: the page addresses, the menu per role (`NAV`) and the guard (`allowed`). This only hides things; the backend does the real check.
- `src/api.ts`: `get`, `post`, `put`, `upload`, `download`. Adds the token, shows server errors, and sends you to login on 401.
- `src/auth.tsx`: stores the logged-in user (`me`), `login`, `logout`, `refresh`.
- `src/ui.tsx`: buttons, cards, tables, badges, modal, and two helpers: `useLoad` (fetch data with loading and error) and `useAction` (run a button action).
- `src/format.ts`: rupee and date formatting.

### Pages and the URLs they call
| Page | Calls |
|---|---|
| `Login` | `/auth/login` (through `auth.tsx`) |
| `Register` | `/organizations/register` |
| `Dashboard` | `/requisitions`, `/purchase-orders` |
| `Catalogue` | `/catalog/items`, `/cart`, datasheet, `/requisitions` |
| `Assistant` | `/ai/assistant`, `/ai/assistant/requisition`, `/quotes` |
| `Requisitions` | `/requisitions`, `/{id}`, `/{id}/submit` |
| `Approvals` | `/approvals`, `/approvals/{step}/decision` |
| `PurchaseOrders` | `/purchase-orders`, `/{id}/receipts` |
| `Invoices` | `/invoices`, `/{id}/release`, `/{id}/resolve` |
| `Ask` | `/ai/knowledge/ask` |
| `Documents` | `/knowledge/documents`, upload, reindex |
| `Agents` | `/agents/actions`, `/agents/status`, run, decision, pause |
| `Reports` | `/reports/spend`, CSV, suppliers, audit |
| `Admin` | `/admin/users`, `/admin/cost-centers`, `/admin/approval-matrix` |

---

## Part 8. Honest limitations (if an evaluator asks)

- **Credit limit** is stored and shown, but orders are not checked against it. Only the cost-centre budget is enforced.
- **Order numbers** are "highest + 1". Under heavy parallel use two requests could pick the same number; the unique constraint would reject one.
- **Row locks** work only on PostgreSQL, and the app has so far been run on SQLite.
- **Catalogue search** loads the matches and then pages them in memory. Fine for 132 products, not for millions.
- **Simulated:** GSTIN verification, payments, supplier invoices, quote requests, agent messages.
- **No** password reset, email sending or order cancellation.
- **Guardrails** are pattern checks and can be worked around; the main protection is that the AI only receives data the code already filtered.
