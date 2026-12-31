# Walkthrough

## The problem

Onboarding goes wrong quietly. A link never arrives, a laptop is late, a manager forgets a review, and everyone assumes the new joiner is slow. This product shows **what is stuck and who can unblock it**, and helps that person act.

## How it fits together

```mermaid
flowchart LR
    J[New joiner and buddy] --> API
    M[Hiring manager] --> API
    H[HR] --> API
    API[FastAPI: access rules, tasks, risk rules] --> DB[(One PostgreSQL database)]
    API --> AI[Groq, then Gemini, then rules]
```

Each role has its own dashboard, but there is only one set of records. Nothing is copied between dashboards, so a change by one person is what everyone else sees next.

## Demo script

Turn on `DEMO_CONTROLS` first. The sign-ins are in the [README](README.md).

1. **One change, three views.** As Sneha, open *Shadow Employee Request Handling*, choose **Start task**, then **Send for review** with a line on what was done. As Ananya (manager), open it under **Needs you** and choose **Approve**. Sneha, Ananya and Meera (HR) now all see the same, higher percentage.
2. **AI for the joiner.** As Sneha, choose **Ask a question** and type "What should I complete this week?" The answer comes from Sneha's own plan and shows its sources.
3. **AI for the manager.** As Ananya, open Sneha and choose **Offer support**. AI drafts a message and gives its reasons. Ananya edits and sends it.
4. **AI for HR.** As Meera, choose **Ask a question** and type "What HR interventions do you recommend this week?", then "Which department is slowest and why?" The answers say who to ask about what.
5. **The innovation: who is really causing the delay.**
   - **Departments** names the most common reason across the company, then the reasons in each department.
   - It also shows how each one has changed over time, why its steps are late, and **who they wait on**.
   - Open Sneha from **Candidates**. *Late steps* gives, for every step, why it is late, who it waits on and what to do.
   - Open the message for *Meet Your Buddy & Team Lunch*. It is written to the buddy. *Business Orientation* offers no message, because it waits on HR.

### Live changes

| Request | Where |
| :--- | :--- |
| Flag a missed POSH training | HR, **Demo controls**. The manager gets an alert. HR gets a draft to whoever the training waits on, or a task of its own if HR has not set a time |
| Negative Day 30 feedback | HR, **Demo controls**. In this sample the joiner shares the answer, so the manager sees it and a message is ready under HR's **To do** |
| A new Product employee | HR, **Demo controls**, or **Add candidate**. They get the Product plan |
| AI stops working | HR, **Demo controls**. Every AI feature still answers, using rules, and says so |

## The original part: delays are attributed fairly

Most tools show that a new joiner is behind. This one works out **whose turn it is**.

- **The cause is read from the record, never guessed.** No time set, work sent but not checked, a file not given, no buddy chosen: each has its own owner.
- **Work waiting on IT, a buddy, HR or a manager does not count against the joiner.**
- **The message follows the cause.** It goes to whoever can unblock the step. If that is HR, HR gets a task and nobody else is chased.
- **AI is held to the same rule.** An answer that sends HR to the wrong person is thrown away, and the next model or the rules answer instead.

## Beyond the brief

- **Reminders with human approval.** Rules find late work and any alert left unanswered, and prepare a message. HR reads it before it is sent.
- **Buddy tools** inside the employee dashboard: questions, free times and calls.
- **Missing links** become a request the manager can see, not a silent wait.
- **Sign-up links** take a new joiner from HR's form to their own plan.

## Main decisions

- **Rules decide, AI explains.** Risk levels, alerts and recommended actions come from rules that can be tested. AI puts them into words, and answers that do not match the records, or stop halfway, are thrown away. If one model cannot answer, the second is asked, and then rules.
- **Privacy is enforced by the API.** Joiners choose who reads a check-in: nobody, their manager and HR, or only HR in confidence. HR never receives a manager's feedback text or one-to-one notes. Group results appear only when at least 3 people have answered.
- **Late work stays visible.** Dates never move by themselves. A manager can move one with a reason, which is recorded.
- **HR is a role, not a department.** Someone who works in the HR department does not get HR access.
- **IT has no sign-in.** HR marks IT's steps as done.

## With another two days

1. Email or Slack delivery for messages. Sign-up links are already emailed.
2. Company sign-in (SSO) instead of passwords.
3. A calendar connection for buddy calls and one-to-ones.
4. A page that shows how a role's plan changed over time.
5. A set of saved questions that checks AI answer quality on every change.
