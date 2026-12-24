# AceVector Onboarding

[![CI](https://github.com/TulsiKeswani/AceVector_Onboarding_Project_Tulsi_Keswani/actions/workflows/ci.yml/badge.svg)](https://github.com/TulsiKeswani/AceVector_Onboarding_Project_Tulsi_Keswani/actions/workflows/ci.yml)

A 90-day onboarding platform for new joiners, hiring managers and HR, built on one shared database.

**Status:** the backend foundation is in place: database, access rules, task workflow, readiness rules and sample data. The API, sign-in, AI features and dashboards come next.

## Run it locally

You need Python 3.13 and either Docker or PostgreSQL 17.

1. Copy `.env.example` to `.env`.
2. Start the database with `docker compose up -d`. To use your own PostgreSQL instead, create an empty database and set `DATABASE_URL` in `.env`.
3. From the `backend` folder, create a virtual environment with `python -m venv .venv` and activate it:
   - Windows: `.venv\Scripts\Activate.ps1`
   - macOS or Linux: `source .venv/bin/activate`
4. Install, create the tables and add the sample data:

```
pip install -r requirements-dev.txt
alembic upgrade head
python -m app.seed
```

Seeding is safe to repeat. Sample joining dates are set relative to the day you first seed. In production, use `python -m app.seed --catalog-only`, which adds templates and resources without demo people.

## Check your changes

Tests need `APP_ENV=test` and a `DATABASE_URL` that points to a separate, empty database. From `backend`:

```
ruff check .
ruff format --check .
mypy
pytest
```

## Where things are

| Path | What it holds |
| :--- | :--- |
| `backend/app/core/access.py` | Who can see and do what |
| `backend/app/services/tasks.py` | Task changes, with locking and audit entries |
| `backend/app/services/risk.py` | Readiness rules, and the reduced view for HR |
| `backend/app/services/survey_insights.py` | Group averages that protect small teams |
| `backend/app/data/` | Onboarding templates, resources and demo people |

Policy and resource text in `backend/app/data/` is sample wording. Replace it with approved AceVector content before real use.

## Design documents

[Product requirements](PRD.md) · [Architecture, access and privacy](architecture.md) · [Engineering practices](best_practices.md) · Roles: [New joiner](role_employee.md), [Manager](role_manager.md), [HR](role_hr.md)
