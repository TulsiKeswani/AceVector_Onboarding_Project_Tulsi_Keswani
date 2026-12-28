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

1. **One change, three views.** As Sneha, start and complete *Business Orientation*. Progress goes up by one step. Sign in as Ananya (manager) and Meera (HR) to see the same figure.
2. **AI for the joiner.** As Sneha, ask "What should I complete this week?" The answer links to real tasks on Sneha's own plan.
3. **AI for the manager.** As Ananya, open Sneha and choose **Offer support**, then ask for a suggestion. The draft explains its reasons. Ananya edits and sends it.
4. **AI for HR.** As Meera, choose **Write a summary**, then ask "Where are the onboarding bottlenecks?"
5. **The innovation.** Open **Notes**. The platform has found what is stuck, who owns it and what to say. Nothing is sent until HR reviews it.

### Live changes

| Request | Where |
| :--- | :--- |
| Flag a missed POSH training | HR, **Demo controls**. The manager gets an alert. HR gets a draft to whoever the training waits on, or a task of its own if HR has not set a time |
| Negative Day 30 feedback | HR, **Demo controls**. The manager sees the answer. HR only sees that support is suggested |
| A new Product employee | HR, **Demo controls**, or **Add new joiner**. They get the Product plan |
| AI stops working | HR, **Demo controls**. Every AI feature still answers, using rules, and says so |

## Beyond the brief

- **Reminders with human approval.** Rules find late work, its owner and any alert left unanswered, and prepare a note for HR to send.
- **Delays are attributed fairly.** Work waiting on IT, a buddy or a manager does not count against the joiner.
- **Buddy tools** inside the employee dashboard: questions, free times and calls.
- **Missing links** become a request the manager can see, not a silent wait.
- **Sign-up links** take a new joiner from HR's form to their own plan.

## Main decisions

- **Rules decide, AI explains.** Risk levels, alerts and recommended actions come from rules that can be tested. AI puts them into words, and answers that do not match the records are thrown away.
- **Privacy is enforced by the API.** HR never receives feedback text, survey comments or anyone's individual rating. Group results appear only when at least 3 people have answered.
- **Late work stays visible.** Dates never move by themselves. A manager can move one with a reason, which is recorded.
- **HR is a role, not a department.** Someone who works in the HR department does not get HR access.
- **IT has no sign-in.** HR marks IT's steps as done.

## With another two days

1. Email or Slack delivery for sign-up links and notes.
2. Company sign-in (SSO) instead of passwords.
3. A calendar connection for buddy calls and one-to-ones.
4. A page that shows how a role's plan changed over time.
5. A set of saved questions that checks AI answer quality on every change.
