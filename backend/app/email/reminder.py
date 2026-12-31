"""The one email a day that says what is waiting. Step names only, never anything private."""

from collections.abc import Sequence
from html import escape

from app.email.client import Email
from app.email.welcome import BUTTON

SHOWN = 5


def reminder_email(*, name: str, address: str, waiting: Sequence[str], website: str) -> Email:
    count = len(waiting)
    subject = "1 step is waiting for you" if count == 1 else f"{count} steps are waiting for you"
    lines = [*waiting[:SHOWN], *([f"and {count - SHOWN} more"] if count > SHOWN else [])]
    why = "You get this at most once a day, and only when something is waiting for you."
    items = "".join(f"<li>{escape(line)}</li>" for line in lines)
    html = (
        '<div style="font-family:Arial,sans-serif;font-size:16px;color:#1c2333;max-width:560px">'
        f"<p>Hello {escape(name)},</p><p>{subject}:</p><ul>{items}</ul>"
        f'<p style="margin:24px 0"><a href="{escape(website)}" style="{BUTTON}">'
        f"Open the portal</a></p><p>{why}</p></div>"
    )
    listed = "\n".join(f"- {line}" for line in lines)
    text = f"Hello {name},\n\n{subject}:\n{listed}\n\nOpen the portal: {website}\n\n{why}\n"
    return Email(address, name, subject, html, text)
