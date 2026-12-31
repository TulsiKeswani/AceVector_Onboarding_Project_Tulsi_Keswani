# AceVector Onboarding Prototype — System Architecture

## 1. Purpose & Architectural Guardrails

This document defines the target architecture for the **AceVector 3-Role Onboarding Prototype** (**Employee / New Joiner** with embedded Buddy mentorship, **Hiring Manager**, and **HR**). It enforces the decisions in `best_practices.md` while keeping the build realistic for a 5-day engineering sprint:

- **Single Shared Database, Three Role Views:** No separate Buddy portal, no separate AI agent service, and no heavy WebSocket/chat infrastructure in V1.
- **Static Role-Based RACI Templates:** Templates are assigned at provisioning by designation (section 4.1), never dynamically rewritten by years of experience (YOE).
- **Audit-Safe Schedule Integrity:** No silent calendar rewriting. Overdue tasks remain flagged in backlog/overdue queues; AI proposes triage order and escalations, while humans approve consequential changes.
- **Deterministic AI Contracts:** LLMs produce strict JSON schemas grounded in DB records and approved docs, always backed by rule-based fallbacks.
- **No Public Leaderboards:** Readiness bands, personal pace baselines, and evidence-backed risk alerts replace peer rankings. After 90 days the manager writes a review beside the facts of the plan (`services/reviews.py`). Nobody gets a score.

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
├── README.md, WALKTHROUGH.md, PRD.md, architecture.md, best_practices.md, role_*.md
├── .env.example              # every setting, in simple words
├── docs/guide.md             # how AI, emails, files and hosting work
├── package.json, Makefile     # setup, seed, dev, test, lint (scripts/run.mjs)
├── docker-compose.yml         # database, API and website
├── render.yaml                # hosting for the API and the website
├── .github/workflows/ci.yml
├── backend/
│   ├── Dockerfile
│   ├── app/
│   │   ├── main.py            # app setup, error replies, CORS
│   │   ├── seed.py            # safe to run repeatedly
│   │   ├── api/               # auth, joiner, mentoring, manager, hr, demo, tasks, assistant; deps.py
│   │   ├── core/              # settings, access, security, middleware, rate_limit, errors, database
│   │   ├── models/            # tables and enums
│   │   ├── schemas/           # request and reply shapes
│   │   ├── services/          # tasks, risk, alerts, team, organisation, provisioning, audit, ...
│   │   ├── ai/                # provider client and one assistant per role
│   │   └── data/              # onboarding templates, resources and demo people
│   ├── migrations/
│   └── tests/
└── frontend/
    ├── Dockerfile, nginx.conf.template
    ├── vercel.json            # hosting for the website
    └── src/
        ├── api/               # client, hooks, types (mirrors the backend shapes)
        ├── components/        # shared parts: Shell, AskDrawer, Toast, ui, format
        ├── features/          # joiner, manager, hr, and staff (shared by manager and hr)
        ├── pages/             # landing page, sign-in, sign-up and one dashboard per role
        └── test/
```

---

## 4. Core Data Model (Conceptual)

- **`departments` & `users`:** `id`, `email`, `role` (`employee` | `manager` | `hr`), `department_id`, `designation`. Role is an access right; department is only where someone works. `home_layout` is how an HR person arranged their Home page (card names, their order, and four numbers), and is empty for the usual one.
- **`raci_templates` & `template_tasks`:** Designation-keyed onboarding checklists (`phase`: `pre_joining` | `onboarding` | `post_onboarding`, `responsible`: `joiner` | `manager` | `buddy` | `hr` | `it`, `accountable`: `manager` | `hr`, `requires_review`, `is_compliance`, `materials` (what the joiner gets, as `title` and `given_by`: `company` | `manager` | `hr`, with the link or file when it is the company's), `documents` (what the joiner uploads), `needs_session`, `survey_checkpoint`, `due_day`).
- **`onboarding_assignments`:** `id`, `employee_id`, `manager_id`, `buddy_id` (nullable), `template_id`, `joining_date`, `status` (`active` | `completed`).
- **`task_instances`:** `id`, `assignment_id`, `template_task_id`, `status` (`not_started` | `in_progress` | `submitted` | `completed`), `link_requested_at`, `due_date`, `submitted_at`, `submission_note`, `submission_link`, `rework_count`, `completed_by`, `override_reason`. **Overdue is calculated** from `due_date`, never stored, so it cannot overwrite the real status. `session_at` and `session_place` (always set together) say when and where a session happens, and `reminded_at` is when the manager last chased it.
- **What is new for a joiner** (`GET /me/new`) is worked out from the records themselves: `shared_items.opened_at`, open interventions and notes, and `manager_seen_at`, `buddy_seen_at` and `hr_seen_at` on the assignment.
- **`support_interventions`:** `id`, `assignment_id`, `created_by`, `type` (`one_on_one` | `resource` | `buddy_pairing` | `escalation`), `resource_url`, `scheduled_at`, `message`, `private_note` (1:1s only, read only by the manager who wrote it), `status` (`open` | `acknowledged` | `completed`).
- **`hr_calls`:** `id`, `assignment_id`, `created_by`, `topic`, `starts_at`, `place`, `status` (`planned` | `done` | `cancelled`), `changed_at`. One planned call per joiner. Never in a manager response, and the audit log leaves out the topic.
- **`buddy_slots` & `buddy_calls`:** Availability windows owned by a buddy employee and booking requests (`pending` | `confirmed` | `rescheduled` | `declined`) plus scoped Q&A threads (`buddy_questions`).
- **`pulse_surveys`:** `id`, `assignment_id`, `phase_checkpoint`, `rating` (`1..5`), `blocker_tag`, `comment`, `visibility` (`share_with_hr` | `hr_confidential_skip_manager` | `anonymous`, and `private` for answers sent before 0029), `submitted_at`.
- **`escalations`:** Drafts for HR to approve: reason, message, `send_to` (the joiner, manager or buddy whom the late steps wait on), `sent_to` (the person who received it), who or what wrote it, and `status` (pending, sent, resolved or dismissed). `GET /hr/messages` joins the pending ones into one card for each receiver, and never includes a confidential one. `POST /hr/messages/send` takes the receiver HR saw and sends the whole card in one transaction, or refuses it if a person or step has changed.
- **`feedback`:** Manager feedback on a joiner or task (`rating` optional, `body`, `shared_with_joiner`).
- **`task_explanations`:** The guide to a template task (`guide`, `source`). Steps from the catalog use the company's own text in `app/data/task_guides.json`, matched by wording so a rewritten step never shows the wrong guide. AI writes one only for steps made up by HR or a manager; it is checked for invented names, files and links, saved once, and replaced by simple rules when AI is not available.
- **`shared_items`:** Files and links from the manager: `assignment_id`, `task_id` (empty for the whole plan), `kind` (`link` | `file`), `title`, and either `url` or the private `storage_key` with name, type and size. Open to the joiner, their manager and HR only.
- **`template_files`:** Files added to a plan once, for every joiner who gets the step. Open to HR, whoever writes a plan with it, and a joiner and manager whose own plan has it. Deleted with a discarded draft.
- **`company_documents`:** Links and files that HR adds once for every role: `title` (unique), `step_key` (the shared step it belongs to, or empty), and either `url` or the private `storage_key` with name, type and size, and who changed it last. Every joiner has them under Resources. They also show on the step in plans that began after the document was added, so a running plan is not changed. Only HR adds, replaces or removes one, which is audited; anyone signed in can open one.
- **`joiner_documents`:** Files the joiner uploaded for a step: `task_id`, `name` (which of the papers in `template_tasks.documents` it is), the private `storage_key`, file name, type and size. Open to the joiner, and to the accountable person once the step is sent. Opening one is audited; file names are never logged.
  After the keeping time the file is deleted and `deleted_at` is set. The row stays as the record that it was received.
- **`company_settings`:** One row: `keep_papers_days` (30, 90 or 180), `papers_changed_at` and `daily_emails`.
- **`daily_emails`:** `user_id` and `day`, so nobody gets two reminders on one day.
- **`resources`:** Policies, documents and learning material with approved text the AI may cite; optionally limited to one template.
- **`idempotency_keys`:** Stored responses per actor and key.
- **`risk_alerts`:** At most one active alert per joiner, listing every signal (`severity`, `signals_json`, `ai_summary`, `status`: `open` | `support_sent` | `resolved`, `resolution_note`).
- **`hr_manager_notes`:** HR-to-manager notes with read/ack timestamps; hidden from the joiner unless `shared_with_joiner = true`.
- **`audit_logs`:** Append-only record (`actor_id`, `actor_role`, `entity_type`, `entity_id`, `action`, `before_json`, `after_json`, `created_at`).

### 4.1 Templates

One static template per designation: Software Engineer, Product Engineer, Talent Acquisition Associate, People Operations Associate, Customer Success Associate, and Product Associate (live-change scenario).

Each has 22 equally weighted tasks, one for every activity in AceVector's reference plan. HR sets the time of *Week-4 Cohort: CEO & Unscripted*, so it shows under the joiner's upcoming meetings. With 22 equal steps the sample joiners are at 77, 45, 91, 36 and 59 percent, the nearest to the brief's 75, 45, 90, 35 and 60. Job training, shadowing and business overview are specific to each designation.

HR can add or edit a step. This saves a new version of the template for people added later; plans already running do not change. HR can also move one joiner to another role's template. Finished work and due dates are kept, and the change is recorded.

**New roles.** HR can draft a template for a role that is not in the list. It starts with the steps most published templates share, so mandatory training and check-ins are never forgotten. A template is `draft`, `with_manager`, `returned`, `declined` or `published`:

- HR writes the draft, or hands it to one hiring manager. Only one of them can change it at a time, and HR can take it back.
- The manager sees only drafts handed to them. They can add, edit and remove the role's own steps, but not the company's steps, and cannot make a step mandatory training.
- A manager who cannot write it tells HR why (`template_declines`). The draft goes back to HR with its steps kept, and the manager no longer sees it. Only HR reads the reason, and the audit log leaves it out.
- HR sees which manager to ask, most suitable first. Fixed rules, not AI, set the order: anyone who declined this plan is last, then the role's own department, the fewest plans still to write, experience of a similar role, and the fewest new joiners. The facts are shown, team performance is never used, and HR always chooses.
- Only HR publishes. A draft cannot be given to a joiner, and a published step cannot be removed.
- **Suggest steps** asks the AI for steps with smaller parts, based on the role, department and HR's description. Each idea is checked, nothing is saved until a person chooses it, and the audit log records that it was suggested. Without AI, ideas come from other roles' published templates and say which one.

---

## 5. Overall System Workflows

### 5.1 Provisioning & Fixed Template Assignment (HR)
1. HR submits `+ Add New Joiner` (name, email, department, `role`, joining date, `manager_id`).
2. Inside a single DB transaction, backend creates the user/assignment, clones the static `raci_templates` tasks without mutating the template, sets initial `due_date` values, and writes an `audit_logs` entry.
3. After that is saved, a welcome email goes out through Brevo with a sign-up link that works once, for 48 hours. No password is ever emailed. If the email fails, the joiner is kept, the invite shows as failed, and HR can send it again or copy the link.
4. Manager immediately sees the joiner (and any missing `buddy_id` flag); Employee sees Pre-joining through Day 90 milestones.

**From a sheet:** `POST /hr/candidate-sheets/read` reads an Excel or CSV file (2 MB, 2,000 rows) and sends its cells back; it stores and logs nothing. `/check` receives only the selected people and suggests a template, the least busy manager of the department and any problem. `/add` checks everything again and provisions up to 100 people (20 from a sample account) in one transaction. Welcome emails go out one by one afterwards, 30 an hour for each HR person; whoever is left is listed on the Candidates page.

### 5.2 Task Execution, JIT Link Requests & RACI Ownership
1. Employee opens a task in the **Contextual Task Drawer** to view plain-language guidance, required links, and RACI contacts.
2. Everything a step needs is decided in the plan: what the joiner uploads, what they get, and who gives it. What is the same for everyone is added to the plan once and nobody is asked. For the rest, the manager or HR (whoever the plan names) is asked by itself 3 days before the step is due, and until it is given a late step waits on them. What HR gives is between HR and the joiner. A step whose own doer has to give something cannot be marked as done without it. It is asked once and logged as done by the system. The joiner can also ask earlier, or ask for a link on any of their own steps except mandatory ones and check-ins. They add the link or file from their "Needs you" list and it appears inside the joiner's task. A step marked `needs_session` works the same way: whoever is accountable (HR or the manager) sees "Set a time" from 3 days before. Until a time is set, or while it is set for after the due date, a late step waits on them and not on the joiner. The due date never moves.
3. The responsible person moves a task `not_started` -> `in_progress`, then to `completed`, or to `submitted` when `requires_review` is set. Sending for review needs a short note on what was done, with an optional link to the work. Only the person who did it and whoever approves it can read them. Manager-owned (`R`/`A`) tasks appear read-only for the joiner and in the Manager action queue.
4. The accountable person (manager, or HR for compliance) approves (`completed`) or sends back for rework (`in_progress`) with feedback. Overdue tasks remain in the backlog without shifting future due dates. The manager can remind HR (also for IT) or the buddy about a late step, once a day, and it is logged.

### 5.3 Mentorship: Embedded Buddy Q&A & Slot Booking
1. Buddy configures availability slots in their own Employee dashboard (`My Buddies` section).
2. Employee asks a scoped question or picks an open slot to request a call.
3. State updates persist to the shared DB and surface in the Buddy's queue without creating a 4th portal.

### 5.4 Risk Detection, Agentic Proposal & Human-in-the-Loop Recovery
1. Deterministic `risk_engine` evaluates signals: overdue count, mandatory/compliance slippage (e.g., POSH), rework spikes, and low pulse ratings (`<= 3/5`) that the joiner shared with their manager and HR.
2. Alerts are **deduplicated per joiner** (never flooding dashboards with 5 duplicate cards for one person).
3. AI generates a grounded brief + proposed next action (e.g., 1:1 session, extra KT link, IT escalation).
4. Manager executes an intervention (`support_interventions`), moving the alert to `support_sent` / `resolved`. Unattended risks or systemic dept blockers escalate to HR's queue; HR can push a **Shared Note** to the Manager.
5. Managers are reminded to plan a 1:1 around Day 15 and Day 30, from 3 days before to 10 days after, unless one is already planned. Nothing is booked for them.

### 5.5 Conversational & Executive AI Flows
- **Employee:** *"What should I complete this week?"* -> Scoped to own tasks, overdue blockers, and docs.
- **Manager:** *"Who needs attention?"* -> Scoped to assigned joiners, JIT requests, and open alerts.
- **HR:** *"Where are the onboarding bottlenecks?"* -> Scoped to dept completion, overdue owners, and privacy-safe survey rollups.
- **HR daily brief:** `GET /hr/today` returns ranked lists with a brief of the most urgent issues, ranked and written by rules, so Home never waits. `POST /hr/today/brief` asks the AI once for each set of facts, and every sentence must match the facts it cites.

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
- Unique constraints prevent more than one active alert per `assignment_id` and duplicate seed rows.
- `Idempotency-Key` header required on retryable `POST` mutations; replaying the same key with the same payload returns the stored response instead of duplicating records.

### 6.4 AI Output Validation & Grounding
- Every AI endpoint enforces a strict JSON schema (e.g., `summary`, `signals_used[]`, `evidence_ids[]`, `recommended_actions[]`, `requires_human_approval: true`, `confidence_band`).
- Validate `evidence_ids` against IDs actually fetched for the caller's RBAC scope (prevents cross-tenant data leakage in prompts).
- For common questions, `ai/lookup.py` works out the complete answer from the records. It is given to the model, and a reply that omits or contradicts any of it is rejected.
- On any failed check, the next provider is asked before rules answer.
  Before that, the same model gets one chance to correct its draft, and is told what was wrong. `python -m app.measure_ai` counts on invented cases how many answers can be used.
- On schema failure, timeout, rate limit (`429`), or missing API key, return the deterministic rule-based summary with `source: "fallback"` and `degraded: true`.

---

## 7. Security, Privacy & Auditability

- **Least Privilege:** No client-side role switching in production mode; scope queries by `current_user.id` and `current_user.role`.
- **Survey Privacy Guardrail:** In small cohorts/departments, aggregate ratings and redact/suppress identifying raw survey text where applicable.
- **Immutable Audit Trail:** Log who changed what, when, and why (especially status overrides, due-date extensions, interventions, and HR shared notes).
- **Operational Hygiene:** Startup env validation (`BaseSettings`), security headers, CORS allowlist, rate limiting on auth/AI routes, and no secrets or raw prompts/PII logged at `INFO`.
- **Sign-out:** Signing out ends that session on the server too, so a copied cookie stops working.
- **Files:** Locked with AES-256-GCM (`DOCUMENT_KEY`) before they are stored. Without the key nobody can open them, so keep a safe copy of it. Deleting a file also deletes its older versions.
- **Joining papers:** The notice is enforced by the API. Files go after the keeping time, never before HR has checked them, and never sooner than 7 days after HR shortens the time.
- **Daily work:** After 9:00 the app deletes old papers and, on weekdays, sends the reminder emails if HR turned them on. It runs inside the API, so on a free server it waits until the server is awake.

---

## 8. Live Walkthrough & Edge-Case Readiness

The app includes a **Role-Gated / Dev-Only Demo Controls** drawer (disabled or clearly labeled outside demos) to test live change requests without manual SQL edits:
1. **Missed POSH / Compliance Flag:** Marks a compliance task overdue -> triggers deduplicated alert & proposed escalation.
2. **Negative Day-30 Feedback:** Injects a `1/5` or `2/5` survey -> updates Manager risk queue & HR dept rollup.
3. **Role Adaptation (Product Employee):** Provisions a new joiner on the `Product` RACI template with role-scoped docs and owners (no YOE-based plan mutation).
4. **AI Outage Simulation:** Forces fallback mode to prove zero-blank-screen resilience.

---

## 9. Role Alignment & Data Access

### 9.1 Who acts on a task

Permission comes from the person's **relationship to that joiner**, not from their job title. The rules live in one place (`backend/app/core/access.py`); routes and AI prompts must use it rather than write their own checks.

| Action | Who |
| :--- | :--- |
| Start / complete / submit | The responsible person (HR acts for IT) |
| Approve / request changes | The accountable person; never the joiner for their own work |
| Request link | Joiner |
| Attach link, extend due date (non-compliance) | Manager |
| Set the time of a session | Whoever is accountable: manager or HR |
| Schedule, change, cancel or finish an HR call | HR; seen only by HR and that joiner |
| See upcoming meetings, and who planned each | Joiner, their own only; never the manager's private notes |
| Confirm that a meeting took place | Whoever is accountable, and never before its set time. The joiner cannot finish it alone |
| Send a training session for review | Joiner, only after the session was held |
| Remind HR, IT or the buddy about late work | Manager, once a day |
| Override status, with a reason | Manager; HR for compliance tasks |

### 9.2 Who sees what

| Data | Joiner | Their manager | Their buddy | HR role |
| :--- | :--- | :--- | :--- | :--- |
| Profile | Full | Full | Limited: name, designation, current day | Full |
| Tasks | Full | Full | Limited: buddy-owned tasks | Full |
| Manager feedback | Limited: shared items | Full | None | Limited: counts and averages |
| Survey answers | Full | Limited: answers the joiner shared. For unnamed ones, only that they were sent. Nothing about confidential ones | None | Limited: averages, answers the joiner shared with HR, and unnamed comments in groups |
| Risk status | Limited: own pace and next steps | Full | None | Limited: no survey or rework detail |
| Support actions | Full, except private 1:1 notes | Full, 1:1 notes only for their author | None | Limited: type, date and status, plus the message when the manager asks IT or HR for help |
| Buddy Q&A | Full | None | Full | None |
| HR-manager notes | Limited: explicitly shared | Full | None | Full |
| Audit log | None | Limited: task events | None | Full |

Everyone else, including other managers, sees nothing.

### 9.3 Privacy rules

1. **Small groups:** a group's survey average needs at least `SURVEY_MIN_COHORT` respondents (default 3). If hidden departments could be worked out by subtraction, all department figures are hidden.
   An average is also hidden when only one or two of its answers are private or unnamed, because the shared ones could be subtracted.
   The blockers joiners chose follow the same rule, and also stay hidden when everyone who answered in private chose the same one. HR is told only that several joiners chose it, never how many. Comments are never read for this, by rules or by AI. The Feedback page also counts how many joiners chose a blocker in answers the reader may open. The other reasons shown beside it come from work records.
2. **No back-calculation:** HR never sees the numeric health score. Readiness bands, signals and alerts, for managers and HR alike, use only shared check-ins, so a private low answer looks the same as a good one. The form tells the joiner this and suggests sharing a low rating.
3. **Generalised signals:** a low shared rating and repeated rework appear in HR's signals only as `support_suggested`.
4. **The joiner chooses who reads each check-in:** their manager and HR, HR only, or HR without a name. Nothing is chosen for them. The form says that every rating counts in group averages.
   - *Without a name:* the manager and HR see that it was sent, and nothing else, on that joiner's page. HR reads the comment on the Feedback page, without a name, day, rating or department. Comments appear in groups, each from at least `SURVEY_MIN_COHORT` people, so a new one cannot be matched with whoever has just answered. People who were removed still count, or their comment could be spotted when it went. The manager is not shown comments, because a team is small enough to guess. The form asks the joiner to leave out names, and says that nobody can help them directly.
   - *Private:* the earlier choice that nobody could read. It can no longer be sent. Answers sent this way stay closed, as promised.
   - *HR only:* the manager's screens, alerts, history and AI answers do not change at all. HR sees a "Confidential, do not notify manager" item. The answer opens on a click, which is recorded, and is never sent to an AI service.
   - *Private messages to HR* follow the same rules and can be sent on any day. They are kept in `escalations.joiner_message`, which no list returns.
5. **AI:** prompts are built only from data the caller may see, and never from unnamed or confidential check-ins. Names are replaced with neutral labels before leaving the platform.
6. **Audit log:** stores changed fields and reasons, never survey comments, feedback text, buddy messages or 1:1 notes. HR's history does not show that a 1:1 note was written.

### 9.4 Risk rules

Score starts at 100 and drops for each signal:

| Signal | Penalty |
| :--- | :--- |
| Compliance task overdue | 25 |
| Joiner-side tasks overdue | 8 each, up to 24 |
| Tasks overdue while waiting on someone else | 5 each, up to 15 |
| Latest survey rating 1-2 / 3 | 25 / 10 |
| Two or more rework rounds on open tasks | 10 |
| Link request unanswered for over 2 days | 5 |

- **Delayed:** completion is 20 or more points behind the share of tasks already due.
- **At Risk:** score below 75, or any overdue compliance task.
- **On Track:** everything else.

An alert opens when a joiner is Delayed or At Risk. It also opens, whatever the band, for a survey rating of 1-2 or for two or more rework rounds. These alerts are for the manager. HR is not shown an alert that exists only because of a check-in it may not read. A confidential check-in never affects the manager's score, band or alerts.

These are starting values chosen for the prototype, not validated predictions. Review them against real outcomes before relying on them.

---

## 10. Bottlenecks & How the Design Handles Them

| Bottleneck | Design response |
| :--- | :--- |
| A joiner is blamed for a delay someone else caused | Every overdue task names who it is **currently waiting on** (reviewer, link provider or owner) |
| Reviews pile up with managers | Only job training and role shadowing need manager review; everything else completes directly |
| HR becomes a bottleneck for IT and compliance | HR gets one queue of items it must act on, separate from org-wide monitoring |
| Alert fatigue | One active alert per joiner; a resolved alert returns within 7 days only if a new signal appears |
| Two people update a task at once | The row is locked and its current state rechecked before changing |
| Double clicks and retries | `idempotency_keys`, plus unique constraints |
| Slow HR pages in a big company | `services/kept_pages.py` keeps each page until `audit_logs` or `idempotency_keys` grows. From 300 joiners, other people's changes may take 30 seconds to show; one's own show at once |
| Slow dashboards from per-joiner queries | Joiners' tasks loaded in one batch; indexes on manager, buddy, status and due date |
| AI slow, limited or down | Rules calculate all status; AI only explains it, so dashboards never wait for AI |
| No buddy assigned | Shown as a coverage gap; buddy tasks then wait on the manager |
