"""Rehearsal and performance reports: the stage manager's nightly report to staff and crew.

A report covers one rehearsal or performance: when it ran, what was worked (or house and curtain times),
who was absent or late (from attendance), general notes, and notes for each department. Department notes
are their own records (see services/departments.py), so a department marks each one done, and open ones
carry forward into the next report until someone closes them.

Staff, and crew that staff mark as report writers, write and send reports. Staff and crew receive them
by email and push, each with their own department's notes pinned at the top. Cast never see reports.
"""

from datetime import datetime
from html import escape
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import Field

from places_please import mailer
from places_please.ids import new_id, now_iso
from places_please.mailer import Email
from places_please.models import (
    Call,
    CallType,
    CheckIn,
    Department,
    DeptNote,
    Model,
    Report,
    ReportAttendee,
    ReportKind,
    Show,
    User,
)
from places_please.push import PushMessage
from places_please.services import departments as dept_service
from places_please.services import member_access
from places_please.services.base import (
    Conflict,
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
from places_please.services.schedule import content_of
from places_please.store import ShowPartition

# How far back the "new report" list offers calls.
RECENT_DAYS = 14
MAX_NOTES_PER_REPORT = 200
CALL_LABELS: dict[CallType, str] = {
    "rehearsal": "Rehearsal",
    "music": "Music rehearsal",
    "choreography": "Choreography",
    "run": "Run",
    "tech": "Tech",
    "dress": "Dress rehearsal",
    "performance": "Performance",
    "strike": "Strike",
    "fitting": "Fittings",
    "meeting": "Production meeting",
}
KIND_LABELS: dict[ReportKind, str] = {"rehearsal": "Rehearsal report", "performance": "Performance report"}


# ---- Who can do what ------------------------------------------------------------------------------


REPORT_WRITER = member_access.register(
    member_access.AccessGrant(
        name="reports",
        label="Can write rehearsal reports",
        hint="They can write and send the nightly report, e.g. an ASM.",
        roles=("crew",),
        role_error="Only crew can be marked as report writers; staff can write reports already",
    )
)


def can_write(access: ShowAccess) -> bool:
    if access.role == "staff":
        return True
    m = access.membership
    return bool(access.role == "crew" and m and m.has(REPORT_WRITER.name))


def _writer(ctx: Ctx, show_id: str, user: User) -> ShowAccess:
    access = dept_service.team_access(ctx, show_id, user).require_open()
    if not can_write(access):
        raise Forbidden("Only staff and report writers can write reports")
    return access


def _report(part: ShowPartition, report_id: str) -> Report:
    report = next((r for r in part.of(Report) if r.report_id == report_id), None)
    if not report:
        raise NotFound("That report wasn't found")
    return report


# ---- Views ----------------------------------------------------------------------------------------


class ReportSummary(Report):
    created_by_name: str | None = None
    sent_by_name: str | None = None
    note_count: int = 0


class CallOption(Model):
    """A recent call a report can be written for."""

    call_id: str
    date: str
    type: CallType
    label: str
    start: str
    end: str
    has_report: bool = False


class DepartmentCount(Model):
    key: str
    name: str
    open: int


class ReportsHome(Model):
    # Writers see drafts too; everyone else only what's been sent. Newest first.
    reports: list[ReportSummary]
    can_write: bool
    # Writers: recent calls to start a report from.
    calls: list[CallOption] = []
    # Open notes per department, across every sent report (and meeting).
    open: list[DepartmentCount]
    # The caller's own departments.
    mine: list[str]


class AttendeeView(ReportAttendee):
    name: str | None = None


class Section(Model):
    key: str
    name: str
    # Notes filed in this report.
    notes: list[DeptNoteView]
    # Still open from earlier reports or meetings.
    carried: list[DeptNoteView]
    mine: bool = False


class ReportDetail(Model):
    report: ReportSummary
    attendance: list[AttendeeView]
    sections: list[Section]
    can_edit: bool
    can_send: bool
    # How many staff and crew it goes to.
    recipients: int


def _names(ctx: Ctx, part: ShowPartition) -> dict[str, str | None]:
    return dept_service.names(ctx, part)


def _summary(r: Report, part: ShowPartition, who: dict[str, str | None]) -> ReportSummary:
    return ReportSummary(
        **r.model_dump(),
        created_by_name=who.get(r.created_by),
        sent_by_name=who.get(r.sent_by) if r.sent_by else None,
        note_count=sum(1 for n in part.of(DeptNote) if n.source_id == r.report_id),
    )


def _local_time(iso: str, timezone: str) -> str:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(ZoneInfo(timezone)).strftime("%H:%M")


def live_attendance(part: ShowPartition, show: Show, date: str) -> list[ReportAttendee]:
    """Who was absent, late or left early that day, from attendance and what people told us ahead."""
    out = []
    for c in part.checkins:
        if c.date != date:
            continue
        entry = _attendee(c, show.timezone)
        if entry:
            out.append(entry)
    order = {"absent": 0, "late": 1, "left_early": 2}
    return sorted(out, key=lambda a: (order[a.status], a.time or ""))


def _attendee(c: CheckIn, timezone: str) -> ReportAttendee | None:
    if c.status == "absent" or (c.report == "absent" and c.status is None):
        return ReportAttendee(user_id=c.user_id, status="absent")
    if c.status == "late" or (c.report == "late" and c.status is None):
        when = _local_time(c.arrived_at, timezone) if c.arrived_at else c.report_time
        return ReportAttendee(user_id=c.user_id, status="late", time=when)
    if c.report == "leave_early":
        return ReportAttendee(user_id=c.user_id, status="left_early", time=c.report_time)
    return None


def _recipients(part: ShowPartition) -> list[str]:
    return [m.user_id for m in part.members if m.role in ("staff", "crew")]


def _calls(ctx: Ctx, part: ShowPartition, show: Show) -> list[CallOption]:
    from places_please.services.tech import local_now

    today, _ = local_now(show.timezone)
    earliest = (
        datetime.fromordinal(datetime.fromisoformat(today).toordinal() - RECENT_DAYS).date().isoformat()
    )
    reported = {r.call_id for r in part.of(Report) if r.call_id}
    out = []
    for call in part.calls:
        content = call.published or content_of(call)
        if content.cancelled or not (earliest <= content.date <= today):
            continue
        if content.type in ("strike", "fitting", "meeting"):
            continue
        out.append(
            CallOption(
                call_id=call.call_id,
                date=content.date,
                type=content.type,
                label=content.title or CALL_LABELS[content.type],
                start=content.start,
                end=content.end,
                has_report=call.call_id in reported,
            )
        )
    return sorted(out, key=lambda c: (c.date, c.start), reverse=True)


def get_home(ctx: Ctx, user: User, show_id: str) -> ReportsHome:
    access = dept_service.team_access(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    who = _names(ctx, part)
    writer = can_write(access)
    reports = [_summary(r, part, who) for r in part.of(Report) if writer or r.sent_at]
    reports.sort(key=lambda r: (r.date, r.created_at), reverse=True)
    depts = dept_service.departments(part)
    open_notes = [n for n in part.of(DeptNote) if n.status == "open" and not n.draft]
    counts = [
        DepartmentCount(key=d.key, name=d.name, open=sum(1 for n in open_notes if n.department == d.key))
        for d in depts
    ]
    open_show = access.show.status != "archived"
    return ReportsHome(
        reports=reports,
        can_write=writer and open_show,
        calls=_calls(ctx, part, access.show) if writer and open_show else [],
        open=counts,
        mine=dept_service.mine(depts, user.user_id),
    )


def _sections(
    part: ShowPartition,
    report: Report,
    depts: list[Department],
    who: dict[str, str | None],
    access: ShowAccess,
    user_id: str,
) -> list[Section]:
    notes = part.of(DeptNote)
    here = [n for n in notes if n.source_id == report.report_id]
    # Open notes from other reports and meetings that had gone out by the time this one was written
    # (or, once it's sent, by then), so an old report reads as it did.
    cutoff = report.sent_at or "9999"
    carried = [
        n
        for n in notes
        if n.source_id != report.report_id and not n.draft and n.created_at < cutoff and n.status == "open"
    ]
    dates = {r.report_id: r.date for r in part.of(Report)}

    def view(n: DeptNote) -> DeptNoteView:
        v = dept_service.note_view(n, depts, who, access, user_id)
        v.source_date = dates.get(n.source_id) if n.source == "report" else None
        return v

    out = []
    mine = set(dept_service.mine(depts, user_id))
    extra = {n.department for n in here} - {d.key for d in depts}
    for d in [*depts, *(Department(key=k, name=k) for k in sorted(extra))]:
        out.append(
            Section(
                key=d.key,
                name=d.name,
                notes=[view(n) for n in sorted(here, key=lambda n: n.created_at) if n.department == d.key],
                carried=[
                    view(n) for n in sorted(carried, key=lambda n: n.created_at) if n.department == d.key
                ],
                mine=d.key in mine,
            )
        )
    return out


def get_report(ctx: Ctx, user: User, show_id: str, report_id: str) -> ReportDetail:
    access = dept_service.team_access(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    report = _report(part, report_id)
    writer = can_write(access)
    if not report.sent_at and not writer:
        raise NotFound("That report wasn't found")
    who = _names(ctx, part)
    depts = dept_service.departments(part)
    attendance = (
        report.attendance
        if report.attendance is not None
        else live_attendance(part, access.show, report.date)
    )
    open_show = access.show.status != "archived"
    return ReportDetail(
        report=_summary(report, part, who),
        attendance=[AttendeeView(**a.model_dump(), name=who.get(a.user_id)) for a in attendance],
        sections=_sections(part, report, depts, who, access, user.user_id),
        can_edit=writer and open_show,
        can_send=writer and open_show,
        recipients=len(_recipients(part)),
    )


# ---- Writing ---------------------------------------------------------------------------------------


class CreateReportBody(Model):
    # Start from a call: its date, times and scenes fill in. Or give a date (and kind) instead.
    call_id: str | None = None
    date: IsoDate | None = None
    kind: ReportKind | None = None
    title: optional_text(100) = None  # type: ignore[valid-type]


def _worked(call: Call, part: ShowPartition) -> str | None:
    content = call.published or content_of(call)
    scenes = {s.scene_id: s for s in part.scenes}
    seen: list[str] = []
    for block in content.blocks:
        for sid in block.scene_ids:
            s = scenes.get(sid)
            label = f"{s.number} {s.name}".strip() if s else None
            if label and label not in seen:
                seen.append(label)
        if block.label and not block.scene_ids and block.label not in seen:
            seen.append(block.label)
    return ", ".join(seen) or None


def create_report(ctx: Ctx, user: User, show_id: str, body: CreateReportBody) -> Report:
    _writer(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    stamp = now_iso()
    fields: dict[str, object] = {}
    if body.call_id:
        call = next((c for c in part.calls if c.call_id == body.call_id), None)
        if not call:
            raise NotFound("That call wasn't found")
        content = call.published or content_of(call)
        kind: ReportKind = body.kind or ("performance" if content.type == "performance" else "rehearsal")
        fields = {
            "date": content.date,
            "title": body.title or content.title or CALL_LABELS[content.type],
            "call_id": call.call_id,
        }
        if kind == "performance":
            fields["curtain_up"] = content.start
        else:
            fields |= {"start": content.start, "end": content.end, "worked": _worked(call, part)}
    elif body.date:
        kind = body.kind or "rehearsal"
        fields = {
            "date": body.date,
            "title": body.title or ("Performance" if kind == "performance" else "Rehearsal"),
        }
    else:
        raise Invalid("Pick a call, or give the report a date")
    report = Report.model_validate(
        {
            **fields,
            "report_id": new_id(),
            "show_id": show_id,
            "kind": kind,
            "created_by": user.user_id,
            "created_at": stamp,
            "updated_at": stamp,
        }
    )
    ctx.store.put_report(report)
    return report


class UpdateReportBody(Model):
    title: optional_text(100) = None  # type: ignore[valid-type]
    date: IsoDate | None = None
    kind: ReportKind | None = None
    start: OptionalTime = None
    end: OptionalTime = None
    worked: optional_text(1000) = None  # type: ignore[valid-type]
    house_open: OptionalTime = None
    curtain_up: OptionalTime = None
    intermission_start: OptionalTime = None
    intermission_end: OptionalTime = None
    curtain_down: OptionalTime = None
    house_count: Annotated[int, Field(ge=0, le=100_000)] | None = None
    general: optional_text(4000) = None  # type: ignore[valid-type]


def update_report(ctx: Ctx, user: User, show_id: str, report_id: str, body: UpdateReportBody) -> Report:
    _writer(ctx, show_id, user)
    report = ctx.store.get_report(show_id, report_id)
    if not report:
        raise NotFound("That report wasn't found")
    update: dict[str, object] = {k: getattr(body, k) for k in body.model_fields_set}
    for required in ("title", "date", "kind"):
        if required in update and update[required] is None:
            del update[required]
    report = report.model_copy(update={**update, "updated_at": now_iso()})
    ctx.store.put_report(report)
    return report


def delete_report(ctx: Ctx, user: User, show_id: str, report_id: str) -> None:
    """Drafts only: a sent report is part of the show's record."""
    _writer(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    report = _report(part, report_id)
    if report.sent_at:
        raise Conflict("This report has been sent, so it can't be deleted")
    ctx.store.delete_dept_notes(show_id, [n.note_id for n in part.of(DeptNote) if n.source_id == report_id])
    ctx.store.delete_report(show_id, report_id)


class NoteIn(Model):
    department: Annotated[str, text_field(40)]
    text: Annotated[str, text_field(dept_service.MAX_NOTE_LENGTH)]
    owner_id: str | None = None


class AddNotesBody(Model):
    notes: list[NoteIn] = Field(min_length=1, max_length=100)


def add_notes(ctx: Ctx, user: User, show_id: str, report_id: str, body: AddNotesBody) -> list[DeptNoteView]:
    access = _writer(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    report = _report(part, report_id)
    existing = sum(1 for n in part.of(DeptNote) if n.source_id == report_id)
    if existing + len(body.notes) > MAX_NOTES_PER_REPORT:
        raise Invalid(f"One report can hold at most {MAX_NOTES_PER_REPORT} notes")
    depts = dept_service.departments(part)
    notes = dept_service.new_notes(
        show_id,
        user,
        "report",
        report_id,
        depts,
        [(n.department, n.text, n.owner_id) for n in body.notes],
        draft=not report.sent_at,
    )
    ctx.store.put_dept_notes(notes)
    who = _names(ctx, part)
    return [dept_service.note_view(n, depts, who, access, user.user_id) for n in notes]


def update_note(
    ctx: Ctx, user: User, show_id: str, note_id: str, body: dept_service.UpdateNoteBody
) -> DeptNoteView:
    access = dept_service.team_access(ctx, show_id, user)
    return dept_service.update_note(ctx, user, show_id, note_id, body, may_edit=can_write(access))


def delete_note(ctx: Ctx, user: User, show_id: str, report_id: str, note_id: str) -> None:
    _writer(ctx, show_id, user)
    note = ctx.store.get_dept_note(show_id, note_id)
    if not note or note.source_id != report_id:
        raise NotFound("That note wasn't found")
    ctx.store.delete_dept_notes(show_id, [note_id])


# ---- Sending --------------------------------------------------------------------------------------


class SendResult(Model):
    report: Report
    # Staff and crew it went to (by email, push or both).
    recipients: int


def _clock(hhmm: str | None) -> str | None:
    return mailer.pretty_time(hhmm) if hhmm else None


def facts(
    report: Report, attendance: list[ReportAttendee], who: dict[str, str | None]
) -> list[tuple[str, str]]:
    """The report's top lines as (label, value), for email and MCP."""
    out: list[tuple[str, str]] = []
    if report.kind == "performance":
        for label, value in (
            ("House open", _clock(report.house_open)),
            ("Curtain up", _clock(report.curtain_up)),
            (
                "Intermission",
                f"{_clock(report.intermission_start)} to {_clock(report.intermission_end)}"
                if report.intermission_start and report.intermission_end
                else _clock(report.intermission_start),
            ),
            ("Curtain down", _clock(report.curtain_down)),
            ("House", f"{report.house_count}" if report.house_count is not None else None),
        ):
            if value:
                out.append((label, value))
    else:
        if report.start or report.end:
            out.append(("Ran", " to ".join(t for t in (_clock(report.start), _clock(report.end)) if t)))
        if report.worked:
            out.append(("Worked", report.worked))

    def name(uid: str) -> str:
        return who.get(uid) or "Someone"

    absent = [name(a.user_id) for a in attendance if a.status == "absent"]
    late = [
        f"{name(a.user_id)}" + (f" ({_clock(a.time)})" if a.time else "")
        for a in attendance
        if a.status == "late"
    ]
    left = [
        f"{name(a.user_id)}" + (f" ({_clock(a.time)})" if a.time else "")
        for a in attendance
        if a.status == "left_early"
    ]
    if absent:
        out.append(("Absent", ", ".join(absent)))
    if late:
        out.append(("Late", ", ".join(late)))
    if left:
        out.append(("Left early", ", ".join(left)))
    return out


def report_email(
    to: str,
    show_name: str,
    report: Report,
    top: list[tuple[str, str]],
    sections: list[Section],
    mine: list[str],
    url: str,
    resent: bool,
) -> Email:
    heading = f"{KIND_LABELS[report.kind]}, {mailer.pretty_date(report.date)}"
    subject = f"{show_name}: {'Updated: ' if resent else ''}{heading.lower().capitalize()}"
    pinned = []
    for s in sections:
        if s.key in mine:
            parts = []
            if s.notes:
                parts.append(f"{len(s.notes)} new note{'s' if len(s.notes) != 1 else ''}")
            if s.carried:
                parts.append(f"{len(s.carried)} still open")
            pinned.append(f"For {s.name} (you): {', '.join(parts) if parts else 'no notes'}.")
    lines = [*pinned, "", report.title]
    html = [
        *(
            f'<p style="margin:0 0 10px;padding:8px 10px;background:#F1EAF2;border:1px solid #B9A6C6;'
            f'border-radius:4px">{escape(p)}</p>'
            for p in pinned
        ),
        f'<h3 style="margin:18px 0 6px;font-family:Georgia,serif;font-size:17px">{escape(report.title)}</h3>',
    ]
    for label, value in top:
        lines.append(f"{label}: {value}")
        html.append(f'<p style="margin:0 0 2px"><b>{escape(label)}:</b> {escape(value)}</p>')

    def h4(label: str) -> str:
        return (
            '<h4 style="margin:16px 0 4px;font-size:12px;letter-spacing:.08em;text-transform:uppercase;'
            f'color:#5C554D;border-bottom:1px solid #E6E0D6;padding-bottom:2px">{escape(label)}</h4>'
        )

    if report.general:
        lines += ["", "GENERAL", report.general]
        html += [h4("General"), f'<p style="margin:0;white-space:pre-line">{escape(report.general)}</p>']
    quiet = []
    for s in sorted(sections, key=lambda s: s.key not in mine):
        if not s.notes and not s.carried:
            quiet.append(s.name)
            continue
        lines += ["", s.name.upper()]
        html.append(h4(s.name))
        items = [(n.text, "") for n in s.notes] + [(n.text, " (still open)") for n in s.carried]
        lines += [f"- {t}{tag}" for t, tag in items]
        html.append(
            '<ul style="margin:0;padding-left:18px">'
            + "".join(
                f'<li>{escape(t)}<span style="color:#5C554D">{escape(tag)}</span></li>' for t, tag in items
            )
            + "</ul>"
        )
    if quiet:
        lines += ["", f"{', '.join(quiet)}: no notes, thank you."]
        html += [h4(", ".join(quiet)), '<p style="margin:0">No notes, thank you.</p>']
    lines += ["", url]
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
    return Email(to=to, subject=subject, text="\n".join(lines).strip(), html=body)


def send_report(ctx: Ctx, user: User, show_id: str, report_id: str) -> SendResult:
    """Sends the report to every staff and crew member. Sending again sends it as updated."""
    access = _writer(ctx, show_id, user)
    show = access.show
    part = ctx.store.load_show(show_id)
    report = _report(part, report_id)
    resent = bool(report.sent_at)
    stamp = now_iso()
    attendance = (
        report.attendance if report.attendance is not None else live_attendance(part, show, report.date)
    )
    report = report.model_copy(
        update={
            "attendance": attendance,
            "sent_at": report.sent_at or stamp,
            "sent_by": report.sent_by or user.user_id,
            "updated_at": stamp,
        }
    )
    ctx.store.put_report(report)
    drafts = [n for n in part.of(DeptNote) if n.source_id == report_id and n.draft]
    if drafts:
        ctx.store.put_dept_notes([n.model_copy(update={"draft": False}) for n in drafts])
        part = ctx.store.load_show(show_id)
    # Keep the edited copy in the partition so the sections read from it.
    others: list[Model] = [r for r in part.of(Report) if r.report_id != report_id]
    part.features[Report] = [*others, report]
    who = _names(ctx, part)
    depts = dept_service.departments(part)
    top = facts(report, attendance, who)
    url = ctx.link(f"/shows/{show_id}/reports/{report_id}")
    recipients = _recipients(part)
    for person in ctx.store.get_users(set(recipients)):
        sections = _sections(part, report, depts, who, access, person.user_id)
        mine = dept_service.mine(depts, person.user_id)
        email = report_email(person.email, show.name, report, top, sections, mine, url, resent)
        mine_new = sum(len(s.notes) for s in sections if s.key in mine)
        named = [s.name.lower() for s in sections if s.key in mine and s.notes]
        if mine_new:
            body = f"{mine_new} {' and '.join(named)} note{'s' if mine_new != 1 else ''}"
        else:
            body = f"{report.title}: no new notes for you"
        message = PushMessage(
            title=f"{show.name} · {KIND_LABELS[report.kind]}{' (updated)' if resent else ''}",
            body=body,
            url=url,
            tag=f"report-{report_id}",
        )
        deliver(ctx, person, "reports", email, message)
    return SendResult(report=report, recipients=len(recipients))
