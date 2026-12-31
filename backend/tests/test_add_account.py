import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.add_account import NewAccount, add_account
from app.core.errors import InvalidRequestError
from app.models import AuditLog, User

PASSWORD = "a long test password"


def _account(**changes):
    details = {
        "role": "manager",
        "full_name": "Real Person",
        "email": " Real.Person@Example.com ",
        "department": "HR",
        "designation": "Team Lead",
        "password": PASSWORD,
    }
    return NewAccount.model_validate(details | changes)


@pytest.mark.parametrize(
    ("role", "allowed", "refused"),
    [
        ("hr", "/api/hr/joiners", "/api/manager/joiners"),
        ("manager", "/api/manager/joiners", "/api/hr/joiners"),
    ],
)
def test_a_new_account_signs_in_only_with_its_password(browser, session, role, allowed, refused):
    client = browser(None)
    add_account(session, _account(role=role))
    sign_in = {"email": "real.person@example.com", "password": "not the password"}
    assert client.post("/api/auth/login", json=sign_in).status_code == 401
    assert client.get(allowed).status_code == 401

    response = client.post("/api/auth/login", json=sign_in | {"password": PASSWORD})
    assert response.status_code == 200, response.text
    assert response.json()["data"]["is_sample"] is False
    assert client.get(allowed).status_code == 200
    assert client.get(refused).status_code == 403


def test_the_password_is_not_kept_anywhere(session):
    user = add_account(session, _account())
    assert PASSWORD not in user.password_hash and PASSWORD not in repr(_account())
    entry = session.scalar(select(AuditLog).where(AuditLog.entity_id == user.id))
    assert (entry.action, entry.actor_role, entry.after) == (
        "add_account",
        "system",
        {"role": "manager"},
    )


@pytest.mark.parametrize(
    "changes",
    [{"password": "too short"}, {"role": "employee"}, {"email": "not an email"}, {"full_name": ""}],
)
def test_wrong_details_are_refused_without_showing_the_password(changes):
    with pytest.raises(ValidationError) as error:
        _account(**changes)
    assert "too short" not in str(error.value) and PASSWORD not in str(error.value)


def test_an_existing_email_or_unknown_department_is_refused(session):
    before = session.scalar(select(User).where(User.email == "meera.nair@example.com"))
    with pytest.raises(InvalidRequestError):
        add_account(session, _account(email=before.email))
    with pytest.raises(InvalidRequestError):
        add_account(session, _account(department="Nowhere"))
