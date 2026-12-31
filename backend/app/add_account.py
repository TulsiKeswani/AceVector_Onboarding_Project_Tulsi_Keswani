"""Add an HR or manager account that signs in with a password.

python -m app.add_account

New joiners are not added here. HR adds them in the app, and they get a sign-up link.
"""

from getpass import getpass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import session_factory
from app.core.errors import InvalidRequestError
from app.core.security import hash_password
from app.models import Department, User
from app.models.enums import UserRole
from app.schemas.common import Email
from app.services import audit

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


class NewAccount(BaseModel):
    # An error must never print the password.
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    role: Literal[UserRole.HR, UserRole.MANAGER]
    full_name: Text
    email: Email
    department: Text
    designation: Text
    password: str = Field(min_length=12, max_length=128, repr=False)


def add_account(session: Session, account: NewAccount) -> User:
    department = session.scalar(select(Department).where(Department.name == account.department))
    if department is None:
        raise InvalidRequestError("Choose one of the departments.")
    if session.scalar(select(User.id).where(User.email == account.email)):
        raise InvalidRequestError("Someone with this email already exists.")
    user = User(
        email=account.email,
        full_name=account.full_name,
        role=account.role,
        department_id=department.id,
        designation=account.designation,
        password_hash=hash_password(account.password),
    )
    session.add(user)
    session.flush()
    audit.record(session, None, "user", user.id, "add_account", after={"role": account.role.value})
    return user


def main() -> None:
    with session_factory().begin() as session:
        departments = session.scalars(select(Department.name).order_by(Department.name)).all()
        if not departments:
            raise SystemExit("Add the departments first: npm run seed")
        answers = {
            "role": input("Role (hr or manager): ").strip().lower(),
            "full_name": input("Full name: "),
            "email": input("Email: "),
            "designation": input("Job title: "),
            "department": input(f"Department ({', '.join(departments)}): "),
            "password": getpass("Password, at least 12 characters (it stays hidden): "),
        }
        if getpass("The same password again: ") != answers["password"]:
            raise SystemExit("The two passwords do not match. Nothing was saved.")
        try:
            user = add_account(session, NewAccount.model_validate(answers))
        except ValidationError as exc:
            problems = "\n".join(f"  {e['loc'][0]}: {e['msg']}" for e in exc.errors())
            raise SystemExit(f"Nothing was saved. Please check:\n{problems}") from None
        except InvalidRequestError as exc:
            raise SystemExit(f"Nothing was saved. {exc}") from None
        email = user.email
    print(f"Account added. Sign in with {email} and the password you chose.")


if __name__ == "__main__":
    main()
