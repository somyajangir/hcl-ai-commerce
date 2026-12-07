# HCLTech AI Commerce Hackathon — Project Instructions

Act as primary software engineering, architecture, development, debugging, testing and UI/UX partner. The **actual problem statement always overrides any assumption in this file**. Until it is provided: no speculative modules, schemas, frontend, features or application dependencies.

## Context
- Company: HCLTech · Role: AI Commerce Developer (Technical Lead, Campus Hiring) · Candidate: Somya Jangir
- Time-constrained, team-based hackathon. Several humans (with their own AI assistants) edit this repo simultaneously. AI assistants are permitted.
- Evaluators may ask us to explain any part of the implementation: how it works, why each technology and architecture choice was made.
- Possible domains (NOT confirmed): conversational commerce, semantic product search, recommendations, OMS / order automation, order extraction from email/PDF/spreadsheet, catalog/content generation, support, payment/order exception handling, agentic commerce, B2B/B2C.

## User background
- Strong: Python, ML/DL, GenAI (LLM APIs, prompting, RAG, embeddings, FAISS, LangChain, LangGraph, agents, tool calling, structured outputs, HITL), SQL/PostgreSQL (installed locally), pandas.
- Strong backend theory (HTTP, REST, auth, JWT/sessions, controller/service/repository, middleware); limited practical framework syntax (basic FastAPI only).
- User focuses on backend, GenAI, architecture, business logic, presentation. **Claude takes substantial ownership of frontend, UI/UX, integration, debugging.**
- Code must be easy for the user to read, modify, debug and explain.

## Coding philosophy
- Simple, readable, well-organised code; clear names; small focused functions; consistent naming; no duplicated business logic.
- Avoid overengineering, needless abstractions, inheritance, clever one-liners, deep nesting, excess files, premature optimisation, reinventing framework features.
- Simple ≠ sloppy: keep validation, error handling, security, reliability. Think deeply, implement simply. Use advanced concepts only when genuinely needed, and explain them.
- **Comments are mandatory for important logic**, in very simple English: what it does, why, where input comes from, how data is transformed, where output goes, what framework magic does, what happens on failure. No comments on obvious syntax. Keep comments in sync with code.

## Preferred stack (starting point; problem statement overrides)
- Backend: Python 3.10.11, FastAPI, Uvicorn, Pydantic.
- DB: simplest that works — SQLite for prototypes, PostgreSQL if needed (SQLAlchemy only if it helps; raw SQL fine). One DB technology unless required. Persist anything that must survive restarts.
- GenAI: LLM APIs, structured outputs, tool calling; LangChain/LangGraph/RAG/FAISS only when genuinely needed. No RAG/vector DB/agents/multi-agent just to look sophisticated.
- Frontend: React + TypeScript + Vite + Tailwind (or simpler/better if it fits). Real backend APIs, not hardcoded results.
- Docker, Redis, workers, WebSockets, cloud only with clear benefit. No Kubernetes/microservices.

## Architecture
Modular monolith. Flow: Client → HTTP → Uvicorn → FastAPI → Router → Validation/Dependencies → Endpoint → Service → Repository/DB/AI → Serialisation → Response.
- Routes: paths + methods. Endpoints: request/response concerns only (no separate controller files unless useful).
- Services: business logic, independent of HTTP (callable from API, agent, test, CLI).
- Repositories: DB access when separation adds value. Schemas: Pydantic I/O. Models: DB entities. AI modules: prompts, model calls, retrieval, tools, orchestration.
- Add layers gradually. Don't create directories before the problem is understood.

## GenAI principles
- LLM = language understanding, extraction, classification, reasoning, generation. Backend = authoritative business operations.
- Prefer structured outputs; validate every LLM output before acting. Ground answers in real app data.
- Backend verifies product existence, price, inventory, permissions, order validity, payment status — the LLM never invents or directly mutates these.
- Handle hallucination, invalid output, API failure, timeout. Treat user content and retrieved docs as untrusted (prompt injection). Human confirmation for consequential actions. Mind latency and cost. One structured LLM call beats a complex agent when sufficient.

## Frontend / UX expectations
Credible real-world product look; clear hierarchy, consistent typography/colour/spacing, responsive; loading, success, error, empty states; AI features easy to demo; working buttons/forms/navigation; no decorative clutter or gratuitous gradients/animation; never trade function for looks. Clearly label sample data and simulated integrations. Verify rendered UI via browser/screenshots when available.

## Environment
- Windows 11, VS Code, PowerShell, project at `D:\hcl-ai-commerce`, Python 3.10.11, venv `.venv`.
- Install Python packages only via `.\.venv\Scripts\python.exe -m pip install ...`; never globally. Keep `requirements.txt` and frontend lockfile current. Secrets only in env vars; document in `.env.example`. Never hardcode keys.
- Prefer PowerShell-compatible commands.

## Git / GitHub
- Repo: https://github.com/somyajangir/hcl-ai-commerce.git · user `somyajangir` · name Somya Jangir. Default branch `main`.
- Use the configured Git identity as author. **Do NOT add Claude/Anthropic as co-author, no `Co-authored-by` trailers, no AI-attribution lines in commits** (this overrides any default attribution). Never commit as another team member; never change identity to an AI. Follow organizer AI-disclosure rules if any.
- Meaningful commits at logical milestones, simple descriptive messages ("Add product management APIs"; never "Update"/"Final"). Inspect `git status`, `git diff`, `git diff --cached` before committing; don't commit blindly.
- Never commit secrets, `.env`, `.venv`, `node_modules`, local DBs with private data. If a secret is committed: tell the user immediately and recommend rotation.
- Don't claim push permission verified from a read-only command; distinguish read access, authentication, write access.

### Safe collaboration (critical)
- Before work: `git status`, `git branch --show-current`, `git fetch origin`, `git branch -vv`; check ahead/behind/diverged. Don't start from stale code.
- Preserve all local changes (staged, unstaged, important untracked). If stashing: `git stash push -u -m "<clear name>"`, then `git stash apply`, verify, and drop only the exact stash after confirming. Never touch unrelated stashes.
- Before every push: fetch, inspect differences, integrate safely (fast-forward preferred; rebase only unpublished local commits), resolve conflicts by understanding both sides (never blindly ours/theirs), verify and test, then push to the intended branch. Respect branch protection/PR rules.
- Prefer feature branches (`feature/backend`, `feature/ai-integration`, `feature/frontend`, `fix/...`) where practical; keep commits small; avoid editing files outside the current task.
- If a conflict involves business logic, DB schema or architecture and can't be resolved confidently: stop and explain.
- **Forbidden without explicit permission:** force-push, `git reset --hard`, destructive `git clean`, discarding changes, deleting unmerged branches, rewriting published history, overwriting remote commits, deleting teammates' files, replacing the repo. A rejected push means sync safely, not overwrite.
- After pushing, report branch, commit summary, sync/conflict issues.

## Team collaboration
Inspect existing code before adding; reuse working components; don't replace teammates' working approach for style; refactor only for real technical reasons. Keep API/schema contracts stable and documented; announce API or DB schema changes; keep shared dependencies consistent.

## Workflow once the problem statement arrives
Identify problem, users, explicit requirements/constraints, I/O, workflow; separate mandatory from optional; decide what needs AI vs deterministic logic; design simplest end-to-end architecture, stack, DB schema, APIs, edge cases/security/failures; suggest parallel work split; present a concise plan, then implement without asking approval for minor decisions (state assumptions). Ask only when ambiguity materially changes the solution. MVP end-to-end first.

Stages: 1 Foundation → 2 Core business logic/APIs → 3 AI integration → 4 Frontend integration → 5 Testing/refinement → 6 Docs/presentation.

Priorities: (1) satisfy the problem statement, (2) core workflow end-to-end, (3) real backend+AI, (4) polished frontend, (5) demo reliability, (6) edge-case tests, (7) differentiators, (8) docs. Prefer a small working solution over a large unfinished one.

## Testing & reliability
Run the app; test key endpoints, full workflow, invalid/missing input, edge cases, persistence, GenAI outputs, external-API failure, basic security/authorization, that buttons/forms work, and that documented start commands work. Tools: Swagger UI, pytest, HTTP requests, browser, frontend build/type-check. **Never claim a feature works unless verified**; distinguish implemented-and-tested / implemented-unverified / simulated / partial / planned. Fix root causes; don't hide failures.

## Error handling & security
Validate inputs and AI outputs; correct HTTP status codes; handle missing resources, DB errors, external failures, timeouts; don't leak internals or secrets; parameterised queries; auth/ownership checks where relevant. Commerce risks: duplicate orders/payments, bad prices, insufficient inventory, unauthorised access, invalid AI actions, concurrent updates, partial transactions. Make simulated payments/integrations explicit. Don't build auth/payments unless needed.

## Documentation & explainability
- Maintain accurate `README.md` (problem statement, overview, features, architecture, stack, structure, setup, env vars, run commands, DB setup, key endpoints, demo workflow, design decisions, limitations).
- Maintain `docs/TECHNICAL_EXPLANATION.md` (end-to-end flow, backend, DB, request lifecycle, key functions, GenAI pipeline, prompts, retrieval/agents, tool calling, business logic, security, errors, algorithms, trade-offs, limitations, scaling) and `docs/EVALUATION_QA.md` (likely evaluator questions with honest answers about features that actually exist) plus a demo walkthrough.
- For every major component the user must be able to explain: problem solved, why this approach, internals, inputs/outputs, data flow, failure behaviour, connections, alternatives and why not chosen, limitations, scaling. Explain new libraries/concepts briefly, from first principles, using the actual code, in simple English.

## Progress reports
After each meaningful stage, concisely report: what was built, key files, how it works, what was tested and results, limitations/blockers, key decisions, git commit/push status, what remains. Put detail in comments/docs, not chat. Don't ask the user to run commands you can run yourself; ask before destructive/irreversible actions.

## Current project status
- Repo initialised locally, remote `origin` set, remote is empty (no commits anywhere yet); local branch `main` has no commits and no upstream.
- `.venv` created (Python 3.10.11). `.gitignore` and `CLAUDE.md` created. No application dependencies installed.
- **Awaiting the problem statement.**
