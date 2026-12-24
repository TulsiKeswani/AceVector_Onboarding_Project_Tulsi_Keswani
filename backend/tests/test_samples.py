import pytest
from sqlalchemy import select

from app.core.settings import get_settings
from app.models import User


@pytest.fixture
def visitor(browser, settings):
    """Someone who has never signed in, on a server where sample sign-in is on."""
    client = browser()
    config = settings.model_copy(update={"demo_sign_in": True})
    client.app.dependency_overrides[get_settings] = lambda: config
    return client


def test_samples_are_off_by_default(browser):
    client = browser()
    assert client.data("/auth/samples") == []
    assert client.post("/api/auth/sample", json={"key": "hr"}).status_code == 404
    assert client.get("/api/auth/me").status_code == 401
    assert browser("Meera Nair").data("/hr/options")["sample"] is None


@pytest.mark.parametrize(
    ("key", "name", "page"),
    [
        ("joiner", "Sneha Iyer", "/me/journey"),
        ("manager", "Ananya Sharma", "/manager/joiners"),
        ("hr", "Meera Nair", "/hr/overview"),
        ("buddy", "Divya Rao", "/mentoring"),
    ],
)
def test_a_visitor_can_open_each_role(visitor, key, name, page):
    listed = {s["key"]: s["full_name"] for s in visitor.data("/auth/samples")}
    assert listed[key] == name
    response = visitor.post("/api/auth/sample", json={"key": key})
    assert response.status_code == 200
    assert response.json()["data"]["full_name"] == name
    assert "httponly" in response.headers["set-cookie"].lower()
    visitor.data(page)


def test_only_listed_people_can_be_opened(visitor, session):
    for key in ("Rahul Verma", "rahul.verma@example.com", "admin"):
        assert visitor.post("/api/auth/sample", json={"key": key}).status_code == 404
    assert "@" not in visitor.get("/api/auth/samples").text
    session.scalars(select(User).where(User.full_name == "Meera Nair")).one().is_active = False
    session.commit()
    assert "hr" not in {s["key"] for s in visitor.data("/auth/samples")}
    assert visitor.post("/api/auth/sample", json={"key": "hr"}).status_code == 404


def test_sample_details_fill_a_valid_form(visitor, settings):
    visitor.post("/api/auth/sample", json={"key": "hr"})
    first, second = (visitor.data("/hr/options")["sample"] for _ in range(2))
    assert first["email"] != second["email"]
    for sample in (first, second):
        body = sample | {"joining_date": settings.today().isoformat()}
        assert visitor.change("/hr/joiners", body).status_code == 200
