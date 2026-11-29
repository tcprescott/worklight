"""Production meetings: an agenda run as a department roll call, minutes, and action items.

A meeting is a call of type "meeting" on the schedule, so invites, reminders, calendar feeds and conflict
checks work as they do for rehearsals. The people invited are the call's user ids. Its agenda and minutes
live in a Meeting record under the same id, and its action items are department notes (see
services/departments.py), so open ones carry forward into the next meeting and into rehearsal reports.

Staff see and run every meeting. Staff and crew invited to one see it once the call is published, and its
notes once they've gone out. Cast never see meetings, even if one is put on their schedule.
"""

from html import escape
from typing import Annotated

from pydantic import Field

from places_please import mailer
from places_please.ids import now_iso
from places_please.mailer import Email
from places_please.models import (
    Call,
    CallContent,
    Department,
    DeptNote,
    Meeting,
    Model,
    Report,
    Show,
    User,
)
from places_please.push import PushMessage
from places_please.services import departments as dept_service
from places_please.services import features, schedule
from places_please.services.base import (
    Ctx,
    Forbidden,
    Invalid,
    IsoDate,
    NotFound,
    OptionalTime,
    ShowAccess,
    optional_text,
)
from places_please.services.base import text as text_field
from places_please.services.departments import DeptNoteView
from places_please.services.push import deliver
from places_please.store import ShowPartition

MAX_TOPICS = 20
MAX_MINUTES = 4000
MAX_NOTES_PER_MEETING = 200
DEFAULT_TITLE = "Production meeting"


# ---- Who can see what -----------------------------------------------------------------------------


def _is_staff(access: ShowAccess) -> bool:
    return access.role == "staff"


def _content(call: Call, staff: bool) -> CallContent | None:
    """What the caller sees of the call: staff the working copy, everyone else the published one."""
    return schedule.content_of(call) if staff else call.published


def _invited(call: Call, user_id: str) -> bool:
    return bool(call.published and not call.published.cancelled and user_id in call.published.user_ids)


def _meeting_calls(part: ShowPartition) -> list[Call]:
    return [c for c in part.calls if c.type == "meeting" or (c.published and c.published.type == "meeting")]


def _find(part: ShowPartition, call_id: str, access: ShowAccess, user_id: str) -> tuple[Call, Meeting]:
    call = next((c for c in _meeting_calls(part) if c.call_id == call_id), None)
    if not call or not (_is_staff(access) or _invited(call, user_id)):
        raise NotFound("That meeting wasn't found")
    return call, _record(part, call)


def _record(part: ShowPartition, call: Call) -> Meeting:
    found = next((m for m in part.of(Meeting) if m.call_id == call.call_id), None)
    return found or Meeting(call_id=call.call_id, show_id=call.show_id, updated_at=call.created_at)


def _editor(ctx: Ctx, show_id: str, user: User) -> ShowAccess:
    access = dept_service.team_access(ctx, show_id, user).require_open()
    if not access.can("schedule:edit"):
        raise Forbidden("Only staff can run production meetings")
    return access


def _team(part: ShowPartition) -> set[str]:
    return {m.user_id for m in part.members if m.role in ("staff", "crew")}


# ---- Views ----------------------------------------------------------------------------------------


class MeetingSummary(Model):
    call_id: str
    date: str
    start: str
    end: str
    title: str
    location: str | None = None
    cancelled: bool = False
    # Whether the call itself is on the published schedule yet (staff only care).
    on_schedule: bool = False
    published_at: str | None = None
    invited: int = 0
    # Action items filed in this meeting, and how many are still open (once its notes are out).
    items: int = 0
    open_items: int = 0


class MeetingPerson(Model):
    user_id: str
    name: str | None = None
    role: str
    title: str | None = None


class MeetingDeptCount(Model):
    key: str
    name: str
    open: int


class MeetingsHome(Model):
    # Staff see every meeting; invited crew see the ones they're invited to. Soonest upcoming first,
    # then past ones newest first.
    upcoming: list[MeetingSummary]
    past: list[MeetingSummary]
    can_edit: bool
    # Open action items per department, across meetings and reports.
    open: list[MeetingDeptCount]
    # Staff: who can be invited (staff and crew), and who each department's people are, for defaults.
    team: list[MeetingPerson] = []
    departments: list[Department] = []
    mine: list[str] = []


class MeetingSection(Model):
    key: str
    name: str
    # What the department reported (shown to invitees once the notes are out).
    minutes: str | None = None
    # Action items filed in this meeting.
    items: list[DeptNoteView]
    # Still open from earlier meetings and reports.
    carried: list[DeptNoteView]
    mine: bool = False


class MeetingDetail(Model):
    meeting: MeetingSummary
    topics: list[str]
    sections: list[MeetingSection]
    invitees: list[MeetingPerson]
    can_edit: bool
    published_by_name: str | None = None
    # Notes or items changed since they last went out.
    unsent_changes: bool = False


def _summary(call: Call, rec: Meeting, part: ShowPartition, staff: bool) -> MeetingSummary | None:
    content = _content(call, staff)
    if content is None:
        return None
    items = [n for n in part.of(DeptNote) if n.source == "meeting" and n.source_id == call.call_id]
    if not staff:
        items = [n for n in items if not n.draft]
    return MeetingSummary(
        call_id=call.call_id,
        date=content.date,
        start=content.start,
        end=content.end,
        title=content.title or DEFAULT_TITLE,
        location=content.location,
        cancelled=content.cancelled,
        on_schedule=call.published is not None and not call.published.cancelled,
        published_at=rec.published_at,
        invited=len(content.user_ids),
        items=len(items),
        open_items=sum(1 for n in items if n.status == "open"),
    )


def _people(
    part: ShowPartition, who: dict[str, str | None], user_ids: list[str] | None = None
) -> list[MeetingPerson]:
    members = {m.user_id: m for m in part.members}
    ids = user_ids if user_ids is not None else [m.user_id for m in part.members if m.role != "cast"]
    out = [
        MeetingPerson(user_id=u, name=who.get(u), role=members[u].role, title=members[u].title)
        for u in ids
        if u in members
    ]
    return sorted(out, key=lambda p: (p.role != "staff", (p.name or "").lower()))


def get_home(ctx: Ctx, user: User, show_id: str) -> MeetingsHome:
    from places_please.services.tech import local_now

    access = dept_service.team_access(ctx, show_id, user)
    staff = _is_staff(access)
    part = ctx.store.load_show(show_id)
    today, _ = local_now(access.show.timezone)
    upcoming: list[MeetingSummary] = []
    past: list[MeetingSummary] = []
    for call in _meeting_calls(part):
        if not (staff or _invited(call, user.user_id)):
            continue
        summary = _summary(call, _record(part, call), part, staff)
        if summary is None or (summary.cancelled and not staff):
            continue
        (upcoming if summary.date >= today else past).append(summary)
    upcoming.sort(key=lambda m: (m.date, m.start))
    past.sort(key=lambda m: (m.date, m.start), reverse=True)
    depts = dept_service.departments(part)
    open_notes = [n for n in part.of(DeptNote) if n.status == "open" and not n.draft]
    who = dept_service.names(ctx, part) if staff else {}
    return MeetingsHome(
        upcoming=upcoming,
        past=past,
        can_edit=access.can("schedule:edit") and access.show.status != "archived",
        open=[
            MeetingDeptCount(key=d.key, name=d.name, open=sum(1 for n in open_notes if n.department == d.key))
            for d in depts
        ],
        team=_people(part, who) if staff else [],
        departments=depts if staff else [],
        mine=dept_service.mine(depts, user.user_id),
    )


def _sections(
    part: ShowPartition,
    call: Call,
    rec: Meeting,
    depts: list[Department],
    who: dict[str, str | None],
    access: ShowAccess,
    user_id: str,
) -> list[MeetingSection]:
    staff = _is_staff(access)
    notes = part.of(DeptNote)
    here = [
        n for n in notes if n.source == "meeting" and n.source_id == call.call_id and (staff or not n.draft)
    ]
    # Open items from elsewhere that were out by the time the notes went out (or now, while a draft), so a
    # past meeting reads as it did.
    cutoff = rec.published_at or "9999"
    carried = [
        n
        for n in notes
        if n.source_id != call.call_id and not n.draft and n.status == "open" and n.created_at < cutoff
    ]
    meeting_dates = {c.call_id: c.date for c in _meeting_calls(part)}
    report_dates = {r.report_id: r.date for r in part.of(Report)}

    def view(n: DeptNote) -> DeptNoteView:
        v = dept_service.note_view(n, depts, who, access, user_id)
        v.source_date = (meeting_dates if n.source == "meeting" else report_dates).get(n.source_id)
        return v

    show_minutes = staff or rec.published_at is not None
    mine = set(dept_service.mine(depts, user_id))
    extra = ({n.department for n in here} | set(rec.minutes)) - {d.key for d in depts}
    out = []
    for d in [*depts, *(Department(key=k, name=k) for k in sorted(extra))]:
        out.append(
            MeetingSection(
                key=d.key,
                name=d.name,
                minutes=(rec.minutes.get(d.key) or None) if show_minutes else None,
                items=[view(n) for n in sorted(here, key=lambda n: n.created_at) if n.department == d.key],
                carried=[
                    view(n) for n in sorted(carried, key=lambda n: n.created_at) if n.department == d.key
                ],
                mine=d.key in mine,
            )
        )
    return out


def _changed_since_sent(part: ShowPartition, call: Call, rec: Meeting) -> bool:
    """Whether staff changed the topics, minutes or items since the notes went out. A department
    marking an item done doesn't count: that's already live for everyone."""
    if not rec.published_at:
        return False
    sent = rec.published_at
    if rec.updated_at > sent:
        return True
    return any(
        n.source == "meeting" and n.source_id == call.call_id and (n.draft or n.created_at > sent)
        for n in part.of(DeptNote)
    )


def _detail(
    ctx: Ctx, part: ShowPartition, call: Call, rec: Meeting, access: ShowAccess, user: User
) -> MeetingDetail:
    staff = _is_staff(access)
    who = dept_service.names(ctx, part)
    depts = dept_service.departments(part)
    summary = _summary(call, rec, part, staff)
    content = _content(call, staff)
    if summary is None or content is None:
        raise NotFound("That meeting wasn't found")
    return MeetingDetail(
        meeting=summary,
        topics=rec.topics,
        sections=_sections(part, call, rec, depts, who, access, user.user_id),
        invitees=_people(part, who, content.user_ids),
        can_edit=staff and access.can("schedule:edit") and access.show.status != "archived",
        published_by_name=who.get(rec.published_by) if rec.published_by else None,
        unsent_changes=staff and _changed_since_sent(part, call, rec),
    )


def get_meeting(ctx: Ctx, user: User, show_id: str, call_id: str) -> MeetingDetail:
    access = dept_service.team_access(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    call, rec = _find(part, call_id, access, user.user_id)
    return _detail(ctx, part, call, rec, access, user)


# ---- Scheduling a meeting -------------------------------------------------------------------------


class CreateMeetingBody(Model):
    date: IsoDate
    start: OptionalTime = None
    end: OptionalTime = None
    title: optional_text(120) = None  # type: ignore[valid-type]
    location: optional_text(200) = None  # type: ignore[valid-type]
    # Staff and crew to invite.
    user_ids: list[str] = Field(min_length=1, max_length=300)
    topics: list[Annotated[str, text_field(200)]] = Field(default=[], max_length=MAX_TOPICS)


def _check_invitees(part: ShowPartition, user_ids: list[str]) -> None:
    team = _team(part)
    if any(u not in team for u in user_ids):
        raise Invalid("Only staff and crew can be invited to a production meeting")


def create_meeting(ctx: Ctx, user: User, show_id: str, body: CreateMeetingBody) -> MeetingDetail:
    access = _editor(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    _check_invitees(part, body.user_ids)
    if not body.start or not body.end:
        raise Invalid("Give the meeting a start and end time")
    call = schedule.create_call(
        ctx,
        user,
        show_id,
        schedule.CreateCallBody(
            date=body.date,
            start=body.start,
            end=body.end,
            type="meeting",
            title=body.title,
            location=body.location,
            groups=[],
            user_ids=body.user_ids,
        ),
    )
    rec = Meeting(call_id=call.call_id, show_id=show_id, topics=body.topics, updated_at=now_iso())
    ctx.store.put_show_record(rec, call.call_id)
    part = ctx.store.load_show(show_id)
    return _detail(ctx, part, call, rec, access, user)


class UpdateMeetingBody(Model):
    topics: list[Annotated[str, text_field(200)]] | None = Field(default=None, max_length=MAX_TOPICS)
    # Department key -> what they reported. Only the departments given change; "" clears one.
    minutes: dict[str, Annotated[str, Field(max_length=MAX_MINUTES)]] | None = None
    # Replaces who's invited (staff and crew). The call changes too; publish the schedule to tell them.
    user_ids: list[str] | None = Field(default=None, min_length=1, max_length=300)


def update_meeting(
    ctx: Ctx, user: User, show_id: str, call_id: str, body: UpdateMeetingBody
) -> MeetingDetail:
    access = _editor(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    call, rec = _find(part, call_id, access, user.user_id)
    if body.user_ids is not None:
        _check_invitees(part, body.user_ids)
        call = schedule.update_call(
            ctx, user, show_id, call_id, schedule.UpdateCallBody(user_ids=body.user_ids)
        )
    update: dict[str, object] = {"updated_at": now_iso()}
    if body.topics is not None:
        update["topics"] = [t.strip() for t in body.topics if t.strip()]
    if body.minutes is not None:
        known = {d.key for d in dept_service.departments(part)} | set(rec.minutes)
        if any(k not in known for k in body.minutes):
            raise Invalid("Minutes can only be for the show's departments")
        merged = {**rec.minutes, **{k: v.strip() for k, v in body.minutes.items()}}
        update["minutes"] = {k: v for k, v in merged.items() if v}
    if body.topics is not None or body.minutes is not None:
        rec = rec.model_copy(update=update)
        ctx.store.put_show_record(rec, call_id)
    part = ctx.store.load_show(show_id)
    return _detail(ctx, part, call, rec, access, user)


# ---- Action items ---------------------------------------------------------------------------------


class MeetingItemIn(Model):
    department: Annotated[str, text_field(40)]
    text: Annotated[str, text_field(dept_service.MAX_NOTE_LENGTH)]
    owner_id: str | None = None


class AddMeetingItemsBody(Model):
    items: list[MeetingItemIn] = Field(min_length=1, max_length=100)


def add_items(
    ctx: Ctx, user: User, show_id: str, call_id: str, body: AddMeetingItemsBody
) -> list[DeptNoteView]:
    """Action items filed in a meeting stay drafts (invitees don't see them) until the notes go out.
    After that, new ones are out at once and go in the next "updated" email."""
    access = _editor(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    call, rec = _find(part, call_id, access, user.user_id)
    existing = sum(1 for n in part.of(DeptNote) if n.source == "meeting" and n.source_id == call_id)
    if existing + len(body.items) > MAX_NOTES_PER_MEETING:
        raise Invalid(f"One meeting can hold at most {MAX_NOTES_PER_MEETING} action items")
    team = _team(part)
    if any(i.owner_id and i.owner_id not in team for i in body.items):
        raise Invalid("An action item's owner has to be on the staff or crew")
    depts = dept_service.departments(part)
    notes = dept_service.new_notes(
        show_id,
        user,
        "meeting",
        call_id,
        depts,
        [(i.department, i.text, i.owner_id) for i in body.items],
        draft=rec.published_at is None,
    )
    ctx.store.put_dept_notes(notes)
    who = dept_service.names(ctx, part)
    return [dept_service.note_view(n, depts, who, access, user.user_id) for n in notes]


def delete_item(ctx: Ctx, user: User, show_id: str, call_id: str, note_id: str) -> None:
    _editor(ctx, show_id, user)
    note = ctx.store.get_dept_note(show_id, note_id)
    if not note or note.source != "meeting" or note.source_id != call_id:
        raise NotFound("That action item wasn't found")
    ctx.store.delete_dept_notes(show_id, [note_id])


# ---- Sending the notes ----------------------------------------------------------------------------


class MeetingPublishResult(Model):
    meeting: MeetingDetail
    # Invited people it went to (by email, push or both).
    recipients: int


def _when(content: CallContent) -> str:
    return f"{mailer.pretty_date(content.date)}, {mailer.pretty_time(content.start)}"


def meeting_email(
    to: str,
    show_name: str,
    title: str,
    day: str,
    when: str,
    topics: list[str],
    sections: list[MeetingSection],
    user_id: str,
    url: str,
    resent: bool,
) -> Email:
    """The notes, with the reader's own action items first: ones they own, or unowned ones in their
    departments."""

    def theirs(n: DeptNoteView) -> bool:
        return n.owner_id == user_id or (
            n.owner_id is None and any(s.mine and s.key == n.department for s in sections)
        )

    yours = [n for s in sections for n in [*s.items, *s.carried] if n.status == "open" and theirs(n)]
    heading = f"{title}, {when}"
    subject = f"{show_name}: {'Updated: ' if resent else ''}{title} notes, {day}"

    def item_line(n: DeptNoteView, carried: bool = False) -> str:
        box = "[x]" if n.status == "done" else "[ ]"
        owner = f" ({n.owner_name})" if n.owner_name else ""
        since = f" (open since {mailer.pretty_date(n.source_date)})" if carried and n.source_date else ""
        return f"{box} {n.text}{owner}{since}"

    def h4(label: str) -> str:
        return (
            '<h4 style="margin:16px 0 4px;font-size:12px;letter-spacing:.08em;text-transform:uppercase;'
            f'color:#5C554D;border-bottom:1px solid #E6E0D6;padding-bottom:2px">{escape(label)}</h4>'
        )

    def ul(lines: list[str]) -> str:
        return (
            '<ul style="margin:0;padding-left:18px">'
            + "".join(f"<li>{escape(x)}</li>" for x in lines)
            + "</ul>"
        )

    text: list[str] = []
    html: list[str] = []
    if yours:
        text += ["YOUR ACTION ITEMS", *(item_line(n) for n in yours), ""]
        html.append(
            '<div style="margin:0 0 12px;padding:8px 10px;background:#F1EAF2;border:1px solid #B9A6C6;'
            'border-radius:4px"><p style="margin:0 0 4px;font-size:12px;letter-spacing:.08em;'
            'text-transform:uppercase;color:#6D3B8E">Your action items</p>'
            + ul([item_line(n) for n in yours])
            + "</div>"
        )
    if topics:
        text += ["TOPICS", *(f"- {t}" for t in topics), ""]
        html += [h4("Topics"), ul(topics)]
    quiet = []
    for s in sections:
        lines = [item_line(n) for n in s.items] + [item_line(n, True) for n in s.carried]
        if not s.minutes and not lines:
            quiet.append(s.name)
            continue
        text.append(s.name.upper())
        html.append(h4(s.name))
        if s.minutes:
            text.append(s.minutes)
            html.append(f'<p style="margin:0 0 4px;white-space:pre-line">{escape(s.minutes)}</p>')
        if lines:
            text += lines
            html.append(ul(lines))
        text.append("")
    if quiet:
        text += [f"{', '.join(quiet)}: nothing to report.", ""]
        html += [h4(", ".join(quiet)), '<p style="margin:0">Nothing to report.</p>']
    text.append(url)
    body = (
        '<!doctype html><html><body style="margin:0;background:#FAF7F2">'
        "<div style=\"font-family:'IBM Plex Sans',system-ui,sans-serif;max-width:560px;margin:0 auto;"
        'padding:28px 20px;color:#1E1A16;line-height:1.5">'
        '<p style="margin:0 0 20px;font-family:Georgia,serif;font-weight:700;font-size:18px;color:#221D1A">'
        "Places, Please</p>"
        f'<h2 style="margin:0 0 12px;font-family:Georgia,serif;font-size:22px">{escape(show_name)}: '
        f"{escape(heading)}</h2>"
        + "".join(html)
        + f'<p style="margin:24px 0"><a href="{escape(url)}" style="display:inline-block;background:#6D3B8E;'
        'color:#fff;padding:12px 20px;border-radius:6px;text-decoration:none;font-weight:700">'
        "Open in Places, Please</a></p></div></body></html>"
    )
    return Email(to=to, subject=subject, text="\n".join(text).strip(), html=body)


def publish_notes(ctx: Ctx, user: User, show_id: str, call_id: str) -> MeetingPublishResult:
    """Sends the notes to everyone invited, each with their own action items first. Sending again sends
    them as updated."""
    access = _editor(ctx, show_id, user)
    show: Show = access.show
    part = ctx.store.load_show(show_id)
    call, rec = _find(part, call_id, access, user.user_id)
    content = schedule.content_of(call)
    if content.cancelled:
        raise Invalid("This meeting is cancelled")
    resent = rec.published_at is not None
    stamp = now_iso()
    rec = rec.model_copy(update={"published_at": stamp, "published_by": user.user_id, "updated_at": stamp})
    ctx.store.put_show_record(rec, call_id)
    drafts = [n for n in part.of(DeptNote) if n.source == "meeting" and n.source_id == call_id and n.draft]
    if drafts:
        ctx.store.put_dept_notes([n.model_copy(update={"draft": False}) for n in drafts])
    part = ctx.store.load_show(show_id)
    who = dept_service.names(ctx, part)
    depts = dept_service.departments(part)
    title = content.title or DEFAULT_TITLE
    when = _when(content)
    url = ctx.link(f"/shows/{show_id}/meetings/{call_id}")
    team = _team(part)
    recipients = [u for u in content.user_ids if u in team]
    for person in ctx.store.get_users(set(recipients)):
        # Each person's view: their departments marked, and only what they may see.
        member = next((m for m in part.members if m.user_id == person.user_id), None)
        their_access = ShowAccess(
            show=show, role=member.role if member else None, membership=member, via_admin=False
        )
        sections = _sections(part, call, rec, depts, who, their_access, person.user_id)
        email = meeting_email(
            person.email,
            show.name,
            title,
            mailer.pretty_date(content.date),
            when,
            rec.topics,
            sections,
            person.user_id,
            url,
            resent,
        )
        open_mine = sum(
            1
            for s in sections
            for n in [*s.items, *s.carried]
            if n.status == "open" and (n.owner_id == person.user_id or (n.owner_id is None and s.mine))
        )
        message = PushMessage(
            title=f"{show.name} · {title} notes{' (updated)' if resent else ''}",
            body=f"{open_mine} open action item{'s' if open_mine != 1 else ''} for you"
            if open_mine
            else "No action items for you",
            url=url,
            tag=f"meeting-{call_id}",
        )
        deliver(ctx, person, "reports", email, message)
    return MeetingPublishResult(
        meeting=_detail(ctx, part, call, rec, access, user), recipients=len(recipients)
    )


# This feature's per-company switch (see services/features.py).
FEATURE = features.register(
    features.Toggle(
        name="meetings",
        label="Production meetings",
        hint="Production meeting agendas and notes by department.",
        default=False,
        order=60,
    )
)
