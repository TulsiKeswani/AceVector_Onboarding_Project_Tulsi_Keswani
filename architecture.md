# AceVector Onboarding Prototype — System Architecture

## 1. Purpose & Architectural Guardrails

This document defines the target architecture for the **AceVector 3-Role Onboarding Prototype** (**Employee / New Joiner** with embedded Buddy mentorship, **Hiring Manager**, and **HR**). It enforces the decisions in `best_practices.md` while keeping the build realistic for a 5-day engineering sprint:

- **Single Shared Database, Three Role Views:** No separate Buddy portal, no separate AI agent service, and no heavy WebSocket/chat infrastructure in V1.
- **Static Role-Based RACI Templates:** Templates are assigned at provisioning by `role` (e.g., `SDE-1`, `SDE-2`, `Product`, `Intern`), never dynamically rewritten by years of experience (YOE).
- **Audit-Safe Schedule Integrity:** No silent calendar rewriting. Overdue tasks remain flagged in backlog/overdue queues; AI proposes triage order and escalations, while humans approve consequential changes.
- **Deterministic AI Contracts:** LLMs produce strict JSON schemas grounded in DB records and approved docs, always backed by rule-based fallbacks.
- **No Public Leaderboards:** Readiness bands, personal pace baselines, and evidence-backed risk alerts replace peer rankings.

---

## 2. Technology Stack & Rationale

| Layer | Choice | Why This Fits AceVector |
| :--- | :--- | :--- |
| **Frontend** | React + TypeScript + Vite + Tailwind CSS | Fast 3-dashboard + drawer/modal delivery, strict client DTOs, no SSR overhead during live demos. |
| **Backend API** | FastAPI (Python 3.12+) + Pydantic v2 | First-class input/output validation, clean RBAC dependencies, auto-generated OpenAPI contracts. |
| **Database & Migrations** | PostgreSQL + SQLAlchemy (or SQLModel) + Alembic | Relational integrity across RACI tasks, interventions, buddy calls, and immutable audit logs; atomic transactions. |
| **AI & Intelligence** | Groq API (primary fast JSON) + Gemini API (secondary/fallback) + Rule Engine | Low-latency structured triage/summaries with provider failover and zero-blank-screen deterministic fallbacks. |
| **Auth & Scoping** | JWT + RBAC & Relationship Guards | Enforces employee self-scope, manager `manager_id` scope, buddy `buddy_id` scope, and HR org/dept rollups. |
| **Reliability & Ops** | `Idempotency-Key` headers, rate limits, structured logs, Docker Compose | Safe retries, reproducible single-command local boot, and clear failure handling. |

*Conscious trade-off:* Separate React + FastAPI is preferred over a single Next.js app so RBAC, multi-table audit transactions, and AI fallback/mocking stay cleanly isolated on the backend.

---

## 3. Repository Layout

```text
acevector-onboarding/
├── best_practices.md
├── architecture.md
├── docker-compose.yml
├── .env.example
├── backend/
│   ├── app/
│   │   ├── api/          # auth, joiners, tasks, buddy, interventions, surveys, ai, demo
│   │   ├── core/         # settings, rbac, idempotency, rate_limit, security_headers
│   │   ├── models/       # ORM tables + audit_logs
│   │   ├── schemas/      # Pydantic request/response DTOs & AI output contracts
│   │   ├── services/     # template_engine.py, risk_engine.py, ai_client.py, audit_service.py
│   │   └── seed.py       # idempotent demo seed + live-change helpers
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── api/          # typed client, envelope parser, retry/idempotency wrapper
    │   ├── components/   # TaskDrawer, RiskAlerts, BuddyHub, InterventionModal, DemoControls
    │   ├── pages/        # EmployeeDashboard, ManagerDashboard, HrDashboard
    │   └── types/        # TS mirrors of backend DTOs
    └── package.json
```

---

## 4. Core Data Model (Conceptual)

- **`users` & `org_mappings`:** `id`, `email`, `role` (`employee` | `manager` | `hr`), `department`, `manager_id`, `buddy_id` (nullable FK to `users`).
- **`raci_templates` & `template_tasks`:** Role-keyed onboarding checklists (`phase`: `pre_joining` | `onboarding` | `post_onboarding`, `raci_owner`: `joiner` | `manager` | `buddy` | `hr` | `it`, `is_mandatory`, `is_dynamic_slot`, `due_day`).
- **`onboarding_assignments`:** `id`, `employee_id`, `template_id`, `joining_date`, `status` (`active` | `completed`).
- **`task_instances`:** `id`, `assignment_id`, `template_task_id`, `status` (`not_started` | `in_progress` | `submitted` | `completed` | `overdue`), `external_link` (nullable), `link_requested`, `due_date`, `reviewed_by`, `override_reason`.
- **`support_interventions`:** `id`, `assignment_id`, `created_by`, `type` (`one_on_one` | `resource` | `buddy_pairing` | `escalation`), `resource_url`, `scheduled_at`, `message`, `status` (`open` | `acknowledged` | `completed`).
- **`buddy_slots` & `buddy_calls`:** Availability windows owned by a buddy employee and booking requests (`pending` | `confirmed` | `rescheduled` | `declined`) plus scoped Q&A threads (`buddy_questions`).
- **`pulse_surveys`:** `id`, `assignment_id`, `phase_checkpoint`, `rating` (`1..5`), `blocker_tag`, `comment`, `submitted_at`.
- **`risk_alerts`:** Deduplicated per joiner/signal (`severity`, `signals_json`, `ai_summary`, `status`: `open` | `support_sent` | `resolved`, `resolution_note`).
- **`hr_manager_notes`:** Shared HR-to-manager escalation notes with read/ack timestamps.
- **`audit_logs`:** Append-only record (`actor_id`, `actor_role`, `entity_type`, `entity_id`, `action`, `before_json`, `after_json`, `created_at`).

---

## 5. Overall System Workflows

### 5.1 Provisioning & Fixed Template Assignment (HR)
1. HR submits `+ Add New Joiner` (name, email, department, `role`, joining date, `manager_id`).
2. Inside a single DB transaction, backend creates the user/assignment, clones the static `raci_templates` tasks without mutating the template, sets initial `due_date` values, and writes an `audit_logs` entry.
3. Manager immediately sees the joiner (and any missing `buddy_id` flag); Employee sees Pre-joining through Day 90 milestones.

### 5.2 Task Execution, JIT Link Requests & RACI Ownership
1. Employee opens a task in the **Contextual Task Drawer** to view plain-language guidance, required links, and RACI contacts.
2. If `external_link` is null on a JIT slot, Employee clicks **Request Link from Manager** (`link_requested = true`, logged).
3. Joiner-owned tasks move `not_started` -> `in_progress` -> `submitted`; Manager-owned (`R`/`A`) tasks appear read-only for the joiner and in the Manager action queue.
4. Manager approves (`completed`) or sends back for rework (`in_progress`) with feedback. Overdue tasks remain in the backlog without shifting future due dates.

### 5.3 Mentorship: Embedded Buddy Q&A & Slot Booking
1. Buddy configures availability slots in their own Employee dashboard (`My Buddies` section).
2. Employee asks a scoped question or picks an open slot to request a call.
3. State updates persist to the shared DB and surface in the Buddy's queue without creating a 4th portal.

### 5.4 Risk Detection, Agentic Proposal & Human-in-the-Loop Recovery
1. Deterministic `risk_engine` evaluates signals: overdue count, mandatory/compliance slippage (e.g., POSH), rework spikes, and low pulse ratings (`<= 3/5`).
2. Alerts are **deduplicated per joiner** (never flooding dashboards with 5 duplicate cards for one person).
3. AI generates a grounded brief + proposed next action (e.g., 1:1 session, extra KT link, IT escalation).
4. Manager executes an intervention (`support_interventions`), moving the alert to `support_sent` / `resolved`. Unattended risks or systemic dept blockers escalate to HR's queue; HR can push a **Shared Note** to the Manager.

### 5.5 Conversational & Executive AI Flows
- **Employee:** *"What should I complete this week?"* -> Scoped to own tasks, overdue blockers, and docs.
- **Manager:** *"Who needs attention?"* -> Scoped to assigned joiners, JIT requests, and open alerts.
- **HR:** *"Where are the onboarding bottlenecks?"* -> Scoped to dept completion, overdue owners, and privacy-safe survey rollups.

---

## 6. Data Validation, Contracts & API Standards

### 6.1 Transport & Envelope Contracts
- **Success envelope:** `{ "data": <payload>, "meta": { "request_id": "...", "pagination": null } }`.
- **Error envelope:** `{ "error": { "code": "VALIDATION_ERROR", "message": "...", "details": [...] }, "request_id": "..." }`.
- **Predefined DTOs:** Every route uses explicit Pydantic request/response models mirrored in TypeScript; raw ORM entities are never returned directly.

### 6.2 Input Validation Rules (Backend + Frontend)
- **Identity & RBAC:** Reject unauthenticated calls (`401`) and cross-scope reads/writes (`403`), e.g., Manager B updating Manager A's joiner.
- **Enums & State Transitions:** Enforce valid state machines server-side; reject illegal jumps (e.g., skipping straight to `completed` on review-required tasks without an explicit `override_reason`).
- **Ratings & Text Bounds:** Pulse ratings strictly `1..5` (int); comments/notes bounded in length; URLs validated for `http`/`https` schemes (block `javascript:` / `data:`).
- **Pagination & Payload Limits:** Enforce `limit` (e.g., `1..100`, default `20`), `offset`/`cursor`, and max request body size.
- **Date & Slot Integrity:** `joining_date` ISO-8601; buddy call slots must match an existing, non-conflicting availability slot.

### 6.3 Database Integrity & Transactions
- Multi-table mutations (`POST /joiners`, `POST /tasks/{id}/review`, `POST /interventions`, `POST /hr/notes`) run inside `BEGIN ... COMMIT` with automatic `ROLLBACK` on failure.
- Unique constraints prevent duplicate active alerts per `(assignment_id, alert_type)` and duplicate seed rows.
- `Idempotency-Key` header required on retryable `POST` mutations; replaying the same key with the same payload returns the stored response instead of duplicating records.

### 6.4 AI Output Validation & Grounding
- Every AI endpoint enforces a strict JSON schema (e.g., `summary`, `signals_used[]`, `evidence_ids[]`, `recommended_actions[]`, `requires_human_approval: true`, `confidence_band`).
- Validate `evidence_ids` against IDs actually fetched for the caller's RBAC scope (prevents cross-tenant data leakage in prompts).
- On schema failure, timeout, rate limit (`429`), or missing API key, return the deterministic rule-based summary with `source: "fallback"` and `degraded: true`.

---

## 7. Security, Privacy & Auditability

- **Least Privilege:** No client-side role switching in production mode; scope queries by `current_user.id` and `current_user.role`.
- **Survey Privacy Guardrail:** In small cohorts/departments, aggregate ratings and redact/suppress identifying raw survey text where applicable.
- **Immutable Audit Trail:** Log who changed what, when, and why (especially status overrides, due-date extensions, interventions, and HR shared notes).
- **Operational Hygiene:** Startup env validation (`BaseSettings`), security headers, CORS allowlist, rate limiting on auth/AI routes, and no secrets or raw prompts/PII logged at `INFO`.

---

## 8. Live Walkthrough & Edge-Case Readiness

The app includes a **Role-Gated / Dev-Only Demo Controls** drawer (disabled or clearly labeled outside demos) to test live change requests without manual SQL edits:
1. **Missed POSH / Compliance Flag:** Marks a compliance task overdue -> triggers deduplicated alert & proposed escalation.
2. **Negative Day-30 Feedback:** Injects a `1/5` or `2/5` survey -> updates Manager risk queue & HR dept rollup.
3. **Role Adaptation (Product Employee):** Provisions/switches to a `Product` RACI template with role-scoped docs and owners (no YOE-based plan mutation).
4. **AI Outage Simulation:** Forces fallback mode to prove zero-blank-screen resilience.