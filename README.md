# AceVector Onboarding

[![CI](https://github.com/TulsiKeswani/AceVector_Onboarding_Project_Tulsi_Keswani/actions/workflows/ci.yml/badge.svg)](https://github.com/TulsiKeswani/AceVector_Onboarding_Project_Tulsi_Keswani/actions/workflows/ci.yml)

A 90-day onboarding platform for new joiners, hiring managers and HR, built on one shared database.

**Status:** the New Joiner role (including the buddy tools) and the Hiring Manager role are complete: API, AI help and dashboards. The HR dashboard comes next.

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
| `sneha.iyer@example.com` | Overdue POSH training and business orientation |
| `aarav.mehta@example.com` | Work waiting on the manager |
| `priya.nair@example.com` | Training in progress and a requested link |
| `divya.rao@example.com` | The buddy's view of Rohan and Sneha |
| `ananya.sharma@example.com` | A manager with an alert for Sneha, who is delayed |
| `neha.kapoor@example.com` | A manager with a link request from Priya |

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
| `backend/app/services/survey_insights.py` | Group averages that protect small teams |
| `backend/app/ai/` | AI services, grounding checks and rule-based answers |
| `frontend/src/features/joiner/` | New Joiner and buddy screens |
| `frontend/src/features/manager/` | Hiring Manager screens |
| `backend/app/data/` | Onboarding templates, resources and demo people |

Policy and resource text in `backend/app/data/` is sample wording. Replace it with approved AceVector content before real use.

## How the assistant stays trustworthy

- It answers only from the person's own plan and approved documents, or a manager's own team, and shows its sources.
- For support messages, rules choose the action and AI only words it. The manager edits and sends it; nothing is sent automatically.
- Answers with an unknown source, an invented link or someone else's task are thrown away.
- Known names and email addresses are removed before a question is sent to an AI service.
- If Groq fails, Gemini is tried. If both fail, built-in rules answer, and the screen says so.

## Deploying

Serve the website and the API from the same site, with `/api` passed on to the API, because sign-in uses a same-site cookie. Set `APP_ENV=production` and `CORS_ORIGINS` to the website's address.

## Design documents

[Product requirements](PRD.md) · [Architecture, access and privacy](architecture.md) · [Engineering practices](best_practices.md) · Roles: [New joiner](role_employee.md), [Manager](role_manager.md), [HR](role_hr.md)
