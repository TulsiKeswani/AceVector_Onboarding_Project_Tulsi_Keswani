import pytest
from sqlalchemy import select

from app.api.deps import SESSION_COOKIE
from app.core.security import create_token
from app.models import User
from app.models.enums import UserRole

PATH = "/hr/home-layout"
NUMBERS = ["late_steps", "joiners", "training", "on_track"]
LAYOUT = {
    "cards": [{"name": "needs", "shown": True}, {"name": "brief", "shown": False}],
    "numbers": NUMBERS,
}


@pytest.fixture
def signed_in(browser, session, settings):
    """Signed in with a password, unlike the open sample account."""

    def sign_in(name="Meera Nair"):
        person = browser(name)
        user = session.scalars(select(User).where(User.full_name == name)).one()
        person.cookies.clear()
        token = create_token(user.id, settings, with_password=True)
        person.cookies.set(SESSION_COOKIE, token, path="/api")
        return person

    return sign_in


def test_a_layout_is_kept_until_it_is_reset(signed_in):
    hr = signed_in()
    assert hr.data(PATH) == {"layout": None}
    assert hr.change(PATH, LAYOUT).json()["data"]["status"] == "saved"
    # Also after signing in on another computer.
    assert signed_in().data(PATH) == {"layout": LAYOUT}
    assert hr.send_change("DELETE", PATH).json()["data"]["status"] == "reset"
    assert hr.data(PATH) == {"layout": None}


def test_each_hr_person_has_their_own(signed_in, session):
    other = session.scalars(select(User).where(User.full_name == "Ananya Sharma")).one()
    other.role = UserRole.HR
    session.flush()
    signed_in().change(PATH, LAYOUT)
    assert signed_in("Ananya Sharma").data(PATH) == {"layout": None}


def test_the_shared_sample_account_is_never_changed(browser, signed_in):
    sample = browser("Meera Nair")
    assert sample.change(PATH, LAYOUT).status_code == 403
    assert sample.send_change("DELETE", PATH).status_code == 403
    signed_in().change(PATH, LAYOUT)
    assert sample.data(PATH) == {"layout": None}


@pytest.mark.parametrize(
    "changes",
    [
        {"cards": []},
        {"cards": [{"name": "needs", "shown": False}]},
        {"cards": [{"name": "needs", "shown": True}] * 2},
        {"cards": [{"name": "salaries", "shown": True}]},
        {"cards": [{"name": "needs", "shown": True, "html": "<script>"}]},
        {"numbers": NUMBERS[:3]},
        {"numbers": ["joiners"] * 4},
        {"numbers": [*NUMBERS[:3], "salaries"]},
        {"user_id": "someone-else"},
    ],
)
def test_a_layout_that_makes_no_sense_is_refused(signed_in, changes):
    hr = signed_in()
    assert hr.change(PATH, LAYOUT | changes).status_code == 422
    assert hr.data(PATH) == {"layout": None}


def test_an_old_layout_that_no_longer_fits_gives_the_usual_page(signed_in, session):
    user = session.scalars(select(User).where(User.full_name == "Meera Nair")).one()
    user.home_layout = {"cards": [{"name": "removed_card", "shown": True}], "numbers": []}
    session.flush()
    assert signed_in().data(PATH) == {"layout": None}


def test_only_hr_has_a_layout(browser, signed_in):
    assert browser().get(f"/api{PATH}").status_code == 401
    for name in ("Ananya Sharma", "Sneha Iyer", "Divya Rao"):
        person = signed_in(name)
        assert person.get(f"/api{PATH}").status_code == 403
        assert person.change(PATH, LAYOUT).status_code == 403
        assert person.send_change("DELETE", PATH).status_code == 403
