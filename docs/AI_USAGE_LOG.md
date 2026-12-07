# AI Usage Log (required deliverable #9)

Keep this updated all day. One row per meaningful use. Be honest about what we changed or rejected.

| Time | Who | Tool | What we asked | Accepted / changed / rejected |
|---|---|---|---|---|
| 2026-12-07 (design phase) | Somya | Claude Code | Read the 60-page PS, explain ProcureHub, propose architecture, DB, AI-A/AI-B designs, team split, requirement tracker | Draft docs created (`docs/DESIGN.md`, `REQUIREMENTS_TRACKER.md`, `EVALUATION_QA.md`). Pending team review; items marked [OURS] are assistant suggestions the team must accept or change. |
| 2026-12-07 (design phase) | Somya | Claude Code | Condensed architecture/flow file to 3 pages; filed 4 team-supplied diagrams in docs/diagrams and compared them with the design | Accepted. Diagrams kept unchanged; FAISS vs PostgreSQL+NumPy left as an open team decision. |
| 2026-12-07 (build) | Somya | Claude Code | Implemented backend (FastAPI/SQLAlchemy), seed data, AI-A, AI-B, AI-C, React UI, tests, evidence | Accepted after review of the design. Verified by 27 passing pytest tests, TypeScript build, and screenshots of the main screens. Embeddings are a simple hashed bag of words, not a neural model (documented limitation). |
| 2026-12-07 (RAG upgrade) | Somya | Claude Code | Replace hashed vectors with all-MiniLM-L6-v2 (fastembed), paragraph chunking with overlap, 14 synthetic policy documents, rebuild seed to the PS numbers | Accepted. Thresholds tuned by looking at real scores on AS-16/17/18. Hash fallback kept for machines without the model. |
| 2026-12-07 (guardrails) | Somya | Claude Code | Add GR1-GR6 guardrails (incl. off-topic refusal), per-role AI access and daily limit, Groq provider | Accepted. A regex bug (backspace characters instead of word boundaries) was found by a failing test and fixed. 71 pytest tests pass. |
| 2026-12-07 (docs) | Somya | Claude Code | Safety notes, README Groq setup, evidence regeneration | Accepted after reading the generated evidence. |
