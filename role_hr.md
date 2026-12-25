# Role Specification: HR (People Operations & Compliance)

## 1. Role Purpose & Boundaries

**HR** oversees organisation-wide onboarding health, provisions new joiners with static role-based RACI templates, tracks compliance/overdue bottlenecks across departments, enforces privacy guardrails, and coordinates human-in-the-loop escalations with Managers.

* **What they own:** Provisioning joiners & mapping `manager_id`, org/dept KPIs, employee-wise & phase-wise completion tracking, overdue owner breakdowns (`joiner`, `manager`, `buddy`, `it`, `hr`), privacy-safe survey insights, AI executive summaries, and **Share Note with Manager** escalations.
* **What they do NOT control:** Silently altering a joiner's RACI template by YOE, bypassing RBAC to edit private manager-joiner coaching logs, or exposing raw identifying survey comments in small cohorts.

## 2. Core Features

1. **Organisation-Wide KPI Strip:** Active joiners, average completion %, `On Track` / `At Risk` / `Delayed` counts, overdue tasks by owner role, and Buddy assignment coverage.
2. **Provisioning & Assignment Panel:** `+ Add candidate` page (name, email, phone, role, start date, Manager, Buddy) with a live plan preview. It clones the template atomically, writes an audit entry and emails a one-time sign-up link.
3. **Employee-Wise & Phase-Wise Completion Table:** Searchable/filterable across `Pre-joining`, `Onboarding (D1–30)`, and `Post-onboarding (D31–90)` with a tracker page for each candidate: timeline, overdue steps, feedback and audit trail.
4. **Overdue Queue & Survey Insights:** Filters overdue activities by `owner_role` (highlighting Manager-owned or IT/compliance delays) and tracks pulse averages + low-rating alerts with cohort privacy aggregation.
5. **Department Trends & Risk Feed:** Completion/overdue comparisons by department, phase bottleneck bars, and escalation-worthy risks (unattended alerts, compliance misses like POSH, systemic blockers).
6. **AI Executive Summary & Interventions:** Grounded org/dept summaries with `Refresh Summary`, timestamps, fallback indicators, recommended HR actions, and **Share Note with Manager** (persisted to `hr_manager_notes` and `audit_logs`).
7. **Escalation Queue:** Drafts for overdue steps and low shared check-ins wait for HR to approve, edit or dismiss. Confidential check-ins are marked and never reach the manager.
8. **Templates:** HR views each role's plan with its RACI owners, and can add or edit steps for people added later.
9. **HR & IT Task Completion:** HR completes HR-owned tasks, records completion of IT-owned tasks (there is no IT login), and verifies compliance tasks such as POSH.

**Department is not a role.** Someone who works in the HR *department* (e.g., Rohan Gupta, Sneha Iyer, or manager Ananya Sharma) gets no HR *role* access. Only `users.role = hr` grants it, and nobody gets HR powers over their own onboarding.

## 3. Expected Outcomes

* **Audit & compliance readiness:** Mandatory trainings (e.g., POSH) and owner-attributed delays are visible without timeline tampering.
* **Systemic bottleneck detection:** HR spots process issues (e.g., IT access delays) rather than treating every delay as individual underperformance.
* **Governed escalation:** Shared notes create a traceable HR-to-Manager handoff.

## 4. Real-Life End-to-End Walkthrough

**Scenario:** *Meera Nair* (HR) oversees Engineering and Product onboarding at AceVector.

1. **Provisioning & Role Adaptation:** Meera adds *Ananya Rao* (`SDE-2`, Engineering, Manager: *Rohan*) and later *Devika Shah* (`Product`, Product org). The system assigns the static `SDE-2` and `Product` RACI templates atomically—no YOE-based plan rewriting.
2. **Compliance Flag (Live Walkthrough):** A **POSH Training** task crosses its due date for two Engineering joiners. HR's **Overdue Queue** flags `owner_role = joiner` (and `compliance = true`), while the AI summary proposes a human-approved reminder/escalation draft rather than auto-penalizing employees.
3. **Bottleneck Diagnosis:** HR asks the AI assistant *"Where are the onboarding bottlenecks?"* The response cites department rollups: Engineering has `60%` of its open blockers tagged `access_delay` (with evidence IDs and `requires_human_approval: true`).
4. **Cross-Role Escalation:** Seeing Ananya's unattended Day-14 risk and the staging DB delay, Meera clicks **Share Note with Manager** on Rohan's row (*"Confirming IT ticket #402 is prioritized; please log 1:1 follow-up"*). The note appears in Rohan's **HR Shared Notes** feed and is recorded in `audit_logs`.
5. **Privacy-Safe Review:** In a 2-person Product cohort, raw free-text survey comments are suppressed/aggregated so feedback cannot be deanonymized.