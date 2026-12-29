from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from app.models import (
    AuditLog,
    Feedback,
    OnboardingAssignment,
    PulseSurvey,
    RaciTemplate,
    Resource,
    RiskAlert,
    TaskInstance,
    TemplateTask,
    User,
)
from app.models.enums import ReadinessBand, TaskStatus
from app.seed import seed
from app.services.progress import completion_percent, current_day
from app.services.risk import assess

BRIEF = {
    "Aarav Mehta": ("Technology", "Software Engineer", "Rahul Verma", 77),
    "Priya Nair": ("Technology", "Product Engineer", "Neha Kapoor", 45),
    "Rohan Gupta": ("HR", "Talent Acquisition Associate", "Ananya Sharma", 91),
    "Sneha Iyer": ("HR", "People Operations Associate", "Ananya Sharma", 36),
    "Kabir Malhotra": ("Customer Success", "Customer Success Associate", "Vikram Singh", 59),
}


@pytest.mark.parametrize("name", BRIEF)
def test_joiner_matches_the_brief(assignment, name):
    a = assignment(name)
    actual = (
        a.employee.department.name,
        a.employee.designation,
        a.manager.full_name,
        completion_percent(a.tasks),
    )
    assert actual == BRIEF[name]
    assert len(a.tasks) == 22


def test_scenarios_match_the_brief(task):
    def status(name, key):
        return task(name, key).status

    assert status("Aarav Mehta", "job_training") == TaskStatus.COMPLETED
    assert status("Aarav Mehta", "role_shadowing") == TaskStatus.SUBMITTED
    assert status("Priya Nair", "job_training") == TaskStatus.IN_PROGRESS
    assert status("Priya Nair", "role_shadowing") == TaskStatus.IN_PROGRESS
    assert status("Rohan Gupta", "milestone_90") == TaskStatus.NOT_STARTED
    assert status("Sneha Iyer", "posh_pii_training") == TaskStatus.NOT_STARTED
    assert status("Sneha Iyer", "business_orientation") == TaskStatus.NOT_STARTED
    assert status("Kabir Malhotra", "job_training") == TaskStatus.COMPLETED
    assert status("Kabir Malhotra", "business_overview") == TaskStatus.IN_PROGRESS


def test_seeded_readiness(session, settings):
    now = datetime.now(UTC)
    bands = {
        a.employee.full_name: assess(a.tasks, a.surveys, now, settings.app_timezone).band
        for a in session.scalars(select(OnboardingAssignment))
    }
    assert bands.pop("Sneha Iyer") == ReadinessBand.DELAYED
    assert set(bands.values()) == {ReadinessBand.ON_TRACK}
    assert session.scalar(select(func.count()).select_from(RiskAlert)) == 1


def test_seeded_day_is_as_specified(assignment, settings):
    assert current_day(assignment("Rohan Gupta").joining_date, settings.today()) == 84


def test_seed_twice_adds_nothing(session, settings):
    tables = [
        AuditLog,
        Feedback,
        OnboardingAssignment,
        PulseSurvey,
        RaciTemplate,
        Resource,
        RiskAlert,
        TaskInstance,
        TemplateTask,
        User,
    ]

    def counts():
        return [session.scalar(select(func.count()).select_from(t)) for t in tables]

    before = counts()
    seed(session, settings)
    assert counts() == before


def test_sample_joiners_from_before_get_the_steps_they_lack(session, settings, assignment):
    lacking = ("support_directory", "week4_cohort")
    someone = assignment("Kabir Malhotra")
    for task in [t for a in _all(session) for t in a.tasks if t.definition.key in lacking]:
        session.delete(task)
    # Not one of the sample people any more, so their running plan stays as it is.
    someone.employee.email = "someone@example.com"
    session.flush()
    session.expire_all()
    kept = {t.id: (t.status, t.session_at) for a in _all(session) for t in a.tasks}

    seed(session, settings)
    session.expire_all()
    plans = {a.employee.email: a for a in _all(session)}
    assert len(plans.pop("someone@example.com").tasks) == 20
    assert {len(a.tasks) for a in plans.values()} == {22}
    after = {t.id: (t.status, t.session_at) for a in _all(session) for t in a.tasks}
    assert kept.items() <= after.items()
    done = {
        (a.employee.full_name, t.definition.key): t
        for a in _all(session)
        for t in a.tasks
        if t.definition.key in lacking and t.status == TaskStatus.COMPLETED
    }
    assert ("Sneha Iyer", "support_directory") in done
    assert ("Sneha Iyer", "week4_cohort") not in done
    cohort = done["Aarav Mehta", "week4_cohort"]
    assert cohort.session_at and cohort.completed_at and cohort.completed_by


def _all(session):
    return session.scalars(select(OnboardingAssignment)).all()


def test_demo_data_is_refused_in_production(session, settings):
    production = settings.model_copy(update={"app_env": "production"})
    with pytest.raises(SystemExit):
        seed(session, production)
