"""The emails that let a new joiner set a password, the first time or again."""

from datetime import date, datetime
from html import escape

from app.email.client import Email

SUBJECT = "Welcome to AceVector — Your Onboarding Portal Access"
RESET_SUBJECT = "Choose a new password for your AceVector portal"

_BUTTON = (
    "background:#2563c9;color:#fff;padding:12px 20px;border-radius:8px;"
    "text-decoration:none;font-weight:bold"
)


def new_password_email(*, name: str, address: str, link: str, expires_at: datetime) -> Email:
    """Says nothing about the person's plan, only what the link does."""
    until = f"{expires_at:%d %B %Y, %I:%M %p %Z}"
    ask = "HR sent you this link to choose a new password for your onboarding portal."
    rules = (
        f"It works once, until {until}. Please do not forward it. Your old password works until "
        "you choose a new one. If you did not ask for this, tell HR."
    )
    html = (
        '<div style="font-family:Arial,sans-serif;font-size:16px;color:#1c2333;max-width:560px">'
        f"<p>Hello {escape(name)},</p><p>{ask}</p>"
        f'<p style="margin:24px 0"><a href="{escape(link)}" style="{_BUTTON}">'
        f"Choose a new password</a></p><p>{rules}</p></div>"
    )
    text = f"Hello {name},\n\n{ask}\n\nChoose a new password: {link}\n\n{rules}\n"
    return Email(address, name, RESET_SUBJECT, html, text)


def welcome_email(
    *,
    name: str,
    address: str,
    role: str,
    department: str,
    joining_date: date,
    manager: str,
    buddy: str | None,
    website: str,
    link: str,
    expires_at: datetime,
) -> Email:
    """People type some of these values, so each one is escaped before it goes into the HTML."""
    first_day = f"{joining_date:%d %B %Y}"
    until = f"{expires_at:%d %B %Y, %I:%M %p %Z}"
    details = [
        ("Role", role),
        ("Department", department),
        ("First day", first_day),
        ("Manager", manager),
        ("Buddy", buddy or "Will be chosen soon"),
        ("Portal", website),
    ]
    rows = "".join(
        f'<tr><td style="padding:6px 16px 6px 0;color:#5b6475">{label}</td>'
        f'<td style="padding:6px 0"><strong>{escape(value)}</strong></td></tr>'
        for label, value in details
    )
    html = (
        '<div style="font-family:Arial,sans-serif;font-size:16px;color:#1c2333;max-width:560px">'
        f"<p>Hello {escape(name)},</p>"
        "<p>Welcome to AceVector! Your onboarding portal is ready. Choose a password to see your "
        "90-day plan and the people who will help you.</p>"
        f'<p style="margin:24px 0"><a href="{escape(link)}" style="{_BUTTON}">'
        "Set your password</a></p>"
        f"<table>{rows}</table>"
        f"<p>This private link works once, until {until}. Please do not forward it. "
        "If it has stopped working, ask HR for a new one.</p></div>"
    )
    lines = "\n".join(f"{label}: {value}" for label, value in details)
    text = (
        f"Hello {name},\n\nWelcome to AceVector! Your onboarding portal is ready.\n\n"
        f"Set your password: {link}\n\n{lines}\n\n"
        f"This private link works once, until {until}. Please do not forward it. "
        "If it has stopped working, ask HR for a new one.\n"
    )
    return Email(address, name, SUBJECT, html, text)
