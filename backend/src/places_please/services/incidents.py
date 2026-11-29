"""Incident log: injuries, illness, hazards and other problems at rehearsals and performances.

Staff file reports from the Safety tab; cast and crew can send a private one from "Report a problem" and
see only their own, with any replies meant for them. Reading the log is for staff with the "incidents"
access, plus the show's stage managers and director, who always can. Company admins can read every report,
and once a show is archived they are the only ones who can.

A report is never edited after it's filed: follow-ups are added as notes. It stays open until someone marks
it resolved, and a report involving a minor can't be resolved until someone has ticked "Guardian told".
Reports delete themselves seven years after they were filed.
"""

import re
from typing import Annotated

from pydantic import Field

from places_please.ids import new_id, now_epoch, now_iso
from places_please.incident_store import (
    FollowUp,
    GuardianTold,
    Incident,
    IncidentKind,
    IncidentStatus,
    IncidentStore,
)
from places_please.models import EmergencyContact, Membership, Model, Show, User
from places_please.services import features, member_access
from places_please.services.base import (
    Conflict,
    Ctx,
    Forbidden,
    Invalid,
    NotFound,
    ShowAccess,
    optional_text,
    readable_show,
    text,
)
from places_please.services.safety import _db as safety_db
from places_please.services.safety import _log as log_safety_view

KEEP_SECONDS = 7 * 365 * 24 * 60 * 60 + 2 * 24 * 60 * 60  # seven years, leap days included

FEATURE = features.register(
    features.Toggle(
        name="incidents",
        label="Incident log",
        hint="Log injuries and other problems, tell guardians, and let cast report problems privately.",
        default=False,
        order=70,
    )
)

ACCESS = member_access.register(
    member_access.AccessGrant(
        name="incidents",
        label="Can see incident reports",
        hint="Stage managers and the director always can",
        roles=("staff",),
        role_error="Only staff can see incident reports",
        feature=FEATURE,
    )
)

_RUNS_SAFETY = re.compile(r"stage\s*manag|^\s*(p|a)?sm\s*$|^\s*(co-?)?director\s*$", re.IGNORECASE)


def runs_safety(m: Membership) -> bool:
    """The show's stage managers and director, judged by their title or department."""
    return m.role == "staff" and any(_RUNS_SAFETY.search(s) for s in (m.title or "", m.department or ""))


def _store(ctx: Ctx) -> IncidentStore:
    db = safety_db(ctx)
    return IncidentStore(db.table, db.db)


def _can_read(ctx: Ctx, access: ShowAccess, user: User) -> bool:
    if ctx.store.is_theater_admin(access.show.theater_id, user.user_id):
        return True
    m = access.membership
    if access.show.status != "active" or not m or m.role != "staff":
        return False
    return m.has(ACCESS.name) or runs_safety(m)


def _access(ctx: Ctx, user: User, show_id: str) -> ShowAccess:
    access = readable_show(ctx, show_id, user)
    if not features.show_on(ctx, access.show, FEATURE):
        raise Forbidden("This company doesn't use the incident log")
    return access


def _open_for_filing(access: ShowAccess) -> None:
    if access.show.status != "active":
        raise Conflict("This show is archived, so new reports can't be filed")


# ---- Views ---------------------------------------------------------------------------------------


class Involved(Model):
    user_id: str
    name: str | None = None
    minor: bool = False


class GuardianToCall(Model):
    """For a minor whose guardian hasn't been told yet: who to call."""

    user_id: str
    name: str | None = None
    contacts: list[EmergencyContact] = []


class IncidentView(Model):
    incident_id: str
    show_id: str
    show_name: str | None = None
    kind: IncidentKind
    people: list[Involved] = []
    occurred_at: str
    location: str | None = None
    what_happened: str
    action_taken: str | None = None
    filed_by_id: str
    filed_by_name: str | None = None
    private: bool = False
    filed_at: str
    status: IncidentStatus
    resolved_at: str | None = None
    resolved_by_name: str | None = None
    guardians: list[GuardianTold] = []
    # Minors whose guardian still needs telling, with their guardians' numbers. Readers only.
    guardians_pending: list[GuardianToCall] = []
    notes: list[FollowUp] = []
    # The report is the viewer's own and they can't read the rest of the log.
    mine_only: bool = False


class IncidentsPage(Model):
    # Whether the viewer reads the whole log. If not, `incidents` is only the reports they filed.
    can_read: bool
    # Whether they can file a new report (the show is active).
    can_file: bool
    incidents: list[IncidentView]
    open_count: int = 0


def _views(ctx: Ctx, show: Show, incidents: list[Incident], reader: bool) -> list[IncidentView]:
    ids = {u for i in incidents for u in i.people_ids}
    names = {u.user_id: u.name for u in ctx.store.get_users(ids)} if ids else {}
    pending = {u for i in incidents for u in i.guardians_pending()} if reader else set()
    infos = safety_db(ctx).get_many(pending) if pending else {}
    out = []
    for i in incidents:
        minors = set(i.minor_ids)
        out.append(
            IncidentView(
                incident_id=i.incident_id,
                show_id=i.show_id,
                show_name=show.name,
                kind=i.kind,
                people=[Involved(user_id=u, name=names.get(u), minor=u in minors) for u in i.people_ids],
                occurred_at=i.occurred_at,
                location=i.location,
                what_happened=i.what_happened,
                action_taken=i.action_taken,
                filed_by_id=i.filed_by_id,
                filed_by_name=i.filed_by_name,
                private=i.private,
                filed_at=i.filed_at,
                status=i.status,
                resolved_at=i.resolved_at,
                resolved_by_name=i.resolved_by_name,
                guardians=i.guardians,
                guardians_pending=[
                    GuardianToCall(
                        user_id=u,
                        name=names.get(u),
                        contacts=[c for c in (infos[u].contacts if u in infos else []) if c.guardian]
                        or (infos[u].contacts if u in infos else []),
                    )
                    for u in i.guardians_pending()
                ]
                if reader
                else [],
                notes=i.notes if reader else [n for n in i.notes if n.to_reporter],
                mine_only=not reader,
            )
        )
    return out


def _view_one(ctx: Ctx, access: ShowAccess, user: User, incident: Incident) -> IncidentView:
    reader = _can_read(ctx, access, user)
    view = _views(ctx, access.show, [incident], reader)[0]
    if view.guardians_pending:
        log_safety_view(ctx, access, user, [g.user_id for g in view.guardians_pending], "contacts")
    return view


def list_incidents(ctx: Ctx, user: User, show_id: str) -> IncidentsPage:
    access = _access(ctx, user, show_id)
    reader = _can_read(ctx, access, user)
    every = _store(ctx).list(show_id)
    shown = every if reader else [i for i in every if i.filed_by_id == user.user_id]
    views = _views(ctx, access.show, shown, reader)
    pending = sorted({g.user_id for v in views for g in v.guardians_pending})
    if pending:
        log_safety_view(ctx, access, user, pending, "contacts")
    # Open reports first, newest first within each (the store lists newest first).
    views = [v for v in views if v.status == "open"] + [v for v in views if v.status != "open"]
    return IncidentsPage(
        can_read=reader,
        can_file=access.show.status == "active",
        incidents=views,
        open_count=sum(1 for v in views if v.status == "open"),
    )


def _readable(ctx: Ctx, user: User, show_id: str, incident_id: str) -> tuple[ShowAccess, Incident]:
    access = _access(ctx, user, show_id)
    incident = _store(ctx).get(show_id, incident_id)
    if not incident:
        raise NotFound("Report not found")
    if not _can_read(ctx, access, user) and incident.filed_by_id != user.user_id:
        raise NotFound("Report not found")
    return access, incident


def get_incident(ctx: Ctx, user: User, show_id: str, incident_id: str) -> IncidentView:
    access, incident = _readable(ctx, user, show_id, incident_id)
    return _view_one(ctx, access, user, incident)


# ---- Filing --------------------------------------------------------------------------------------


class IncidentBody(Model):
    kind: IncidentKind
    people_ids: list[str] = Field(default=[], max_length=20)
    occurred_at: Annotated[str, text(40)]
    location: optional_text(200) = None  # type: ignore[valid-type]
    what_happened: Annotated[str, text(4000)]
    action_taken: optional_text(4000) = None  # type: ignore[valid-type]


def file_incident(ctx: Ctx, user: User, show_id: str, body: IncidentBody) -> IncidentView:
    access = _access(ctx, user, show_id)
    _open_for_filing(access)
    people = list(dict.fromkeys(body.people_ids))
    if people:
        members = {m.user_id: m for m in ctx.store.list_members(show_id)}
        unknown = [u for u in people if u not in members]
        if unknown:
            raise Invalid("Everyone involved has to be in this show")
    infos = safety_db(ctx).get_many(people) if people else {}
    incident = Incident(
        incident_id=new_id(),
        show_id=show_id,
        theater_id=access.show.theater_id,
        kind=body.kind,
        people_ids=people,
        minor_ids=[u for u in people if u in infos and infos[u].minor],
        occurred_at=body.occurred_at,
        location=body.location,
        what_happened=body.what_happened,
        action_taken=body.action_taken,
        filed_by_id=user.user_id,
        filed_by_name=user.name or user.email,
        private=access.role != "staff",
        filed_at=now_iso(),
        expires_at=now_epoch() + KEEP_SECONDS,
    )
    _store(ctx).put(incident)
    return _view_one(ctx, access, user, incident)


# ---- Follow-up (readers only) ----------------------------------------------------------------------


def _for_follow_up(ctx: Ctx, user: User, show_id: str, incident_id: str) -> tuple[ShowAccess, Incident]:
    access, incident = _readable(ctx, user, show_id, incident_id)
    if not _can_read(ctx, access, user):
        raise Forbidden("Only staff who handle incident reports can follow up on them")
    return access, incident


class IncidentNoteBody(Model):
    text: Annotated[str, text(4000)]
    to_reporter: bool = False


def add_note(ctx: Ctx, user: User, show_id: str, incident_id: str, body: IncidentNoteBody) -> IncidentView:
    access, incident = _for_follow_up(ctx, user, show_id, incident_id)
    incident.notes.append(
        FollowUp(
            by_id=user.user_id,
            by_name=user.name or user.email,
            at=now_iso(),
            text=body.text,
            # Only a private report has a reporter outside the log to reply to.
            to_reporter=body.to_reporter and incident.private,
        )
    )
    _store(ctx).put(incident)
    return _view_one(ctx, access, user, incident)


class IncidentGuardianBody(Model):
    user_id: str
    # Who was told and how, e.g. "Ada Okafor (mother), in person at pickup".
    told: Annotated[str, text(200)]
    told_at: Annotated[str, text(40)]


def guardian_told(
    ctx: Ctx, user: User, show_id: str, incident_id: str, body: IncidentGuardianBody
) -> IncidentView:
    access, incident = _for_follow_up(ctx, user, show_id, incident_id)
    if body.user_id not in incident.minor_ids:
        raise Invalid("That person isn't a minor on this report")
    incident.guardians = [g for g in incident.guardians if g.user_id != body.user_id] + [
        GuardianTold(
            user_id=body.user_id,
            told=body.told,
            told_at=body.told_at,
            by_id=user.user_id,
            by_name=user.name or user.email,
            at=now_iso(),
        )
    ]
    _store(ctx).put(incident)
    return _view_one(ctx, access, user, incident)


class IncidentStatusBody(Model):
    status: IncidentStatus


def set_status(
    ctx: Ctx, user: User, show_id: str, incident_id: str, body: IncidentStatusBody
) -> IncidentView:
    access, incident = _for_follow_up(ctx, user, show_id, incident_id)
    if body.status == "resolved" and incident.guardians_pending():
        raise Conflict("Tick “Guardian told” for every minor before resolving this report")
    incident.status = body.status
    if body.status == "resolved":
        incident.resolved_at = now_iso()
        incident.resolved_by_name = user.name or user.email
    else:
        incident.resolved_at = None
        incident.resolved_by_name = None
    _store(ctx).put(incident)
    return _view_one(ctx, access, user, incident)


# ---- Company (admins): every show's reports, including archived shows ----------------------------------


class CompanyIncidents(Model):
    incidents: list[IncidentView]
    open_count: int = 0


def company_incidents(ctx: Ctx, user: User, theater_id: str) -> CompanyIncidents:
    from places_please.services.theaters import admin_theater

    admin_theater(ctx, user, theater_id)
    features.require_theater(ctx, theater_id, FEATURE)
    store = _store(ctx)
    views: list[IncidentView] = []
    for show in ctx.store.list_theater_shows(theater_id):
        incidents = store.list(show.show_id)
        if incidents:
            # Guardian numbers stay on the show's Safety tab, where looking at them is logged.
            for v in _views(ctx, show, incidents, reader=True):
                v.guardians_pending = [
                    GuardianToCall(user_id=g.user_id, name=g.name) for g in v.guardians_pending
                ]
                views.append(v)
    views.sort(key=lambda v: v.filed_at, reverse=True)
    views = [v for v in views if v.status == "open"] + [v for v in views if v.status != "open"]
    return CompanyIncidents(incidents=views, open_count=sum(1 for v in views if v.status == "open"))
