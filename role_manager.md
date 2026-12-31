# Role Specification: Hiring Manager

## 1. Role Purpose & Boundaries

The **Hiring Manager** is accountable for team readiness, unblocking assigned joiners, verifying key milestones, executing targeted support interventions, and responding to risk alerts within their RBAC scope.

* **What they own:** Viewing/managing only `manager_id`-scoped joiners, assigning/updating Buddies, setting/approving starter goals, attaching JIT links, reviewing/approving tasks, logging structured feedback, executing support interventions (`1:1`, extra KT/resources, buddy pairing, IT escalations), and resolving Risk Alerts.
* **What they do NOT see:** Check-ins that a joiner sent to HR only, or any sign that one exists, and the answers in check-ins sent without a name.
* **What they do NOT control:** Cross-manager employee records, mutating the base RACI template for YOE, silently erasing missed task dates, or issuing unilateral HR policy changes.

## 2. Core Features

1. **Overview (`/manager`), own joiners only:** three figures (average progress, overdue tasks, upcoming 1:1s), a **Needs you** list, **Who needs help**, and all joiners with their stage, progress and status. Each person who needs help comes with who their late steps wait on and one next action, such as "Set a time for Role Training". Rules choose it: first what only the manager can do, then who they can remind. There is no ranking.
2. **Needs you:** only work that a manager must do. Joiners waiting for a link or a review come first, then late work: add a link, review submitted work, finish an own task, choose a Buddy, plan a Day-15 or Day-30 1:1, mark a 1:1 as done. Links are pasted right in the list.
3. **Joiner page (`/manager/joiners/:id`):** the plan by phase with the owner of each task, check-ins the joiner shared, feedback and history. Check-ins sent without a name show only that they were sent. **Share files or links** gives the joiner several files and named links at once, for one step or the whole plan.
4. **Review & Status Controls:**
   * **Verify / Rework:** the joiner's note on what they did, and a link to the work if they added one, show above the buttons. `Approve` (`completed`) or `Request Changes` (`in_progress` with feedback).
   * **Compliance exception:** tasks such as POSH are verified by HR, so the manager can see but not approve or override them.
   * **Exception Overrides:** `Not Started` / `In Progress` / `Completed` requiring an explicit `override_reason` and writing an immutable `audit_logs` record.
5. **Links:** when a plan says the manager gives something for a step, such as a repository link, it asks them for it by name 3 days before it is due. The link then appears inside the joiner's task. Due dates move only through an explicit, logged extension on non-mandatory tasks.
   * **Sessions:** the manager sets the time and place of the sessions they are accountable for (role training, buddy lunch). A meeting without a review is marked as done by whoever held it, not by the joiner.
   * **They did not come:** when a session took place without the joiner, whoever held it says so. The time is cleared, a new one must be set, and the miss is counted.
   * **Reminders:** `Remind HR` or `Remind the buddy` on late work that someone else holds up, once a day. Only whoever the step waits on sees the reminder. "Raise it with IT or HR" in Offer support also reaches HR.
6. **1:1s:** plan, change the time, keep a private note, mark as done. HR sees only the date and status.
7. **Alerts (`/manager/escalations`):** one alert per joiner with its reasons and tasks, and a drafted message with the time of the records it used. The manager edits and sends it, or closes the alert with a reason. Rules write the draft when AI is not available. Nothing is sent by itself.
8. **HR Notes & Ask a question:** notes from HR, and an assistant that answers from the manager's own team only. Asked how to support someone, it always answers with actions, never only with what is late.

9. **Role Plans (only when HR asks):** Writes the draft steps for a new role, with optional AI ideas, and sends them to HR. A manager who cannot write it tells HR why, and HR asks someone else. HR publishes. Managers never change a published template or the company's own steps.
10. **90-day reviews (`/manager/reviews`):** from Day 90, one row for each joiner with facts from the plan: steps done, on time, late by them, approved first time, mandatory training, sessions, 1-to-1 and buddy calls. The manager adds `Very good`, `Good` or `Needs improvement` and one or two lines. Delays that others caused are shown apart. Private check-ins are never part of it. HR reads the review, the joiner does not. A review not yet written stays in **Needs you**.

11. **Feedback (`/manager/feedback`):** what their own joiners find hard, why we say so, what to do now and how to avoid it next time. The average shows from 3 answers. It never hints at a confidential check-in, and comments without a name go to HR only.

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