import io
import json
import logging
import zipfile
from datetime import UTC, date, datetime, timedelta

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select

from app.api.deps import SESSION_COOKIE
from app.core.errors import DomainError
from app.core.security import create_token
from app.models import AuditLog, OnboardingAssignment, RaciTemplate, RateLimit, TaskInstance, User
from app.models.enums import InviteStatus, TemplateStatus
from app.services import candidate_sheets
from app.services.matching import best_match
from app.services.sheets import MAX_ROWS, read_sheet

BASE = "/hr/candidate-sheets"
HEADER = ["Candidate Name", "Email ID", "Role", "Department", "Final Status"]
RIYA = ["Riya Sharma", "riya.s@example.com", "Software Engineer", "Technology", "Selected"]
AMAN = ["Aman Jain", "aman.j@example.com", "Data Analyst", "Product", "Rejected"]


@pytest.fixture(autouse=True)
def fresh_limits(engine):
    with engine.begin() as connection:
        connection.execute(RateLimit.__table__.delete())


@pytest.fixture
def hr(browser):
    return browser("Meera Nair")


@pytest.fixture
def real_hr(browser, session, settings):
    """Signed in with a password, unlike the open sample account."""
    person = browser("Meera Nair")
    user = session.scalars(select(User).where(User.full_name == "Meera Nair")).one()
    token = create_token(user.id, settings, with_password=True)
    person.cookies.clear()
    person.cookies.set(SESSION_COOKIE, token, path="/api")
    return person


def excel(*sheets, hidden=()):
    book = Workbook()
    book.remove(book.active)
    for title, rows in sheets:
        sheet = book.create_sheet(title)
        for row in rows:
            sheet.append(row)
        if title in hidden:
            sheet.sheet_state = "hidden"
    file = io.BytesIO()
    book.save(file)
    return file.getvalue()


def csv_file(*rows, divider=",", encoding="utf-8"):
    return "\r\n".join(divider.join(row) for row in rows).encode(encoding)


def send(person, content, name="list.xlsx", query=""):
    return person.post(f"/api{BASE}/read{query}", content=content, headers={"X-File-Name": name})


def sheet_person(row=2, name="Riya Sharma", email="riya.s@example.com", role="", department=""):
    return {
        "row": row,
        "full_name": name,
        "email": email,
        "role": role,
        "department": department,
    }


def checked(person, *people):
    response = person.post(f"/api{BASE}/check", json={"people": list(people)})
    assert response.status_code == 200, response.text
    return response.json()["data"]


def new_person(session, settings, n=1, manager="Tara Bose", **changes):
    boss = session.scalars(select(User).where(User.full_name == manager)).one()
    return {
        "full_name": f"Person {n}",
        "email": f"person{n}@example.com",
        "template_key": "product_associate",
        "manager_id": str(boss.id),
        "joining_date": settings.today().isoformat(),
    } | changes


def count(session, model):
    return session.scalar(select(func.count()).select_from(model))


# Reading a file


def test_reads_an_excel_list():
    found = read_sheet("list.xlsx", excel(("Hiring", [HEADER, RIYA, AMAN])))
    assert found.sheets == ["Hiring"] and found.sheet == "Hiring"
    assert [c.name for c in found.columns] == HEADER
    assert [(r.row, r.cells) for r in found.rows] == [(2, RIYA), (3, AMAN)]
    assert found.suggested == {"name": 0, "email": 1, "role": 2, "department": 3, "status": 4}


@pytest.mark.parametrize("divider", [",", ";", "\t", "|"])
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_reads_every_usual_kind_of_csv(divider, encoding):
    row = ["Zoë Müller", *RIYA[1:]]
    found = read_sheet("LIST.CSV", csv_file(HEADER, row, divider=divider, encoding=encoding))
    assert [c.name for c in found.columns] == HEADER
    assert found.rows[0].cells == row


def test_a_csv_cell_may_hold_commas_and_line_breaks():
    content = b'Name,Email\n"Sharma, Riya\nAnn",riya@example.com\n'
    found = read_sheet("list.csv", content)
    assert found.rows[0].cells == ["Sharma, Riya Ann", "riya@example.com"]


def test_skips_titles_and_empty_rows_but_keeps_the_real_row_numbers():
    rows = [["Hiring 2026"], [], HEADER, [], RIYA, [None, " "], AMAN]
    found = read_sheet("list.xlsx", excel(("Hiring", rows)))
    assert [c.name for c in found.columns] == HEADER
    assert [r.row for r in found.rows] == [5, 7]


def test_column_names_that_are_missing_or_repeated_can_be_told_apart():
    found = read_sheet("list.csv", csv_file(["Status", "", "Status", ""], ["a", "b", "c", ""]))
    names = [c.name for c in found.columns]
    assert names == ["Status (column A)", "Column B", "Status (column C)"]


def test_starts_with_the_first_visible_sheet_that_has_a_list():
    content = excel(
        ("Secret", [HEADER, AMAN]), ("Empty", []), ("Two", [HEADER, RIYA]), hidden=["Secret"]
    )
    found = read_sheet("list.xlsx", content)
    assert (found.sheets, found.sheet) == (["Empty", "Two"], "Two")
    assert read_sheet("list.xlsx", content, "Empty").rows == []
    with pytest.raises(DomainError, match="not in the file"):
        read_sheet("list.xlsx", content, "Secret")


def test_cells_are_read_as_people_see_them():
    odd = ["Riya\u200b\u00a0 Sharma ", 2.0, 2.5, datetime(2026, 1, 5, tzinfo=None), "#N/A", True]
    found = read_sheet("list.xlsx", excel(("A", [["a", "b", "c", "d", "e", "f"], odd])))
    assert found.rows[0].cells == ["Riya Sharma", "2", "2.5", "2026-01-05", "", "True"]


def test_a_first_name_gets_its_last_name():
    found = read_sheet("a.csv", b"First Name,Last Name,Email\nRiya,Sharma,r@example.com")
    assert found.suggested == {"name": 0, "last_name": 1, "email": 2}
    found = read_sheet("a.csv", b"Full Name,Last Name,Email\nRiya Sharma,Sharma,r@example.com")
    assert "last_name" not in found.suggested


@pytest.mark.parametrize("content", [b" ", b"\n\n", b",,,\n,,"])
def test_an_empty_file_has_no_columns(content):
    assert read_sheet("list.csv", content).columns == []


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("list.pdf", b"%PDF-1.7", "Choose an Excel"),
        ("list.xls", b"\xd0\xcf\x11\xe0 old", "old Excel file or it has a password"),
        ("list.xlsx", b"PK\x03\x04 broken", "could not read"),
        ("list.csv", b"a\x00b,c", "could not read"),
        ("list.csv", b"x" * (2 * 1024 * 1024 + 1), "2 MB"),
        ("list.csv", b"a,b\n" * (MAX_ROWS + 50), "rows"),
        ("list.csv", b"a,b\n" + b"x,y\n" * (MAX_ROWS + 1), "rows"),
        ("list.csv", b"\n" * 20_001, "too long"),
        ("list.csv", b",".join([b"a"] * 51), "columns"),
    ],
)
def test_files_we_cannot_use_say_why(name, content, message):
    with pytest.raises(DomainError, match=message):
        read_sheet(name, content)


def test_a_small_file_that_unpacks_into_a_huge_one_is_refused():
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as packed:
        packed.writestr("xl/workbook.xml", b"0" * (31 * 1024 * 1024))
    assert len(file.getvalue()) < 100_000
    with pytest.raises(DomainError, match="too big"):
        read_sheet("list.xlsx", file.getvalue())


def test_a_file_cannot_pull_in_other_files():
    good, bad = excel(("A", [HEADER, RIYA])), io.BytesIO()
    attack = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///c:/windows/win.ini">]>'
    with zipfile.ZipFile(io.BytesIO(good)) as old, zipfile.ZipFile(bad, "w") as new:
        for part in old.namelist():
            body = old.read(part)
            if part in ("xl/workbook.xml", "xl/sharedStrings.xml", "xl/worksheets/sheet1.xml"):
                body = attack + body.split(b"?>", 1)[-1]
            new.writestr(part, body)
    with pytest.raises(DomainError, match="could not read"):
        read_sheet("list.xlsx", bad.getvalue())


def test_the_file_is_never_kept_or_logged(hr, session, caplog):
    before = count(session, User), count(session, AuditLog)
    with caplog.at_level(logging.DEBUG):
        response = send(hr, excel(("Hiring", [HEADER, RIYA, AMAN])))
    assert response.status_code == 200
    assert (count(session, User), count(session, AuditLog)) == before
    assert "riya" not in caplog.text.lower() and "aman" not in caplog.text.lower()


def test_another_sheet_of_the_file_can_be_chosen(hr):
    content = excel(("One", [HEADER, RIYA]), ("Two & 3", [HEADER, AMAN]))
    data = send(hr, content, query="?sheet=Two%20%26%203").json()["data"]
    assert data["rows"][0]["cells"] == AMAN


# Matching

ROLES = [
    "SDE-2",
    "Software Engineer",
    "Senior Software Engineer 2",
    "Product Associate",
    "Product Engineer",
    "Data Analyst",
    "HR Associate",
    "C++ Developer",
]


@pytest.mark.parametrize(
    ("wanted", "role", "match"),
    [
        ("SDE 2", "SDE-2", "exact"),
        ("sde_2", "SDE-2", "exact"),
        ("SDE2", "SDE-2", "exact"),
        ("SDE II", "SDE-2", "exact"),
        ("SD2", "SDE-2", "guess"),
        ("SoftwareEngineer", "Software Engineer", "exact"),
        ("Software Enginer", "Software Engineer", "guess"),
        ("Sr. Software Engineer 2", "Senior Software Engineer 2", "exact"),
        ("Data Analist", "Data Analyst", "guess"),
        # A close name that means something else is never used.
        ("SDE 1", None, "none"),
        ("SDE", None, "none"),
        ("Senior Software Engineer", None, "none"),
        ("Software Engineer Intern", None, "none"),
        ("Product Manager", None, "none"),
        ("PR Associate", None, "none"),
        ("C Developer", None, "none"),
        ("Data Scientist", None, "none"),
        ("Chef", None, "none"),
        ("", None, "none"),
        ("---", None, "none"),
    ],
)
def test_roles_are_matched_only_when_it_is_safe(wanted, role, match):
    at, found = best_match(wanted, ROLES)
    assert (None if at is None else ROLES[at], found) == (role, match)


@pytest.mark.parametrize(
    ("wanted", "place", "match"),
    [
        ("technology", "Technology", "exact"),
        ("Tech", "Technology", "guess"),
        ("CS", "Customer Success", "guess"),
        ("Human Resources", "HR", "guess"),
        ("Pr", None, "none"),
        ("Finance", None, "none"),
        ("Customer Support", None, "none"),
    ],
)
def test_departments_can_be_shortened(wanted, place, match):
    places = ["Customer Success", "HR", "Product", "Technology"]
    at, found = best_match(wanted, places, shortened=True)
    assert (None if at is None else places[at], found) == (place, match)


def test_two_equally_close_names_are_left_to_hr():
    assert best_match("Product Lead X", ["Product Lead A", "Product Lead B"]) == (None, "none")
    assert best_match("Anything", []) == (None, "none")


# Checking the chosen people


def test_suggests_a_plan_and_a_manager(hr):
    first = checked(hr, sheet_person(role="software-engineer", department="Tech"))["people"][0]
    options = hr.data("/hr/options")
    manager = next(m for m in options["managers"] if m["id"] == first["manager_id"])
    assert (first["template_key"], first["template_match"]) == ("software_engineer", "exact")
    assert first["department_match"] == "guess"
    assert manager["department_id"] == first["department_id"]
    assert first["problem"] is None and not first["already_added"]


def test_managers_of_one_department_share_the_new_people(hr):
    people = [
        sheet_person(n, f"New Person{n}", f"n{n}@example.com", department="Technology")
        for n in range(2, 12)
    ]
    found = checked(hr, *people)["people"]
    each = [p["manager_id"] for p in found]
    assert len(set(each)) == 2
    assert abs(each.count(each[0]) - (len(each) - each.count(each[0]))) <= 1


def test_what_the_sheet_does_not_say_stays_empty(hr):
    found = checked(hr, sheet_person(role="Astronaut", department="Space"))["people"][0]
    assert found["template_key"] is found["manager_id"] is found["department_id"] is None


def test_a_draft_plan_is_never_suggested(hr, session):
    plan = session.scalars(select(RaciTemplate).where(RaciTemplate.key == "data_analyst")).first()
    if plan is None:
        plan = session.scalars(select(RaciTemplate)).first()
    plan.status = TemplateStatus.DRAFT
    session.flush()
    assert checked(hr, sheet_person(role=plan.designation))["people"][0]["template_key"] is None


@pytest.mark.parametrize(
    ("name", "email", "problem"),
    [
        ("", "a@example.com", "name is missing"),
        ("12345", "a@example.com", "like a name"),
        ("R", "a@example.com", "like a name"),
        ("R" * 121, "a@example.com", "like a name"),
        ("Riya", "", "email is missing"),
        ("Riya", "riya", "email is not right"),
        ("Riya", "riya@example", "email is not right"),
        ("Riya", "a@example.com, b@example.com", "email is not right"),
        ("Riya", "Riya <a@example.com>", "email is not right"),
        ("Riya", "a@@example.com", "email is not right"),
    ],
)
def test_wrong_names_and_emails_are_pointed_out(hr, name, email, problem):
    assert problem in checked(hr, sheet_person(name=name, email=email))["people"][0]["problem"]


def test_people_already_in_the_system_are_skipped(hr):
    joiner = sheet_person(name="Sneha", email=" SNEHA.iyer@example.com ")
    manager = sheet_person(3, "Tara", "tara.bose@example.com")
    found = checked(hr, joiner, manager, sheet_person(4))["people"]
    assert [p["already_added"] for p in found] == [True, True, False]


def test_checking_saves_nothing(hr, session):
    before = count(session, User), count(session, AuditLog)
    checked(hr, sheet_person(role="Software Engineer", department="Technology"))
    assert (count(session, User), count(session, AuditLog)) == before


def test_a_long_list_is_accepted_but_not_an_endless_one(hr):
    many = [
        sheet_person(n, "Long Name " * 6, f"n{n}@example.com", "R" * 60, "D" * 60)
        for n in range(1, 501)
    ]
    assert len(json.dumps(many)) > 64 * 1024
    assert len(checked(hr, *many)["people"]) == 500
    more = {"people": [*many, sheet_person(501)]}
    assert hr.post(f"/api{BASE}/check", json=more).status_code == 422


# Adding everyone or nobody


def test_adds_everyone_with_their_whole_plan(hr, session, settings):
    later = (settings.today() + timedelta(days=20)).isoformat()
    people = [
        new_person(session, settings, 1),
        new_person(session, settings, 2, joining_date=later, email=" Person2@Example.com "),
        new_person(session, settings, 3, "Rahul Verma", template_key="software_engineer"),
    ]
    response = hr.change(f"{BASE}/add", {"people": people})
    assert response.status_code == 200, response.text
    session.expire_all()
    query = select(OnboardingAssignment).join(OnboardingAssignment.employee)
    found = {
        a.employee.email: a for a in session.scalars(query.where(User.full_name.like("Person %")))
    }
    assert set(found) == {f"person{n}@example.com" for n in (1, 2, 3)}
    assert found["person2@example.com"].joining_date == date.fromisoformat(later)
    third = found["person3@example.com"]
    assert third.manager.full_name == "Rahul Verma"
    assert third.employee.department.name == "Technology"
    assert third.employee.designation == third.template.designation
    for one in found.values():
        assert one.tasks and len(one.tasks) == len(one.template.tasks)
        # Nobody starts out late.
        assert min(t.due_date for t in one.tasks) >= settings.today()
        assert one.employee.password_hash is None
        assert one.employee.invite_status == InviteStatus.NOT_SENT
    log = session.scalars(select(AuditLog).where(AuditLog.action == "import")).one()
    assert log.after == {"people": 3}
    assert str(log.entity_id) == response.json()["data"]["id"]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"email": "sneha.iyer@example.com"}, "Person 2: Someone with this email"),
        ({"email": "person1@example.com"}, "in the list twice"),
        ({"email": "person2@example"}, "Person 2: This email is not right"),
        ({"full_name": "1234"}, "like a name"),
        ({"template_key": "nothing"}, "Person 2: Choose an existing"),
        ({"manager_id": "00000000-0000-0000-0000-000000000000"}, "Choose an active manager"),
        ({"joining_date": "2020-01-01"}, "joining date"),
        ({"joining_date": "2999-01-01"}, "joining date"),
    ],
)
def test_one_wrong_person_means_nobody_is_added(hr, session, settings, changes, message):
    before = [count(session, m) for m in (User, OnboardingAssignment, TaskInstance, AuditLog)]
    people = [
        new_person(session, settings, 1),
        new_person(session, settings, 2) | changes,
        new_person(session, settings, 3),
    ]
    response = hr.change(f"{BASE}/add", {"people": people})
    assert response.status_code == 422
    assert message in response.json()["error"]["message"]
    session.expire_all()
    after = [count(session, m) for m in (User, OnboardingAssignment, TaskInstance, AuditLog)]
    assert after == before


@pytest.mark.parametrize("name", ["Divya Rao", "Sneha Iyer", "Meera Nair"])
def test_only_a_manager_can_be_the_manager(hr, session, settings, name):
    people = [new_person(session, settings, 1, name), new_person(session, settings, 2)]
    response = hr.change(f"{BASE}/add", {"people": people})
    assert response.status_code == 422 and "active manager" in response.text


def test_a_manager_who_left_meanwhile_stops_it(hr, session, settings):
    people = [new_person(session, settings, 1), new_person(session, settings, 2)]
    session.scalars(select(User).where(User.full_name == "Tara Bose")).one().is_active = False
    session.flush()
    assert hr.change(f"{BASE}/add", {"people": people}).status_code == 422


def test_pressing_add_twice_adds_people_once(hr, session, settings):
    body = {"people": [new_person(session, settings, n) for n in (1, 2)]}
    first = hr.change(f"{BASE}/add", body, key="the-same-click")
    again = hr.change(f"{BASE}/add", body, key="the-same-click")
    assert first.json()["data"] == again.json()["data"]
    # Someone else with the same sheet, or the same sheet later.
    response = hr.change(f"{BASE}/add", body)
    assert response.status_code == 422 and "already exists" in response.text
    assert session.scalar(select(func.count()).where(User.full_name.like("Person %"))) == 2


def test_how_many_can_be_added_at_once(hr, real_hr, session, settings):
    people = [new_person(session, settings, n) for n in range(1, 102)]
    assert checked(hr, sheet_person())["most_at_once"] == 20
    assert checked(real_hr, sheet_person())["most_at_once"] == 100
    assert hr.change(f"{BASE}/add", {"people": people[:21]}).status_code == 403
    assert real_hr.change(f"{BASE}/add", {"people": people}).status_code == 422
    assert real_hr.change(f"{BASE}/add", {"people": people[:100]}).status_code == 200


def test_a_date_is_the_only_thing_that_can_be_late(session, settings, actor):
    """Added in the last days before they start, so the early steps get two more days."""
    from app.schemas.sheets import AddPeopleIn

    body = AddPeopleIn.model_validate(
        {"people": [new_person(session, settings, n) for n in (1, 2)]}
    )
    candidate_sheets.add(session, actor("Meera Nair"), body, settings.today())
    dates = session.scalars(
        select(TaskInstance.due_date)
        .join(OnboardingAssignment)
        .join(OnboardingAssignment.employee)
        .where(User.full_name == "Person 1")
    ).all()
    assert min(dates) == settings.today() + timedelta(days=2)


# Welcome emails


def test_lists_who_still_needs_the_welcome_email(hr, session, settings):
    hr.change(f"{BASE}/add", {"people": [new_person(session, settings, n) for n in range(1, 6)]})
    session.expire_all()

    def person(n):
        return session.scalars(select(User).where(User.email == f"person{n}@example.com")).one()

    person(1).invite_status = InviteStatus.SENT
    person(2).invite_status = InviteStatus.FAILED
    # HR gave this person a link themselves, and an email would stop that link.
    person(3).invite_hash = "x" * 64
    person(3).invite_expires_at = datetime.now(UTC) + timedelta(hours=1)
    person(4).is_active = False
    session.flush()
    data = hr.data(f"{BASE}/waiting-emails")
    assert data["emails_per_hour"] == 30
    ours = [(p["email"][:7], p["failed"]) for p in data["people"] if "person" in p["email"]]
    assert ours == [("person2", True), ("person5", False)]
    # Sample people have a password, so they never wait for an email.
    assert "sneha.iyer@example.com" not in {p["email"] for p in data["people"]}


# Who may use it


def test_only_hr_can_use_sheets(browser, session, settings):
    content = excel(("A", [HEADER, RIYA]))
    add = {"people": [new_person(session, settings)]}
    for name, status in (
        (None, 401),
        ("Ananya Sharma", 403),
        ("Sneha Iyer", 403),
        ("Divya Rao", 403),
    ):
        person = browser(name)
        assert send(person, content).status_code == status
        assert (
            person.post(f"/api{BASE}/check", json={"people": [sheet_person()]}).status_code
            == status
        )
        assert person.change(f"{BASE}/add", add).status_code == status
        assert person.get(f"/api{BASE}/waiting-emails").status_code == status


def test_other_websites_and_unknown_fields_are_refused(hr, session, settings):
    headers = {"X-File-Name": "a.csv", "Origin": "https://evil.example"}
    assert hr.post(f"/api{BASE}/read", content=b"a,b", headers=headers).status_code == 403
    person = new_person(session, settings) | {"role": "hr"}
    assert hr.change(f"{BASE}/add", {"people": [person]}).status_code == 422


def test_reading_is_limited(hr, monkeypatch):
    monkeypatch.setattr("app.api.candidate_sheets.READS_PER_HOUR", 1)
    assert send(hr, b"a,b", "a.csv").status_code == 200
    assert send(hr, b"a,b", "a.csv").status_code == 429
