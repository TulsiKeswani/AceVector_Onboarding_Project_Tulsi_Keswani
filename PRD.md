# Product Requirements Document (PRD) — AceVector AI-Assisted Onboarding Platform

## 1. Executive Summary & Vision

**AceVector Onboarding** is an audit-safe, 3-role (**New Joiner / Employee**, **Hiring Manager**, and **HR**) onboarding platform designed to move beyond static checklists and generic chatbots. It combines **static, role-based RACI templates** with **evidence-backed AI triage, contextual task micro-guides, human-in-the-loop escalations, and closed-loop support interventions**—built inside a single shared database and realistic 5-day engineering scope.

---

## 2. Overall Project Outcomes & Success Expectations

| Outcome Area | What Success Looks Like | How It Is Proven in the Prototype |
| :--- | :--- | :--- |
| **Faster Time-to-First-Action** | New joiners stop wasting time searching for basic concepts or missing links. | Every task opens a **Contextual Micro-Guide** (*What to do*, *Required links*, *Who to ask*, *AI Explain Steps*, and 1-click *Request Link from Manager*). |
| **Audit & Compliance Integrity** | No silent calendar rewriting; missed tasks stay visible with immutable history. | Overdue tasks remain flagged in the backlog while future days unlock as scheduled; overrides, extensions, and interventions write to `audit_logs`. |
| **Exception-Driven Management** | Busy managers do not manually inspect every row to spot struggling joiners. | Deterministic risk engine surfaces **deduplicated Risk Alerts** with exact evidence (`overdue`, `rework`, `low pulse`) and 1-click `1:1 / Resource` actions. |
| **Org-Wide Bottleneck Visibility** | HR spots systemic delays (IT, Manager, Policy) without flooding managers with noise. | HR dashboard tracks phase-wise & owner-wise overdue counts, department trends, and pushes **HR Shared Notes** to managers. |
| **Trustworthy, Grounded AI** | AI never invents policy, never makes punitive auto-decisions, and never shows a blank screen. | Strict JSON contracts, `evidence_ids`, `requires_human_approval: true`, and deterministic rule-based fallbacks on timeout/429. |
| **Psychological Safety** | Mentorship and progress tracking avoid public peer shaming. | Personal pace baselines and readiness bands replace public intern leaderboards. |

---

## 3. Product Guardrails (Explicit Non-Goals)

1. **No YOE-based plan rewriting:** Plans are one-time, role-based static RACI templates assigned at Day 0, one per designation (see `architecture.md` §4.1).
2. **No silent calendar shifting:** Missed Day-1 tasks do not overwrite Day-2 tasks; they stay red/overdue in the backlog.
3. **No 4th portal (Buddy Portal):** Buddies are existing employees; Q&A and availability slot booking live inside the Employee dashboard (`My Buddies`).
4. **No autonomous escalations or auto-PIP:** AI proposes nudges, escalations, and interventions; humans approve consequential actions.
5. **No heavy chat/WebSocket infrastructure:** DB-backed Q&A, polling/refresh, and idempotent REST APIs satisfy the V1 prototype.

---

## 4. Consolidated Feature Scope by Role

### A. New Joiner / Employee (+ Embedded Buddy Section)
* **Top Pace & Phase Header:** Current day (`D1–90`), phase pills (`Pre-joining`, `Onboarding D1–30`, `Post-onboarding D31–90`), personal pace vs. baseline, and AI Backlog Guard.
* **Onboarding Timeline & Tasks:** Actionable tasks (`not_started` / `in_progress` / `submitted` / `completed`; only tasks marked `requires_review` pass through `submitted`) + red overdue backlog banner + read-only `Waiting on Manager` badges for Manager-owned (`R`/`A`) milestones.
* **Contextual Task Drawer:** Plain-language task summary, required links, RACI owner tags, **AI Explain Steps**, and **Request Link from Manager** for missing JIT slots.
* **Support, Buddy & Feedback Hub:** Manager interventions (`1:1`, extra KT/resources), HR notes **only when HR explicitly shares them with the joiner** (`Got it` acknowledgment), **Buddy Q&A**, and **Schedule Buddy Call** slot picker.
* **Docs, Policies & Resources:** Role-scoped compliance docs + clearly tagged Manager-allocated support resources.
* **Document notice:** Before the first upload of joining papers, the joiner reads why they are needed, who can open them and when they are deleted.
* **Pulse Surveys:** Phase check-ins (`Day 7`, `Day 14`, `Day 30`, `Day 60`, `Day 90`) with `1..5` rating, blocker tag, and comment.
* **Scoped AI Assistant:** Answers *"What should I complete this week?"* with task/doc citations and deep links.
* **Embedded `My Buddies` (Conditional):** Shown only when assigned as a `buddy_id`; includes Q&A replies, availability slots, and call accept/reschedule controls.

### B. Hiring Manager
* **RBAC-Scoped Joiners Roster:** Shows only assigned joiners (`manager_id`), phase, completion %, milestone status, and `Buddy Missing` alerts.
* **Joiner Page:** Tasks by phase with their owner, shared check-ins, 1:1s with private notes, feedback, and audit timeline.
* **Overdue & Manager-Owned (`R`/`A`) Queue:** Separates joiner delays from manager-owned milestones (*Day-15 1:1*, *Approve Starter Goal*).
* **Review Queue & Status Controls:** `Approve` (`completed`) or `Request Changes` (`in_progress` with feedback); exception overrides require `override_reason` + audit log.
* **JIT Link Attachment & Explicit Extensions:** 1-click link attachment for tasks whose plan says the manager or HR gives something; audit-logged extensions for non-compliance tasks.
* **Support / Intervention Modal:** Allocates `one_on_one`, `resource`, `buddy_pairing`, or `escalation` without altering the base RACI template.
* **Deduplicated Risk Alerts Tab:** `Open` -> `Support Sent` -> `Resolved` lifecycle with `1-Click` actions and human-approved escalation proposals.
* **AI Insights & HR Shared Notes:** Answers *"Who needs attention?"* with evidence chips and displays HR-to-Manager notes.

### C. HR Team
* **Home (one screen):** AI daily brief first, then four numbers, the three most urgent things for HR, how joiners feel, and where people are. HR can add more cards. Long lists open in a paged pop-up. **90-day reviews** on the Candidates page shows what each manager thinks once the 90 days are over. There is no score and no rank.
* **Provisioning & Assignment (`+ Add New Joiner`):** Assigns static role-based RACI template + `manager_id` inside one DB transaction and emails a one-time sign-up link.
* **Employee-wise & Phase-wise Table:** Searchable/filterable across Pre-joining, Onboarding, and Post-onboarding with Drill-down Drawer.
* **Global Overdue Queue & Survey Sentiment:** Filterable by `owner_role` (Joiner vs. Manager vs. IT/HR) with privacy-safe cohort/dept pulse aggregates.
* **Departments:** Which departments are behind, whether they are slipping, why their steps are late and who they wait on. Reasons come from each step's own record and open exactly those steps. A graph of done against planned comes first.
* **Remove, restore and new password link:** HR can stop someone's access at any time with a reason, bring them back, and send a new password link. Nothing in the record is deleted.
* **Settings:** How long joining papers are kept (30, 90 or 180 days), and one reminder email a day, which is off until HR turns it on.
* **How people are:** On Home, how many people are in pre-boarding, onboarding and post-boarding, and the average check-in score, with a link to **Feedback**: what joiners find hard, what to do now and how to avoid it next time. HR also reads what joiners wrote without their name, in groups from at least 3 people. Managers have the same page for their own team, without those comments.
* **AI Daily Brief & `Share Note with Manager`:** The few things that matter most across all of onboarding, most urgent first: messages to approve, access, training, departments that are behind, and trend. Each sentence is tied to live facts, and direct note push to managers.

---

### D. Required Demo Dataset (from the challenge brief)

The seed data uses these five joiners. With the full 22-step plan their progress is the nearest whole step: 77, 45, 91, 36 and 59 percent. Ria's story in section 5 is illustrative only and is not seeded.

| Joiner | Department | Designation | Manager | Progress | Scenario |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Aarav Mehta | Technology | Software Engineer | Rahul Verma | 75% | Technical training completed; manager feedback pending |
| Priya Nair | Technology | Product Engineer | Neha Kapoor | 45% | Job training and role shadowing in progress |
| Rohan Gupta | HR | Talent Acquisition Associate | Ananya Sharma | 90% | 90-day milestone review approaching |
| Sneha Iyer | HR | People Operations Associate | Ananya Sharma | 35% | POSH training and business orientation pending |
| Kabir Malhotra | Customer Success | Customer Success Associate | Vikram Singh | 60% | Training completed; functional business overview pending |

---

## 5. End-to-End Real-Life Example: Ria's Onboarding Journey (Day 0 to Day 90)

**Cast:**
* **Ria Verma** — New Joiner (`SDE-2`, Backend Engineering), Joining Date: **Monday, Day 1**.
* **Rohan Kulkarni** — Hiring Manager (Engineering).
* **Vikram Sen** — Onboarding Buddy (Existing Senior SDE, uses his own Employee dashboard).
* **Meera Nair** — HR Partner.

### Step 1: Day 0 — HR Provisions Ria (Static Template, Zero Manual Rebuilding)
1. **HR (Meera)** opens the HR Dashboard, clicks **`+ Add New Joiner`**, enters Ria's details, selects `Role: SDE-2`, `Department: Engineering`, and assigns `Manager: Rohan Kulkarni`.
2. In **one atomic DB transaction**, the system assigns the static **`SDE-2` RACI template** (Pre-joining → Day 90), creates Ria's `task_instances`, sets fixed `due_date`s, and logs the action in `audit_logs`.
3. **Manager (Rohan)** immediately sees Ria in his roster with a **`Buddy Missing`** flag and assigns **Vikram Sen**.
4. **HR** sees Buddy Assignment Coverage update to `100%` on the top KPI strip.

### Step 2: Day 1 — Ria's First Day & Overdue Backlog (No Silent Calendar Rewrite)
1. **Ria** logs into her Employee Dashboard and sees her **Pre-joining → Day 90 Timeline** with 6 Day-1 tasks (e.g., *Laptop/VPN Check*, *POSH Training*, *Repo Setup*, *Read Engineering Handbook*, *Meet Buddy*, *Local Service Run*).
2. By end of Day 1, Ria completes **4 of 6 tasks**. Two tasks remain incomplete (*Local Service Run* and *POSH Training*).
3. **On Day 2 morning:** All 6 Day-2 tasks **still unlock on schedule**. The 2 missed Day-1 tasks stay flagged in a **Red Overdue / Backlog Banner**—nothing is silently shifted or erased.
4. The **AI Backlog Guard** nudges Ria: *"Clear your 2 overdue tasks first (start with mandatory POSH Training) before optional Day-2 reading."*

### Step 3: Day 4 — Missing Link Friction Solved via Micro-Guide & JIT Request
1. Ria opens the Day-4 task **`Shadow First PR Review`**.
2. Instead of Googling "what is a PR review?", she reads the **Contextual Task Drawer**:
   * **What to do:** Plain-language 2-line explanation of checking code for readability, bugs, and edge cases.
   * **Who to ask:** `Buddy: Vikram Sen` (code doubts) | `Manager: Rohan` (PR link).
   * **Required Link:** Shows `external_link: null` (*"Not attached yet"*).
3. Ria clicks **`Request Link from Manager`** (`Idempotency-Key` protected).
4. **Rohan** sees the request in his **JIT Unblock Queue**, pastes the real GitHub PR URL, and clicks Save. Ria gets the link immediately; the audit log records the unblock timestamp.

### Step 4: Day 6 — Mentorship Without a 4th Portal (Embedded Buddy)
1. Ria is still unsure about repo lint rules. Inside her **Support, Buddy & Feedback Hub**, she posts a question in **Buddy Q&A** and books **Thu 11:30 AM** from **Vikram's published slots**.
2. **Vikram** opens his regular Employee dashboard, sees the conditional **`My Buddies`** section, confirms the call slot, and replies to Ria's lint question directly.

### Step 5: Day 14 — Early Warning Signal, Risk Alert & Targeted Intervention
1. Ria's overdue backlog hits 2 tasks, and she submits her **Day 14 Pulse Survey** with **`2/5` stars** and blocker tag **`access_delay`** (*"Staging DB access is still slow, falling behind on API tasks"*).
2. The deterministic **Risk Engine** triggers **one deduplicated Red Alert** in **Rohan's Risk Alerts tab**:
   * *Who:* Ria Verma | *Signals:* `pulse_low (2/5)`, `overdue_count (2)`, `access_delay`.
   * *AI Proposal:* Schedule a 30-min 1:1, share Backend Testing KT doc, and check staging DB ticket.
3. **Rohan** does not rewrite Ria's `SDE-2` plan. He clicks **`Offer Support`** -> schedules a **1:1 Coaching Session**, attaches a **Backend KT Doc**, and adds a message (*"Let's debug this together tomorrow at 4 PM"*). The alert moves to `support_sent`.
4. **Ria** sees the highlighted **Support & Resources from Manager** card on her dashboard and clicks **`Got it`** (`acknowledged`).

### Step 6: Day 15 — Manager-Owned (`R`/`A`) Milestone & HR Org Visibility
1. Ria sees *Conduct Day-15 1:1* as a read-only badge (`Waiting on Manager`).
2. After the call, **Rohan** marks the milestone `completed` and resolves Ria's Risk Alert with a resolution note.
3. Meanwhile, **HR (Meera)** views the **HR Dashboard**:
   * She does *not* get spammed with task-level nags, because Rohan already handled Ria's alert.
   * However, her **AI Executive Summary** spots a department pattern: *"Engineering has 60% of delays tied to `access_delay` (3 joiners affected). Proposed action: shift IT staging access SLA 72 hrs pre-joining."*
   * Meera clicks **`Share Note with Manager`** to inform Rohan that IT has escalated staging DB latency.

### Step 7: Day 30 → Day 90 — Verification, Growth & Readiness
1. Over Days 30–90, Ria completes her milestones, clears her backlog, and submits higher **Day 30 (`4/5`)** and **Day 60 (`5/5`)** pulse check-ins.
2. **Rohan** approves her Day-30 and Day-90 goals from his **Review Queue** (with audit logs).
3. **HR** sees Engineering's onboarding health move back to **On Track**, closing the full **Provision → Execute → Unblock → Detect → Intervene → Learn** loop.

---

## 6. Acceptance Criteria & Live Walkthrough Readiness

The prototype is considered demo-ready when:
1. All 3 dashboards read/write against the **same PostgreSQL database** with enforced RBAC scoping.
2. Hidden/Dev-only **Demo Controls** can trigger live change requests in seconds:
   * Flag a missed **POSH training** (overdue + proposed escalation).
   * Inject **negative Day-30 feedback** (Manager Risk Alert + HR dept rollup).
   * Provision a **Product** employee (new joiner on the static `Product` template; HR can also move an existing joiner to another role's template, which keeps finished work and due dates).
   * Simulate **AI outage/429** (proves deterministic rule-based fallback with zero blank screens).
3. A fresh clone with `.env.example`, pinned dependencies, `docker-compose.yml`, and idempotent `seed.py` boots end-to-end without undocumented manual steps.