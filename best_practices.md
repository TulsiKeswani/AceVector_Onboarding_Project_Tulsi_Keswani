# Engineering Best Practices — AceVector Onboarding Prototype

This document captures the non-negotiable engineering standards, architectural guardrails, and repo-readiness practices to follow from Day 1 as the 3-role (New Joiner / Employee, Hiring Manager, HR) onboarding prototype evolves.

---

## 1. Core Project Constraints & Product Focus

1. **Ensure core features work accurately first:** Every must-have workflow (shared DB state machine, role-based RACI templates, overdue backlog tracking, risk alerts, interventions, and role-scoped AI summaries) must work end-to-end before adding polish.
2. **Prioritize the problem statement (PS) over extra features:** Do not add unnecessary modules or scope creep that jeopardizes the 5-day build.
3. **Build key features in depth:** Prefer 2–3 rock-solid, grounded, human-in-the-loop AI flows over many shallow chatbots or toggles.
4. **Use optimized, proven technologies—not shiny/fancy ones:** Choose tools that speed up reliable delivery, debugging, and demos.
5. **Simplify architecture over over-engineering:** Keep the 3-dashboard boundary intact (Buddy Q&A and availability embedded inside the Employee dashboard; no 4th portal or heavy WebSocket infrastructure in V1).
6. **Domain & UX guardrails locked for this prototype:**
   - **Static RACI templates:** Role-based templates (not YOE-based plan rewrites).
   - **No silent calendar rewrites:** Missed/overdue tasks stay flagged in backlog/overdue queues; AI triages priorities and proposes actions without erasing scheduled slots.
   - **No public intern leaderboards:** Use readiness bands, personal pace baselines, and evidence-backed briefs to protect psychological safety.
   - **Human-in-the-loop AI:** Consequential actions (escalations, shared HR notes, due-date extensions) require explicit approval and audit logs.

---

## 2. First-Focus Engineering Best Practices

1. **Clean, standardized folder structure:** Separate domain logic, API routes/controllers, schemas/validators, AI clients/prompts, DB migrations/seeds, and UI views/components.
2. **Proper schemas & data modeling:** Enforce foreign keys, enums, timestamps, ownership/RACI fields, and audit metadata at the schema layer.
3. **Input and output validation everywhere:** Validate all API payloads, query params, and LLM responses (e.g., strict JSON schemas) before persisting or rendering.
4. **Consistent formats:** Standardize error envelopes, success envelopes, request/response shapes, status codes, and UI states (loading, empty, error, success).
5. **Idempotency & safe retries:** Ensure retries (network hiccups, double-clicks, re-runs) never create duplicate tasks, duplicate alerts, duplicate invitations, or double-applied interventions.
6. **Predefined API & data-transfer contracts:** Agree on DTOs/types between frontend and backend upfront; avoid ad-hoc field shapes.
7. **Transactions for partial state changes:** Wrap multi-table writes (e.g., provisioning + template assignment, approval + audit log, intervention + alert status update) in DB transactions. Return clear error messages for duplicate entries or invalid data.
8. **External API & LLM resilience:** Handle timeouts, rate limits (`429`), retries with backoff, schema-parse failures, and outages gracefully. Always provide a deterministic, rule-based fallback so dashboards never render blank.
9. **Avoid hardcoding:** No hardcoded API URLs, secrets, mock-only backend responses, or baked-in UI arrays masquerading as live DB state.
10. **Least-privilege scopes & RBAC:** Enforce role and relationship scoping server-side (e.g., Employee sees own tasks + scoped Buddy threads; Manager sees assigned joiners; HR sees org/dept rollups + privacy-safe aggregates).
11. **Operational hygiene & pagination:** Apply rate limiting, security headers (e.g., Helmet equivalents), payload size limits, file-size/type checks, and pagination on list endpoints.
12. **Tribal knowledge & reproducible setup:** Keep architecture decisions, trade-offs, and runbooks in the repo—not just in chat history.

---

## 3. Mandatory Repository Artifacts

1. **`.env.example` (Complete, Documented & Startup-Validated)**
   - List every required environment variable with a safe dummy/example value and a short comment explaining where it comes from.
   - Validate required env vars at startup (e.g., Pydantic `BaseSettings` or Zod) so missing/invalid config fails fast with a clear error instead of crashing silently mid-request.
2. **Pinned Dependencies (Exact Versions & Lockfiles)**
   - Commit exact versions and lockfiles (`requirements.txt` with hashes/pins, `poetry.lock`, `uv.lock`, `package-lock.json`, etc.).
   - Avoid unpinned floating ranges so the project still builds and runs months later.
3. **One-Command Local Environment (`docker-compose` / `Makefile`)**
   - Provide a `docker-compose.yml` for App + Database + supporting services so one command brings the stack up.
   - Provide a `Makefile` (or `package.json` scripts) with standard commands: `make setup`, `make dev`, `make test`, `make seed`, `make lint`.
4. **Deterministic Seed Data (`seed.py` / `seed.sql`)**
   - Include realistic dummy data covering all 3 roles, multiple departments/roles (including live-change scenarios like overdue compliance/POSH, low pulse feedback, missing JIT links, and Buddy assignments).
   - Keep the seed script **idempotent** (safe to run multiple times without creating duplicates).
5. **Fresh-Clone Test (Zero-Assumption Steps)**
   - Verify on a clean folder/machine that cloning the repo and copy-pasting the `README.md` commands works end-to-end.
   - If any undocumented step or manual fix is needed, update `README.md` immediately.