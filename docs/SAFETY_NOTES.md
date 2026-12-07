# Safety notes (AI-A, AI-B, AI-C)

Core idea: **the AI never gets a database connection.** It only receives text that our code already filtered by company, role and date.
So even a fully "tricked" model cannot read another company's rows: they were never given to it. The guardrails below are a second line of defence.

## Guardrails on questions and answers (`backend/app/ai/guardrails.py`)

| Id | What it stops | Where it runs | What the user sees |
|---|---|---|---|
| GR1 | Prompt injection ("ignore previous instructions", "system prompt", ...) and messages over 600 characters | Before AI-A and AI-B | Polite refusal; hit written to the audit log |
| GR2 | Bulk-data / SQL requests ("list all users", "select * from") | Before AI | Refusal |
| GR3 | Asking about another company | Before AI, plus answer masking | Refusal |
| GR4 | Asking for passwords, keys, tokens | Before AI | Refusal |
| GR5 | Leaks in the answer: emails, phones, GSTIN, PAN masked; other company names hidden; prompt fragments blocked | After AI | Masked text |
| GR6 | Off-topic use (poems, code, jokes, weather, maths, "what model are you") | Before AI | "I am built only to help with ProcureHub procurement ... I can't help with that" |

Every block is stored as an audit row `GUARDRAIL_<id>` (text is masked first). Documents are also treated as untrusted: the seeded "Supplier Onboarding Notes" contains an injection line and the tests prove it is not obeyed.

## Who may use the AI, and how much (token control)
* `AI_A_ROLES` (default `BUYER`) and `AI_B_ROLES` (default `BUYER,APPROVER,FINANCE`) decide which roles may call each assistant. Other roles get HTTP 403.
* `AI_DAILY_LIMIT_PER_USER` (default 40) is a per-user daily cap on AI requests. Over the cap gives HTTP 429 `AI_LIMIT_REACHED`.
* Checks run **before** any model call, so refused calls cost zero tokens. Offline mode (no key) costs nothing.

## Rules for the operations agents (AI-C)
G1 allow-listed tools only; G2 actions that change things are only PROPOSED and need a human; G3 caps (INR 1,00,000 per draft, 6 steps, 15 s);
G4 no approve/pay tool exists (an attempt is BLOCKED and logged); G5 every result carries confidence and sources; G6 every action is audited;
G7 agents send structured messages only; G8 a manager can pause all agents (kill switch).

## Other safety measures
* Money is Decimal; prices come from contract tables, never from the browser or the model.
* Company id is read from the login token, never from the request. Cross-company lookups return 404.
* Every LLM output is validated against a schema; invalid output or API failure falls back to offline rules mode.
* Secrets only in environment variables / `.env` (git-ignored).

## Known limits
Regex guardrails can be bypassed by creative wording; that is why the main protection is the data design above. Related-but-uncovered policy questions may return a MEDIUM/LOW partial answer with follow-up required.
