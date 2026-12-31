"""Photos of joiners, for HR only."""

import base64

import pytest
from sqlalchemy import func, select

from app.models import Photo

JPEG = b"\xff\xd8\xff" + b"0" * 200


@pytest.fixture
def hr(browser):
    return browser("Meera Nair")


def _path(hr, name="Aarav Mehta"):
    row = next(j for j in hr.data("/hr/joiners") if j["full_name"] == name)
    return f"/hr/joiners/{row['assignment_id']}/photo", row["photo_id"]


def _send(person, path, content=JPEG):
    return person.change(path, {"image": base64.b64encode(content).decode()})


def test_hr_adds_replaces_and_removes_a_photo(hr, session):
    path, photo_id = _path(hr)
    assert photo_id is None
    assert _send(hr, path).status_code == 200
    first = _path(hr)[1]
    shown = hr.get(f"/api/hr/photos/{first}")
    assert (shown.content, shown.headers["content-type"]) == (JPEG, "image/jpeg")
    assert shown.headers["x-content-type-options"] == "nosniff"
    assert _send(hr, path, b"\x89PNG\r\n\x1a\n" + b"1" * 50).status_code == 200
    assert hr.get(f"/api/hr/photos/{first}").status_code == 404
    assert session.scalar(select(func.count()).select_from(Photo)) == 1
    assert hr.send_change("DELETE", path).status_code == 200
    assert hr.send_change("DELETE", path).status_code == 409
    assert session.scalar(select(func.count()).select_from(Photo)) == 0


def test_only_real_small_photos_from_hr_are_accepted(hr, browser):
    path, _ = _path(hr)
    for bad in (b"<svg onload=alert(1)></svg>", b"%PDF-1.7 " + b"0" * 50, JPEG + b"0" * 32768):
        assert _send(hr, path, bad).status_code == 422
    assert hr.change(path, {"image": "not base64 at all!"}).status_code == 422
    assert _send(hr, path).status_code == 200
    photo = _path(hr)[1]
    for name in ("Rahul Verma", "Aarav Mehta", None):
        person = browser(name)
        assert person.get(f"/api/hr/photos/{photo}").status_code in (401, 403)
        assert _send(person, path).status_code in (401, 403)
