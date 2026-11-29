from __future__ import annotations

from dataclasses import dataclass
from html import escape
from typing import TYPE_CHECKING, Protocol

import boto3

if TYPE_CHECKING:
    from mypy_boto3_sesv2.client import SESV2Client


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str
    html: str


class Mailer(Protocol):
    def send(self, email: Email) -> None: ...


class SesMailer:
    def __init__(self, sender: str, client: SESV2Client | None = None) -> None:
        self.sender = sender
        self.client: SESV2Client = client or boto3.client("sesv2")

    def send(self, email: Email) -> None:
        self.client.send_email(
            FromEmailAddress=self.sender,
            Destination={"ToAddresses": [email.to]},
            Content={
                "Simple": {
                    "Subject": {"Data": email.subject, "Charset": "UTF-8"},
                    "Body": {
                        "Text": {"Data": email.text, "Charset": "UTF-8"},
                        "Html": {"Data": email.html, "Charset": "UTF-8"},
                    },
                }
            },
        )


def _layout(heading: str, body: str, button_label: str, url: str) -> str:
    return f"""<!doctype html><html><body style="margin:0;background:#FAF7F2">
<div style="font-family:'IBM Plex Sans',system-ui,sans-serif;max-width:480px;margin:0 auto;padding:28px 20px;color:#1E1A16">
<p style="margin:0 0 20px;font-family:Georgia,serif;font-weight:700;font-size:18px;color:#221D1A">Places, Please</p>
<h2 style="margin:0 0 12px;font-family:Georgia,serif;font-size:24px">{escape(heading)}</h2>
<p style="line-height:1.5;margin:0 0 20px">{body}</p>
<p style="margin:0 0 24px"><a href="{escape(url)}" style="display:inline-block;background:#6D3B8E;color:#fff;padding:13px 22px;border-radius:6px;text-decoration:none;font-weight:700">{escape(button_label)}</a></p>
<p style="color:#6E665C;font-size:13px;line-height:1.5">Or paste this link into your browser:<br>{escape(url)}</p>
</div></body></html>"""  # noqa: E501


def magic_link_email(to: str, url: str) -> Email:
    note = (
        "This link works once and expires in 15 minutes. If you didn't ask for it, you can ignore this email."
    )
    return Email(
        to=to,
        subject="Your Places, Please sign-in link",
        text=f"Sign in to Places, Please:\n\n{url}\n\n{note}",
        html=_layout("Sign in to Places, Please", escape(note), "Sign in", url),
    )


def invite_email(
    to: str, show_name: str, inviter_name: str, url: str, invitee_name: str | None = None
) -> Email:
    hello = f"Hi {invitee_name.split()[0]}, " if invitee_name else ""
    return Email(
        to=to,
        subject=f"You're invited to {show_name} on Places, Please",
        text=(
            f"{hello}{inviter_name} invited you to {show_name} on Places, Please, where you will enter your "
            "conflicts "
            f"and see your rehearsal calls.\n\nThis link signs you in and takes you to the show:\n{url}\n\n"
            "This invite expires in 30 days."
        ),
        html=_layout(
            f"Join {show_name}",
            f"{escape(hello)}{escape(inviter_name)} invited you to <strong>{escape(show_name)}</strong> on "
            "Places, Please, where you'll enter your conflicts and see your rehearsal calls. "
            "The button signs you in, no password needed. This invite expires in 30 days.",
            "Join the show",
            url,
        ),
    )


def conflicts_reminder_email(
    to: str, show_name: str, sender_name: str, url: str, deadline: str | None
) -> Email:
    due = f" by {_pretty_date(deadline)}" if deadline else ""
    return Email(
        to=to,
        subject=f"{show_name}: please send your conflicts{due}",
        text=(
            f"{sender_name} needs your rehearsal conflicts for {show_name}{due}. It takes about two minutes:"
            f"\n\n{url}"
        ),
        html=_layout(
            "Send your conflicts",
            f"{escape(sender_name)} needs your rehearsal conflicts for <strong>{escape(show_name)}</strong>"
            f"{escape(due)}. It takes about two minutes.",
            "Enter my conflicts",
            url,
        ),
    )


def admin_added_email(to: str, theater_name: str, sender_name: str, url: str) -> Email:
    return Email(
        to=to,
        subject=f"You're now an admin of {theater_name} on Places, Please",
        text=(
            f"{sender_name} made you a company admin of {theater_name} on Places, Please. "
            f"You can see and run every show.\n\n{url}"
        ),
        html=_layout(
            f"Welcome to {theater_name}",
            f"{escape(sender_name)} made you a company admin of <strong>{escape(theater_name)}</strong>. You "
            "can see and run every show, add shows, and manage staff.",
            "Open Places, Please",
            url,
        ),
    )


def absence_report_email(
    to: str, show_name: str, person_name: str, what: str, note: str | None, url: str
) -> Email:
    """'what' reads on from the name: "can't come Tue Dec 8 (7:00 PM call)"."""
    extra = f' They said: "{note}"' if note else ""
    line = f"{person_name} {what}.{extra}"
    return Email(
        to=to,
        subject=f"{show_name}: {person_name} {what}",
        text=f"{line}\n\nTap Got it on the attendance page so they know you saw it.\n\n{url}",
        html=_layout(
            "Heads-up from the cast",
            escape(line) + "<br><br>Tap <strong>Got it</strong> so they know you saw it.",
            "Open attendance",
            url,
        ),
    )


def call_reminder_email(
    to: str,
    show_name: str,
    day: str,
    start: str,
    end: str,
    what: str,
    where: str | None,
    bring: str | None,
    url: str,
    extra_lines: list[str] | None = None,
) -> Email:
    when = f"{_pretty_date(day)}, {_pretty_time(start)} to {_pretty_time(end)}"
    extra = "".join(
        f"\n{x}" for x in (f"Where: {where}" if where else "", f"Bring: {bring}" if bring else "") if x
    )
    more = extra_lines or []
    extra += "".join(f"\n\n{x}" for x in more)
    return Email(
        to=to,
        subject=f"Tomorrow: {show_name} at {_pretty_time(start)}",
        text=f"You're called for {show_name}.\n\n{when}\n{what}{extra}\n\n{url}",
        html=_layout(
            "You're called tomorrow",
            f"<strong>{escape(when)}</strong><br>{escape(what)}"
            + (f"<br>Where: {escape(where)}" if where else "")
            + (f"<br>Bring: {escape(bring)}" if bring else "")
            + "".join(f"<br><br>{escape(x)}" for x in more),
            "See my calls",
            url,
        ),
    )


def schedule_update_email(to: str, show_name: str, lines: list[str], first: bool, url: str) -> Email:
    heading = "You're called" if first else "Your schedule changed"
    intro = f"The schedule for {show_name} is out." if first else f"Your calls for {show_name} changed."
    return Email(
        to=to,
        subject=f"{show_name}: {'your calls' if first else 'schedule update'}",
        text=intro + "\n\n" + "\n".join(f"- {line}" for line in lines) + f"\n\n{url}",
        html=_layout(
            heading,
            escape(intro) + "<ul>" + "".join(f"<li>{escape(line)}</li>" for line in lines) + "</ul>",
            "See my calls",
            url,
        ),
    )


def notice_email(
    to: str,
    show_name: str,
    author: str,
    title: str,
    body: str,
    url: str,
    settings_url: str | None = None,
    on_board: bool = True,
) -> Email:
    intro = f"{author} posted on the callboard:" if on_board else f"{author} sent a message:"
    footer = (
        f"\n\nDon't want these emails? Turn them off in Places, Please: {settings_url}"
        if settings_url
        else ""
    )
    html_footer = (
        f'<br><br><span style="color:#6E665C;font-size:13px">Don\'t want these emails? '
        f'<a href="{escape(settings_url)}" style="color:#6D3B8E">Turn them off</a>.</span>'
        if settings_url
        else ""
    )
    return Email(
        to=to,
        subject=f"{show_name}: {title}",
        text=f"{intro}\n\n{title}\n\n{body}\n\n{url}{footer}",
        html=_layout(
            title,
            f"{escape(body)}<br><br>From {escape(author)}{html_footer}",
            "Open the callboard" if on_board else "Open the show",
            url,
        ),
    )


def line_notes_email(
    to: str, show_name: str, title: str, date: str, count: int, sender: str, url: str
) -> Email:
    """Says notes are waiting, without the notes themselves: they open in the app, just for the actor."""
    plural = "s" if count != 1 else ""
    when = _pretty_date(date)
    intro = f"{sender} sent you {count} line note{plural} from {title} ({when}). They're just for you."
    return Email(
        to=to,
        subject=f"{show_name}: your line notes from {title}",
        text=f"{intro}\n\n{url}",
        html=_layout(f"Your line notes from {title}", escape(intro), "Read my notes", url),
    )


def pretty_time(hhmm: str) -> str:
    return _pretty_time(hhmm)


def pretty_date(iso: str) -> str:
    return _pretty_date(iso)


def _pretty_time(hhmm: str) -> str:
    hour, minute = (int(x) for x in hhmm.split(":"))
    suffix = "AM" if hour < 12 else "PM"
    return f"{(hour % 12) or 12}:{minute:02d} {suffix}"


def _pretty_date(iso: str) -> str:
    from datetime import date

    d = date.fromisoformat(iso)
    return f"{d.strftime('%A, %B')} {d.day}"
