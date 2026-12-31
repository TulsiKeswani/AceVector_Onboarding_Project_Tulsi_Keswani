# AceVector Onboarding

[![CI](https://github.com/TulsiKeswani/AceVector_Onboarding_Project_Tulsi_Keswani/actions/workflows/ci.yml/badge.svg)](https://github.com/TulsiKeswani/AceVector_Onboarding_Project_Tulsi_Keswani/actions/workflows/ci.yml)

A 90-day onboarding platform for new joiners, hiring managers and HR.

**It shows what is stuck, why, and who can fix it.**

- **Live demo:** https://acevector-onboarding-web-bbte.onrender.com
- Choose a sample account. No password is needed.
- The first visit can take about a minute, because the free server sleeps.

## The problem

- A link never arrives, a laptop is late, or a manager forgets a review.
- Everyone thinks the new joiner is slow.
- Nobody can see who is really holding up the work.

## The solution

One shared database with a dashboard for each role.

| Role | What they can do |
| :--- | :--- |
| **New joiner** | See today's steps, open guides, ask AI, talk to their buddy |
| **Hiring manager** | See who needs help, check work, plan 1:1s, send support |
| **HR** | Follow every joiner, find delays by department, send one clear message to the right person |

Buddies work inside the new joiner dashboard. They do not need a separate one.

## What makes it different

- **Fair delays.** Work waiting on IT, HR, a manager or a buddy does not count against the joiner.
- **Rules decide, AI explains.** Risk levels come from tested rules. AI only puts them into words.
- **AI never leaves a blank screen.** Groq is tried first, then Gemini, then built-in rules.
- **People stay in control.** No AI message is sent until a person approves it.
- **Private by design.** A joiner can tell HR something without their manager knowing.

## How it works

```mermaid
flowchart LR
    J[New joiner and buddy] --> W[Website]
    M[Hiring manager] --> W
    H[HR] --> W
    W --> A[API: access checks and rules]
    A --> D[(PostgreSQL database)]
    A --> AI[Groq, then Gemini, then rules]
```

1. HR adds a joiner. They get the 90-day plan for their role.
2. The joiner does each step. The manager checks the work.
3. If a step is late, the system works out why and who it waits on.
4. HR or the manager reads a ready message and sends it.
5. Every dashboard shows the change the next time it loads.

## Built with

| Part | Technology |
| :--- | :--- |
| Website | React, TypeScript, Vite, Tailwind CSS |
| API | Python, FastAPI, SQLAlchemy |
| Database | PostgreSQL |
| AI | Groq and Gemini, with a rule-based backup |
| Hosting | Render, with the database on Neon |
| Checks | GitHub Actions on every push |

## Run it on your computer

First, download the project:

```
git clone https://github.com/TulsiKeswani/AceVector_Onboarding_Project_Tulsi_Keswani.git
cd AceVector_Onboarding_Project_Tulsi_Keswani
```

Then choose **one** way.

### Way 1: Docker (easiest)

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/), open and running.

1. Make a copy of `.env.example` and name it `.env`.
2. Open `.env` and fill in part 1: `DEMO_PASSWORD` and `JWT_SECRET`.
3. Start everything:

   ```
   docker compose up -d --build --wait
   ```

4. Open http://localhost:8080

### Way 2: Without Docker (to change the code)

You need [Python 3.13](https://www.python.org/downloads/), [Node.js 22 or newer](https://nodejs.org/) and a PostgreSQL database. A free one from [Neon](https://neon.com) works.

1. Install everything. This also creates your `.env` file:

   ```
   npm run setup
   ```

2. Open `.env`. Choose a `DEMO_PASSWORD`, and set `DATABASE_URL` to the address of your database.
3. Add the tables and sample people:

   ```
   npm run seed
   ```

4. Start the app:

   ```
   npm run dev
   ```

5. Open http://localhost:5173

### Sign in

Use the `DEMO_PASSWORD` you chose.

| Email | Role | What to look at |
| :--- | :--- | :--- |
| `meera.nair@example.com` | HR | The whole company and the **To do** page |
| `ananya.sharma@example.com` | Manager | An alert for Sneha, who is behind |
| `neha.kapoor@example.com` | Manager | A link that Priya asked for |
| `sneha.iyer@example.com` | New joiner | Overdue training |
| `aarav.mehta@example.com` | New joiner | Work waiting on the manager |
| `divya.rao@example.com` | Buddy | The buddy tools |

### If something goes wrong

| Problem | Fix |
| :--- | :--- |
| PowerShell says `npm.ps1 cannot be loaded` | Type `npm.cmd` instead of `npm` |
| `JWT_SECRET` error | Put 32 or more characters after `JWT_SECRET=` in `.env` |
| Cannot connect to the database | Check `DATABASE_URL`, and that the database is running |
| Sample people cannot sign in | Set `DEMO_PASSWORD`, then run `npm run seed` again |
| A port is already in use | Close the other program on port 5173, 8000 or 8080 |

## Settings

- Every setting is in [.env.example](.env.example), with a short note.
- Only part 1 must be filled in, plus `DATABASE_URL` without Docker.
- AI, email and file upload keys are optional. The app works without them.

## Useful commands

| Command | What it does |
| :--- | :--- |
| `npm run dev` | Starts the app |
| `npm run seed` | Updates the tables and adds sample data. Safe to repeat |
| `npm test` | Runs all tests. Needs an empty database in `TEST_DATABASE_URL` |
| `npm run lint` | Checks code style and types |
| `npm run account` | Adds an HR or manager account |

## Project folders

```text
backend/
  app/api/         Web addresses the website calls
  app/services/    Business rules
  app/ai/          AI helpers and their backups
  app/core/        Sign-in, access and settings
  app/models/      Database tables
  migrations/      Database changes, in order
  tests/           Backend tests
frontend/
  src/features/    Screens for each role
  src/components/  Shared parts
  src/api/         Calls to the backend
docs/              Extra guide
```

## Security

- Passwords are stored only as Argon2 hashes.
- The API checks every request: who you are, your role, and whose data it is.
- Sign-in, AI, email and uploads have limits.
- Secrets live in `.env` or the hosting service, never in the code.
- Important actions go into an audit log that cannot be edited.
- A repeated click does not save the same change twice.
- Uploaded files are locked with AES-256 before they are stored.
- Joiners are told how their documents are used. The files are deleted 30, 90 or 180 days after onboarding, as HR chooses.

**Before using it with real employees:**

- Turn off `DEMO_SIGN_IN`.
- Give the app a database user with fewer rights.
- Encrypt confidential messages.
- Replace the sample policy text in `backend/app/data/`.

## Quality

- More than 1,000 automated tests, including one full journey across all three roles.
- Every push checks code style, types, tests, database changes and the Docker setup.

## How it was built

| Step | What was done |
| :--- | :--- |
| 1. Plan | Wrote the product, architecture and role documents first |
| 2. Base | Database, access rules, task steps and risk rules, with tests |
| 3. Dashboards | New joiner, then manager, then HR, with AI and backups |
| 4. Go live | Automatic checks and cloud hosting |
| 5. Real use | Private check-ins, role templates, file sharing, welcome emails and calls |
| 6. Simplify | Fewer pages for HR, one To do list, and one message for each person |

Main choices:

- **One API and one database**, so all dashboards always agree.
- **Small, fast AI models**, because the rules do the hard part.
- **Dates never move by themselves**, so late work stays visible.
- **HR's pages are kept until something changes.** With 1,000 test joiners on a laptop, opening one again takes about 0.03 seconds. After a change it takes 3 to 6 seconds.

## Put it online

The live site runs on Render and Neon. [render.yaml](render.yaml) holds the setup.

1. Create a database on Neon and copy its address.
2. In Render, choose **New > Blueprint** and pick this repository.
3. Fill in the values Render asks for.

Full steps are in the [project guide](docs/guide.md#deploying).

## Read more

- [Walkthrough](WALKTHROUGH.md): demo script and main decisions
- [Project guide](docs/guide.md): how AI, emails, files and hosting work
- [Product requirements](PRD.md) and [architecture](architecture.md)
- [Engineering practices](best_practices.md)
- Roles: [new joiner](role_employee.md), [manager](role_manager.md), [HR](role_hr.md)
