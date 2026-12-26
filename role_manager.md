# Role Specification: Hiring Manager

## 1. Role Purpose & Boundaries

The **Hiring Manager** is accountable for team readiness, unblocking assigned joiners, verifying key milestones, executing targeted support interventions, and responding to risk alerts within their RBAC scope.

* **What they own:** Viewing/managing only `manager_id`-scoped joiners, assigning/updating Buddies, setting/approving starter goals, attaching JIT links, reviewing/approving tasks, logging structured feedback, executing support interventions (`1:1`, extra KT/resources, buddy pairing, IT escalations), and resolving Risk Alerts.
* **What they do NOT see:** Check-ins that a joiner sent to HR only.
* **What they do NOT control:** Cross-manager employee records, mutating the base RACI template for YOE, silently erasing missed task dates, or issuing unilateral HR policy changes.

## 2. Core Features

1. **Assigned Joiners Roster (RBAC Scoped):** Lists assigned joiners with phase, completion %, milestone status, and Buddy assignment flags (`Assign Buddy` if missing).
2. **Drill-Down Drawer:** Shows an individual joiner's tasks, overdue backlog, JIT link requests, pulse history, intervention log, and audit timeline.
3. **Pending, Overdue & Manager-Owned (`R`/`A`) Queue:** Separates joiner overdue items from tasks where the Manager is `R` or `A` (e.g., *Day-15 1:1*, *Approve Starter Goal*).
4. **Review Queue & Status Controls:**
   * **Verify / Rework:** `Approve` (`completed`) or `Request Changes` (`in_progress` with feedback).
   * **Compliance exception:** tasks such as POSH are verified by HR, so the manager can see but not approve or override them.
   * **Exception Overrides:** `Not Started` / `In Progress` / `Completed` requiring an explicit `override_reason` and writing an immutable `audit_logs` record.
5. **JIT Link Attachment & Optional Extension:** 1-click link attachment for `is_dynamic_slot` tasks; explicit, audit-logged due-date extension only for eligible non-compliance tasks.
6. **Support / Intervention Modal:** Allocates `one_on_one`, `resource`, `buddy_pairing`, or `escalation` with optional link/slot and message—without rewriting the static RACI plan.
7. **Risk Alerts Tab (Deduplicated):** Surfaces high-signal alerts (overdue spikes, compliance slippage, rework loops, low pulse ratings) with `Open` -> `Support Sent` -> `Resolved` states and `1-Click` actions.
8. **AI Insights & HR Shared Notes Feed:** Answers *"Who needs attention?"* with evidence IDs, proposed escalations (human-approved), and HR-to-Manager notes.

9. **Role Plans (only when HR asks):** Writes the draft steps for a new role, with optional AI ideas, and sends them to HR. HR publishes. Managers never change a published template or the company's own steps.

## 3. Expected Outcomes

* **Exception-driven focus:** Busy managers do not need to manually audit every checklist row to catch struggling joiners.
* **Closed recovery loops:** Alerts stay active until an intervention or documented resolution is recorded.
* **Defensible verification:** Final completion and overrides carry actor IDs, timestamps, and reasons.

## 4. Real-Life End-to-End Walkthrough

**Scenario:** *Rohan Kulkarni* manages **Ananya Rao** (SDE-2) and **Kabir Joshi** (SDE-1).

1. **Provisioning Check:** HR provisions Ananya; Rohan sees her in his roster with a `Buddy Missing` flag and assigns *Vikram Sen*.
2. **JIT Unblock & Review:** Rohan sees Ananya's **Request Link from Manager** on *Shadow First PR Review*. He pastes the GitHub PR URL (`https://...` validated), saving both the link and an audit entry. Later, Ananya submits a starter task; Rohan reviews and clicks **Request Changes** with a short note (*"Add unit test for null payload"*).
3. **Red Alert & Targeted Intervention:** On Day 14, a deduplicated **Risk Alert** appears in Rohan's Risk Alerts tab: **Ananya Rao | 2/5 Pulse | 2 Overdue Tasks | Signals: `pulse_low`, `backlog_age`**. AI proposes a 1:1 and KT doc. Rohan clicks **Offer Support**, schedules a 30-min 1:1, attaches a backend testing guide, and adds *"Let's walk through the PR together tomorrow."* The alert moves to `support_sent`.
4. **Manager-Owned Milestone & HR Note:** HR shares a note (*"IT confirmed staging DB latency is resolved"*). Rohan conducts the **Day-15 1:1**, marks the `R`/`A` milestone `completed`, and resolves the alert with a resolution note.
5. **AI Triage Query:** Rohan asks the AI assistant *"Who needs attention?"* and gets a grounded summary citing Ananya's resolved intervention and Kabir's pending *Approve Starter Goal* task.