# Walkthrough

What the product does, how to try it, and why it was built this way.

## The problem

Onboarding goes wrong quietly.

- A link never arrives, a laptop is late, or a manager forgets a review.
- Everyone thinks the new joiner is slow.
- HR finds out when it is too late to help.

This product shows **what is stuck, why, and who can fix it**.

## How the system works

```mermaid
flowchart LR
    J[New joiner and buddy] --> API
    M[Hiring manager] --> API
    H[HR] --> API
    API[One API: checks access, runs the rules] --> DB[(One database)]
    API --> AI[AI: Groq, then Gemini, then rules]
```

1. HR adds a joiner. They get the 90-day plan for their role and a private sign-up link by email.
2. The joiner does each step. The manager or HR checks the work.
3. When a step is late, the system works out who it is waiting on.
4. A message to that person is prepared. HR or the manager reads it, then sends it.

There is only one set of records, so a change by one person is what everyone else sees next.

## Demo script

It takes about 5 minutes. Choose a sample account on the sign-in page. No password is needed.

The sample data is shared. If someone has already done a step, use another open one.

### 1. New joiner: Sneha

- **See whose turn it is.** Look at *Overdue tasks* on Home. It says how many steps Sneha has to finish, and how many are late because of someone else.
- **Do a step.** Choose **View your 90-day plan** and open *Shadow Employee Request Handling*. Choose **Start task**, then **Send for review**. Write one line about it and send it.
- **Ask AI.** Choose **Ask** and type "What should I complete this week?" The answer comes from Sneha's own plan.

### 2. Hiring manager: Ananya

- **Check the work.** Sneha's step is under **Needs you**. Open it and choose **Approve**. Sneha's progress goes up for everyone.
- **Offer help.** On Sneha's page choose **Offer support**. AI writes a message from Sneha's records. Ananya can edit it before sending.

### 3. HR: Meera

- **See the company.** Home shows who is on track, what is late and what needs HR.
- **Find the cause.** **Departments** shows why steps are late and who they wait on.
- **Fix it.** **To do** has one ready message for each person. Nothing is sent until HR approves it.
- **Ask AI.** Choose **Ask** and type "Which department is slowest and why?"

### Live changes

In HR, open **Demo controls**.

| Change | What happens |
| :--- | :--- |
| A joiner misses POSH training | The manager gets an alert, and HR gets a message or a task |
| Negative Day 30 feedback | The manager sees it if the joiner shared it, and HR gets a message to approve |
| A new Product employee | They get the Product plan |
| AI stops working | Built-in rules answer instead, so no screen is empty |

## The original part: delays are attributed fairly

Most tools only say that a joiner is behind. This one works out **whose turn it is**.

- **The reason comes from the records, not a guess.** For example, no time was set, sent work was not checked, or no buddy was chosen.
- **The joiner is not blamed for others.** Work waiting on IT, HR, a manager or a buddy does not count against them.
- **The message goes to the right person.** If HR is the cause, HR gets a task and nobody else is chased.
- **AI follows the same rule.** An answer that names the wrong person is not shown.

## Where AI helps

| AI feature | Used by | What it does |
| :--- | :--- | :--- |
| **Onboarding assistant** | New joiner | Answers questions from their own plan and documents |
| **Task guides** | New joiner | Writes a beginner's guide for steps that HR or a manager created |
| **Team assistant** | Manager | Says who needs attention and what to do next |
| **Support messages** | Manager | Drafts a message to a joiner and explains why it will help |
| **Daily brief** | HR | Sums up the most urgent issues in a few short sentences |
| **HR assistant** | HR | Answers questions about delays and departments, and shows its facts |
| **Late step messages** | HR | Drafts a message to the person who can finish the late steps |
| **Template creation** | HR and manager | Suggests steps, smaller tasks and due dates for the plan of a new role. A person chooses what to add |

The ready messages on HR's To do page are prepared by rules. AI writes one only when HR asks for it.

## Beyond the brief

| For | What was added |
| :--- | :--- |
| **HR** | Add many candidates from an Excel or CSV sheet. The system suggests the plan and manager, and HR confirms |
| **HR** | Create the plan for a new role with ideas from AI, or hand it to a manager the system suggests. Only HR can publish it |
| **HR and manager** | A Feedback page: what joiners find hard, what to do now and how to avoid it next time |
| **HR** | One To do page with one message for each person, not one for each late step |
| **HR** | Choose what Home shows. Remove a candidate with a reason, and bring them back if it was a mistake |
| **HR** | A daily reminder email, off until HR turns it on |
| **Manager** | A 90-day review with the facts already filled in, and no score or ranking |
| **Manager** | Share files and links, and plan one-to-ones |
| **Joiner** | Report a missing link, upload joining papers, and tell HR something in confidence |
| **Buddy** | Answer questions and offer times for a call, inside the employee dashboard |

## Main decisions

### Product

| Decision | Why |
| :--- | :--- |
| **No open sign-up.** HR adds people, and each gets a link that works once, for 48 hours | Only people the company chose can get in |
| **Every role has a fixed plan** | Everyone in a role is treated the same, and HR can see what was promised |
| **Dates never move by themselves** | Late work stays visible. A manager can move a date, but must give a reason |
| **No scores or rankings of people** | A number hides the reason. The manager writes the 90-day review, and HR can read it |
| **HR access is a role, not a department** | Someone who works in HR does not see everyone's records just because of their team |

### Privacy

These were designed with India's data protection law, the DPDP Act, in mind. This is not a legal certificate.

| Decision | Why |
| :--- | :--- |
| **Joiners are told first** why papers are needed, who can see them and when they are deleted | People should know before they share |
| **Papers are deleted after a time HR sets** | Personal papers should not be kept for ever |
| **Files are locked (AES-256) before they are stored** | A copied file cannot be read without the key |
| **Only the joiner and the person who checks the papers can open them** | A manager or buddy does not need someone's ID. Each time HR opens one, it is recorded |
| **Joiners choose who reads a check-in** | They can share it, tell only HR, or send it without their name. People are honest when it is safe, and every answer reaches someone who can act |
| **Group results need at least 3 answers** | In a small team, an average would show who said what |
| **Names and emails are removed from questions sent to AI** | AI services do not need to know who is asking |

### AI

| Decision | Why |
| :--- | :--- |
| **Rules decide, AI explains** | Risk and alerts must be the same every time, and easy to test |
| **A person approves every AI message** | AI can be wrong, and these messages affect people |
| **Answers are checked against the records** | An answer with a wrong name, date or number is not shown |
| **Two AI services, then rules** | If one is down or over its limit, people still get an answer |

### Why the system is built this way

| Decision | Why |
| :--- | :--- |
| **One database for three dashboards** | Nothing is copied, so dashboards cannot disagree |
| **Access is checked in the API, not on the screen** | Hiding a button is not security. The API refuses data a person may not see |
| **PostgreSQL** | People, plans and steps are closely linked. A change is saved fully or not at all |
| **Python with FastAPI** | It checks all data that comes in, and works well with AI services |
| **React website, separate from the API** | Each can be changed and hosted on its own |
| **HR's pages are kept ready until something changes** | They open quickly, even with 1,000 joiners in our test |
| **Important changes are recorded** | HR can see who changed what, and when |

## With another two days

1. Send HR's messages by email or Slack too. Today, sign-up links and daily reminders are emailed.
2. Company sign-in (SSO) instead of passwords.
3. A calendar connection for buddy calls and one-to-ones.
4. A page that shows how a role's plan changed over time.
5. A set of saved questions that checks AI answer quality on every change.
