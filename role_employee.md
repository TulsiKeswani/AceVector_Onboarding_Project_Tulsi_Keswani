# Role Specification: New Joiner / Employee (with Embedded Buddy Mentorship)

## 1. Role Purpose & Boundaries

The **New Joiner / Employee** owns day-to-day execution of their assigned, static role-based RACI onboarding plan from Pre-joining through Day 90.

* **What they own:** Task progress (`not_started` -> `in_progress` -> `completed`, or -> `submitted` when the task requires review), reading contextual task micro-guides, requesting missing Just-in-Time (JIT) links, submitting pulse surveys, acknowledging support/interventions, and asking scoped questions or booking calls with their Buddy.
* **What they do NOT control:** Rewriting the RACI template, silently shifting due dates, approving their own review-gated tasks, viewing peer rankings/leaderboards, or accessing other employees' data.
* **Embedded Buddy boundary:** A Buddy is an existing employee—not a 4th portal. When a logged-in employee is assigned as `buddy_id` for a joiner, a scoped `My Buddies` section appears inside their existing Employee dashboard. What HR writes to a buddy about their own late step appears there too.

## 2. Core Features

**One bar at the top** holds every page in a centred capsule: Home, Resources, Manager, Buddy, HR and Check-ins. A red number shows how much is new on each, until the joiner opens it. There is no side menu.

**Home, built for a first visit:** progress, then **Today's tasks** (what is due and what was started), **Upcoming meetings** and **Overdue tasks**. Upcoming meetings puts sessions from the plan, one-to-ones, buddy calls and calls with HR in one list, soonest first, each with its date, time, place, what it is about and who planned it. It moves above the tasks on the day of a meeting. Each late step says how to finish it. When someone else is holding it up, one button opens a message to them with the words filled in, and the joiner sends it. A numbered list of what is new follows.

**90-day plan, on its own page:** **View your 90-day plan** on Home opens every step, grouped by day (`Before joining`, `Day 1–7`, `8–15`, `16–30`, `31–60`, `61–90`) with status, due date, who does it, and red for overdue. Each part says how much of it is done, such as "3 of 7 done". Tabs with counts show **All**, **Not started**, **In progress** (including work sent for review) or **Completed**. **View in table** shows the same steps in a table: each step with its date and status, who does it, who manages it (the person to report to) and every file or link attached, or who still has to add it.

**Guided tour:** On the first visit a short tour points at each real part of the page and says what a manager, a buddy and HR are for. Where AI helps (questions, and guides for steps that a manager or HR made), it says what the AI does and how to use it. It can be stopped at any time and seen again with **Show me around**.

1. **Top Pace & Phase Header (No Leaderboard):** Displays joining date, current day/phase (`Pre-joining`, `Onboarding D1–30`, `Post-onboarding D31–90`), completion %, personal pace vs. expected baseline, and an AI Backlog Guard brief.
2. **Onboarding Timeline & Tasks Tab:**
   * Shows scheduled tasks alongside a **Red Overdue / Backlog Banner** (missed tasks stay flagged; future days are never silently rewritten).
   * Distinguishes joiner-actionable tasks from **Manager-owned (`R`/`A`) milestones** (e.g., *Day-15 1:1*, *Goal Approval*), which render read-only as `Waiting on Manager`.
3. **Contextual Task Drawer (Micro-Guide):**
   * Plain-language summary (*What to do*), required links/resources, **RACI contact tags** (*Who to ask*), a **full beginner's guide** shown straight away (what this is, how to do it in steps that can be ticked off, difficult words, an example to copy, and when it is done), and the link the step needs. A meeting has no finish button for the joiner: whoever held it marks it as done. **What you get** on a step lists its files and links, and who still has to give the rest. The manager or HR is asked for it by itself 3 days before the step is due, and the joiner can ask sooner. Tasks that need approval are sent with a short note on what was done, an optional link and optional files. A step can also name the documents it needs, such as identity proof: the joiner uploads each one and sends them, and whoever is accountable checks them. If changes are asked for, the feedback and the earlier note are there to edit and send again. Sessions show when and where they are, and today's and tomorrow's appear at the top of the journey.
4. **Support, Buddy & Feedback Hub Tab:**
   * Manager & Buddy cards, Manager interventions (`1:1`, extra KT/resources, feedback notes, each saying which task it is about and what was sent), and HR notes that HR explicitly shared with the joiner, with `Acknowledge / Got it` toggles.
   * **Buddy Q&A** (`Ask Buddy`) and **Schedule Buddy Call** slot picker against the Buddy's published availability.
5. **Docs, Policies & Resources Tab:** Role-scoped compliance/handbook docs, the company documents HR keeps for every role, plus a clearly tagged section for Manager-allocated support resources.
   * **Joining papers:** before the first upload, a short notice says why they are needed, who can open them and when the files are deleted. The joiner ticks "I have read this."
6. **Pulse Surveys Tab:** Phase check-ins (`Day 7`, `Day 14`, `Day 30`, `Day 60`, `Day 90`) with `1..5` rating, blocker tag, and comment. The joiner chooses who reads each one: manager and HR, HR only, or HR without their name.
   * **Message HR privately** (Support tab): works on any day, not only at a check-in. Only HR can read it, and the joiner sees who answered.
7. **Scoped AI Assistant Drawer:** Answers *"What should I complete this week?"*, cites task/doc evidence, and triggers deep links (e.g., open task drawer, request link, book buddy call). Work that was sent back comes with "read the feedback, then send it again", and a task due later is never called due this week. It also tells them the feedback that was shared with them. The words of that feedback are filled in by the platform and never go to the AI.
8. **Embedded `My Buddies` Block (Conditional):** Visible only when the employee has assigned joiners; shows name, designation, current day and buddy-owned tasks only (no ratings, feedback, alerts or overall progress), Q&A reply box, availability slot editor, and call accept/reschedule controls.

## 3. Expected Outcomes

* **Faster time-to-first-action:** Freshers do not waste hours searching external sites for basic concepts like PR reviews.
* **Zero silent blockers:** Missing JIT links become structured `link_requested` signals with audit timestamps.
* **Audit & psychological safety:** Backlog visibility preserves compliance integrity without public peer shaming.

## 4. Real-Life End-to-End Walkthrough

**Scenario:** *Ananya Rao* joins AceVector as an **SDE-2** (Backend) on **2026-01-12**. Her static `SDE-2` RACI template is assigned at provisioning; *Vikram Sen* (Senior SDE) is her Buddy, and *Rohan Kulkarni* is her Manager.

1. **Day 1 — Overdue Backlog Without Calendar Rewrite:** Ananya finishes 4 of 6 Day-1 tasks; 2 tasks remain incomplete. On Day 2, all 6 Day-2 tasks still unlock as scheduled, while the 2 Day-1 tasks remain flagged in the **Overdue / Backlog** queue with an AI Backlog Guard nudge (*"Clear the 2 overdue items before starting optional reading"*).
2. **Day 6 — PR Review Micro-Guide & JIT Link Request:** Ananya opens *Shadow First PR Review*. The summary explains PR reviews in plain language, lists *Vikram Sen* as the code contact, and shows `external_link: null`. She clicks **Request Link from Manager** (`Idempotency-Key` protected). A single request is logged and surfaced to Rohan.
3. **Day 8 — Buddy Q&A & Slot Booking:** Unsure about repo lint rules, Ananya posts a scoped question in **Buddy Q&A** and books **Thu 11:30 AM** from Vikram's open slots (`buddy_calls` -> `pending`). Vikram confirms it inside his own Employee dashboard (`My Buddies`).
4. **Day 14 — Low Pulse & Support Recovery:** Rohan attaches the PR link (task moves to `in_progress`). Ananya submits a **Day 14 Pulse** with rating `2/5` and blocker `access_delay`. Later that day, Rohan triggers a **1:1 Coaching Session + KT Doc** intervention; Ananya sees it in her Support Hub and clicks **Got it** (`acknowledged`, audit-logged).
5. **Day 15 — Manager-Owned Milestone:** *Conduct Day-15 1:1* shows `Waiting on Manager` (read-only for Ananya) until Rohan completes it and syncs the shared DB.