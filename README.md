# AceVector Onboarding

[![CI](https://github.com/TulsiKeswani/AceVector_Onboarding_Project_Tulsi_Keswani/actions/workflows/ci.yml/badge.svg)](https://github.com/TulsiKeswani/AceVector_Onboarding_Project_Tulsi_Keswani/actions/workflows/ci.yml)

A 90-day onboarding platform for new joiners, hiring managers and HR, built on one shared database.

All three dashboards are complete: New Joiner (including the buddy tools), Hiring Manager and HR. [WALKTHROUGH.md](WALKTHROUGH.md) explains the product, the main decisions and a demo script.

## Run it locally

You need Python 3.13, Node.js 22 or newer, and either Docker or PostgreSQL 17.

1. Copy `.env.example` to `.env`. Set `JWT_SECRET` using the command shown there, and choose a `DEMO_PASSWORD`. AI keys are optional.
2. Start the database with `docker compose up -d`. To use your own PostgreSQL instead, create an empty database and set `DATABASE_URL` in `.env`.
3. From the `backend` folder, create a virtual environment with `python -m venv .venv` and activate it:
   - Windows: `.venv\Scripts\Activate.ps1`
   - macOS or Linux: `source .venv/bin/activate`
4. Install, create the tables, add the sample data and start the API:

```
pip install -r requirements-dev.txt
alembic upgrade head
python -m app.seed
uvicorn app.main:create_app --factory --port 8000
```

5. In a second terminal, from the `frontend` folder, start the website and open http://localhost:5173:

```
npm ci
npm run dev
```

Sign in with your `DEMO_PASSWORD` and one of these sample people:

| Email | What to look at |
| :--- | :--- |
| `meera.nair@example.com` | HR: the whole company, late work, notes to managers and new joiners |
| `sneha.iyer@example.com` | Overdue POSH training and business orientation |
| `aarav.mehta@example.com` | Work waiting on the manager |
| `priya.nair@example.com` | Training in progress and a requested link |
| `divya.rao@example.com` | The buddy's view of Rohan and Sneha |
| `ananya.sharma@example.com` | A manager with an alert for Sneha, who is delayed |
| `neha.kapoor@example.com` | A manager with a link request from Priya |

To show live changes, such as a missed POSH training, set `DEMO_CONTROLS=true` in `.env` and restart the API. HR then sees a **Demo controls** button. It changes sample data, so keep it off where real people are being onboarded.

Seeding is safe to repeat. Sample joining dates are set relative to the day you first seed. In production, use `python -m app.seed --catalog-only`, which adds templates and resources without demo people.

## Check your changes

Backend tests need `APP_ENV=test` and a `DATABASE_URL` that points to a separate, empty database. From `backend`:

```
ruff check .
ruff format --check .
mypy
pytest
```

From `frontend`:

```
npm run lint
npm run typecheck
npm test
npm run build
```

## Where things are

| Path | What it holds |
| :--- | :--- |
| `backend/app/core/access.py` | Who can see and do what |
| `backend/app/services/tasks.py` | Task changes, with locking and audit entries |
| `backend/app/services/risk.py` | Readiness rules, and the reduced view for HR |
| `backend/app/services/team.py` | What a manager sees about their own team |
| `backend/app/services/coaching.py` | Feedback, support, buddies and alerts |
| `backend/app/services/organisation.py` | What HR sees across everyone |
| `backend/app/services/people_ops.py` | New joiners, sign-up links and HR notes |
| `backend/app/services/survey_insights.py` | Group averages that protect small teams |
| `backend/app/ai/` | AI services, grounding checks and rule-based answers |
| `frontend/src/features/joiner/` | New Joiner and buddy screens |
| `frontend/src/features/manager/` | Hiring Manager screens |
| `frontend/src/features/hr/` | HR screens |
| `frontend/src/features/staff/` | Parts shared by the manager and HR screens |
| `backend/tests/test_full_journey.py` | The whole brief, end to end, across all three roles |
| `backend/app/data/` | Onboarding templates, resources and demo people |

Policy and resource text in `backend/app/data/` is sample wording. Replace it with approved AceVector content before real use.

## How the assistant stays trustworthy

- It answers only from the person's own plan and approved documents, a manager's own team, or figures HR may see, and shows its sources.
- For support messages, rules choose the action and AI only words it. The manager edits and sends it; nothing is sent automatically.
- Answers with an unknown source, an invented link or number, or the wrong person named as the blocker are thrown away.
- Known names and email addresses are removed before a question is sent to an AI service.
- If Groq fails, Gemini is tried. If both fail, built-in rules answer, and the screen says so.

## New joiners and sign-up links

HR adds a joiner and gets a sign-up link that works once, for 7 days. HR sends the link themselves, because no email service is connected. Only a hash of the link is stored.

## Deploying

Serve the website and the API from the same site, with `/api` passed on to the API, because sign-in uses a same-site cookie. Set `APP_ENV=production` and `CORS_ORIGINS` to the website's address.

## Design documents

[Product requirements](PRD.md) · [Architecture, access and privacy](architecture.md) · [Engineering practices](best_practices.md) · Roles: [New joiner](role_employee.md), [Manager](role_manager.md), [HR](role_hr.md)
