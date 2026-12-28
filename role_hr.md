# Role Specification: HR (People Operations & Compliance)

## 1. Role Purpose & Boundaries

**HR** oversees organisation-wide onboarding health, provisions new joiners with static role-based RACI templates, tracks compliance/overdue bottlenecks across departments, enforces privacy guardrails, and coordinates human-in-the-loop escalations with Managers.

* **What they own:** Provisioning joiners & mapping `manager_id`, org/dept KPIs, employee-wise & phase-wise completion tracking, overdue owner breakdowns (`joiner`, `manager`, `buddy`, `it`, `hr`), privacy-safe survey insights, AI executive summaries, and **Share Note with Manager** escalations.
* **What they do NOT control:** Silently altering a joiner's RACI template by YOE, bypassing RBAC to edit private manager-joiner coaching logs, or exposing raw identifying survey comments in small cohorts.

## 2. Core Features

1. **Home, Today in One Minute:** The first screen, in order of urgency: an AI brief, four key figures (on track, late mandatory training, missed sessions, late steps), then **Needs you**, **Who needs help** and **Next 7 days**. Each list shows its three most urgent rows. **View complete list** (or **View details** for a short one) opens a pop-up with search and adjustable pages, so 5 or 500 people fit the same page. Each row leads to where HR can act. **Needs you** also asks HR to set a time for orientation, workspace setup and mandatory training 3 days before they are due, and shows managers' reminders and requests for help.
   * **How candidates are doing** comes next, before the charts: each role with its people and photos, steps done and due, and whoever needs the most help first. It is for HR only, so it is not a leaderboard: joiners and managers never see it, and nobody gets a rank.
   * **The score (0 to 100) is not a count of finished steps.** It compares people with their own plan up to today: only their own steps count, harder steps count for more, late work counts for half, waiting on someone else never lowers it, and a short record is pulled towards the middle. It starts on day 7.
   * **Photos** are added by HR on the candidate page. The browser shrinks them first, and only HR can open them.
2. **Provisioning & Assignment Panel:** `+ Add candidate` page (name, email, phone, role, start date, Manager, Buddy) with a live plan preview. It clones the template atomically, writes an audit entry and emails a one-time sign-up link.
3. **Employee-Wise & Phase-Wise Completion Table:** Searchable/filterable across `Pre-joining`, `Onboarding (D1–30)`, and `Post-onboarding (D31–90)` with a tracker page for each candidate: timeline, overdue steps, feedback and audit trail.
4. **Overdue Queue & Survey Insights:** Filters overdue activities by `owner_role` (highlighting Manager-owned or IT/compliance delays) and tracks pulse averages + low-rating alerts with cohort privacy aggregation.
5. **Look Deeper (below the first screen of Home):** Trends for reviews: done against planned, late steps by department, where joiners are in their 90 days, and check-in averages (hidden below 3 answers).
6. **AI Daily Brief & Interventions:** At most five plain bullets on what matters most across all of onboarding, most urgent first and never about one person: low check-ins, joiners who cannot sign in, escalations waiting for approval, late mandatory training, departments that are behind, a slipping trend, blockers and missed support. An area with no problem is left out. Rules find and rank the issues, and AI writes one sentence for each. Each sentence is checked against the facts it cites. One that strays is replaced by the plain fact, and rules write the whole brief if AI is down. Shows its facts, its time and whether AI wrote it. Names and confidential check-ins never reach the AI. HR can also **Share Note with Manager** (persisted to `hr_manager_notes` and `audit_logs`).
7. **Escalation Queue:** Drafts for overdue steps and low shared check-ins wait for HR to approve, edit or dismiss. Confidential check-ins and private messages from joiners are marked and never reach the manager. Opening one is recorded. HR can also **schedule a call** with a joiner, from here or from the candidate page. The joiner sees it under Upcoming meetings, and the manager is never told. Each card names who a message is from and who it goes to. **A message about late steps goes only to the person those steps wait on** (the joiner, manager or buddy), and names only their steps. If a step moves to someone else first, the draft closes and cannot be sent. Steps that wait on HR or IT create no message: they are HR's own work, listed under **Needs you** and **Work**.
8. **Templates:** HR views each role's plan with its RACI owners, and can add or edit steps for people added later. Each step also says what the joiner uploads and what they get: the same file or link for everyone, added once, or something the manager or HR gives each joiner. The form shows in plain words what will happen by itself, and HR's Home then says "Attach for them" 3 days before. For a new role, HR creates a draft, writes it with AI step ideas or hands it to a hiring manager, then checks and publishes it. Managers are listed with the most suitable and least busy first. If one cannot write it, HR reads why and asks someone else. A step can name documents the joiner must upload, which HR or the accountable person then checks. **Company documents** holds what is the same for every role, such as policies: HR adds, replaces or removes each one once, and every joiner has the current version.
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