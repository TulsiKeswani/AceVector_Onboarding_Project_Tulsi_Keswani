# CLAUDE.md — Project Instructions for AceVector Onboarding Prototype

You are acting as a senior full-stack AI product engineer building the **AceVector 3-Role Onboarding Platform** (**Employee / New Joiner** with embedded Buddy mentorship, **Hiring Manager**, and **HR**). Follow every rule below strictly across all tasks.

---

## 1. Mandatory Source of Truth (`best_practices.md` First)

* **Always read and follow `best_practices.md` first** before designing, coding, refactoring, or adding dependencies.
* Keep all implementation aligned with our locked project specs:
  * `PRD.md` — product outcomes, non-goals, and end-to-end user journey (Ria).
  * `architecture.md` — system workflows, tech stack, folder layout, DB model, and validation contracts.
  * `role_employee.md`, `role_manager.md`, `role_hr.md` — exact role boundaries and workflows.
* If a requested change conflicts with `best_practices.md` or our core architecture, **flag it clearly and propose the compliant alternative** instead of silently violating the guardrail.

---

## 2. Strict Scope Alignment (Never Drift from Core Purpose)

* Build **exactly what is required** by the problem statement and specs—no unrequested features, no flashy distractions, and no architectural bloat.
* Respect the non-negotiable domain truths:
  * **Static, role-based RACI templates** assigned at provisioning (no YOE-based plan rewriting).
  * **No silent calendar rewriting** (overdue tasks stay flagged in backlog/overdue queues; future tasks unlock as scheduled).
  * **Single shared database, 3 dashboards** (Buddy mentorship lives inside the Employee dashboard; no 4th portal).
  * **No public intern leaderboards** (use personal pace baselines, readiness bands, and evidence-backed risk alerts).
  * **Human-in-the-loop AI** (consequential actions require explicit human approval and audit logs).

---

## 3. Automated CI & Live Status in `README.md`

* Set up **automated CI** (e.g., GitHub Actions) that runs on every push and pull request:
  * Backend linting, formatting/type checks, and automated tests (`pytest`).
  * Frontend linting, TypeScript checks, and production build (`npm run build`).
* Add a **CI status badge** at the top of `README.md` so automated test results are visibly reflected in the repository.
* Never merge or mark a module complete with failing tests or broken CI checks.

---

## 4. Zero Hardcoded Data, URLs, or Secrets

* **Nothing may be hardcoded** in frontend or backend code:
  * No hardcoded API keys, secrets, JWT tokens, or DB credentials.
  * No hardcoded API base URLs or connection strings (use environment variables).
  * No hardcoded mock arrays masquerading as live backend state (all dashboard data must come dynamically from PostgreSQL via FastAPI, seeded via an idempotent `seed.py`).
* Maintain a complete, documented `.env.example` and validate all required environment variables at startup (fail fast with clear error messages).

---

## 5. User-First, Simple & Convenient Frontend UX

* Design every screen from the **end user's perspective** (New Joiner, Hiring Manager, HR):
  * Keep layouts clean, minimal, intuitive, and easy to scan—avoid clutter and developer jargon.
  * Provide clear visual hierarchy, obvious primary actions, plain-language task summaries, and helpful micro-copy.
  * Always handle **loading, empty, error, and success states** gracefully so users never feel stuck or confused.
  * Use reusable components and consistent design tokens across all three dashboards.

---

## 6. End-to-End Working & Security First

* Every feature must work **end-to-end** (UI → typed API client → validated backend route → transactional DB write → audit log → refreshed UI).
* Apply strict security measures everywhere:
  * Enforce **least-privilege RBAC and relationship scoping server-side** (never trust client-sent `role` or `user_id` blindly).
  * Validate all inputs and outputs strictly (Pydantic v2 on backend, typed DTOs on frontend); reject malformed URLs, illegal state transitions, and out-of-range ratings.
  * Use parameterized ORM queries, explicit CORS allowlists, security headers, rate limiting on auth/AI routes, payload size limits, and `Idempotency-Key` protection on retryable mutations.
  * Wrap multi-table writes in DB transactions and record sensitive actions in immutable `audit_logs`.
  * Never log raw secrets, API keys, or sensitive PII.

---

## 7. Resilient Fallbacks for All External & AI Calls

* Every external API and LLM call must handle **timeouts, rate limits (`429`), network errors, and invalid/malformed JSON responses**.
* Always implement a **proper fallback path**:
  * Primary fast/lightweight LLM → secondary fallback provider (if configured) → **deterministic rule-based fallback** backed by real DB data.
  * Mark degraded responses explicitly (e.g., `source: "fallback"`, `degraded: true`) so the UI never shows a blank screen or silent crash.

---

## 8. Resource & LLM Model Optimization

* Use the **simplest, fastest, most cost-effective model** that accurately solves the task—do not force heavier or more expensive models unnecessarily.
  * *Example:* If a task (short summary, triage JSON, quick classification) works accurately with a smaller/lower-token model (such as a fast **Gemini 2.5** tier or lightweight **Groq** model), use that instead of unnecessarily escalating to a heavier model (like Gemini 3.5 Flash / large reasoning models).
* Keep prompts concise, enforce strict JSON output schemas, cap output tokens appropriately, and avoid redundant LLM calls when cached or deterministic logic is sufficient.

---

## 9. Proactively Request Required Keys, URLs & External Inputs

* Whenever you need **API keys, database connection URLs, SMTP/invite credentials, deployment URLs, CORS origins, or seed/domain data**, **stop and clearly list them for the user** with:
  * Exact environment variable name (matching `.env.example`).
  * Where it is used.
  * Whether a local/fallback mode works without it.
* Never invent fake production credentials or silently skip an integration.

---

## 10. Cloud & Full-Deployment-Ready Environment

* The project will be **fully deployed**, so configure the repository to be cloud-ready from Day 1:
  * Keep backend and frontend stateless and environment-driven (no local absolute paths, no localhost-only assumptions in production code).
  * Use pinned dependencies and lockfiles (`requirements.txt`, `package-lock.json`).
  * Maintain `docker-compose.yml` and clear deployment/run instructions in `README.md` so a fresh clone runs identically locally and in the cloud.

---

## 11. Professional Git & Commit History

* Work in **small, logical, modular steps** and commit each completed module cleanly—like a senior software engineer in a real company.
* Use **Conventional Commits** for every commit message:
  * `feat:` new feature or module (e.g., `feat(tasks): add JIT link request endpoint and drawer action`)
  * `fix:` bug fix (e.g., `fix(risk): deduplicate active alerts per assignment`)
  * `test:` unit/integration tests
  * `ci:` GitHub Actions / pipeline setup
  * `docs:` documentation updates (`README.md`, `PRD.md`, etc.)
  * `refactor:` internal restructuring without changing behavior
  * `chore:` setup, configs, pinned dependencies
* Never bundle unrelated changes into one giant commit (avoid messages like `"updates"`, `"final fix"`, or `"done"`).