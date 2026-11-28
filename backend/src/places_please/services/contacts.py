"""The contact sheet: who's in a show and how to reach them, and the people staff can message as a group.

Staff see everyone's email and phone. Cast and crew see a person's details only if that person chose to
share them with the whole show, and never a minor's (minors come from the person's safety info). Staff
also see a minor's guardian numbers while the show is active, which lands in the minor's "Who has looked"
log like any other read of their emergency contacts.
"""

from datetime import date, timedelta
from typing import Literal

from places_please import mailer
from places_please.ids import now_epoch, now_iso
from places_please.models import (
    ContactSharing,
    Membership,
    Model,
    SafetyAccess,
    ShowRole,
    User,
)
from places_please.services.base import Ctx, ShowAccess, optional_text, readable_show
from places_please.services.schedule import _load_cast, content_of
from places_please.services.tech import _content, local_now

# Matches the safety log's retention.
LOG_TTL_SECONDS = 365 * 24 * 60 * 60
# The composer offers "everyone called for this call" for the next few calls within a week.
CALL_DAYS_AHEAD = 7
MAX_CALL_GROUPS = 3


# ---- The person's own details ---------------------------------------------------------------------


class MyContact(Model):
    phone: str | None = None
    share: ContactSharing = "staff"
    # From their safety info. A minor's details are staff only, whatever `share` says.
    minor: bool = False


class MyContactBody(Model):
    phone: optional_text(40) = None  # type: ignore[valid-type]
    share: ContactSharing = "staff"


def _is_minor(ctx: Ctx, user_ids: list[str]) -> set[str]:
    if ctx.safety is None or not user_ids:
        return set()
    return {uid for uid, info in ctx.safety.get_many(user_ids).items() if info.minor}


def get_mine(ctx: Ctx, user: User) -> MyContact:
    current = ctx.store.get_user(user.user_id) or user
    return MyContact(
        phone=current.phone,
        share=current.share_contact,
        minor=user.user_id in _is_minor(ctx, [user.user_id]),
    )


def put_mine(ctx: Ctx, user: User, body: MyContactBody) -> MyContact:
    current = ctx.store.get_user(user.user_id) or user
    ctx.store.put_user(current.model_copy(update={"phone": body.phone, "share_contact": body.share}))
    return get_mine(ctx, user)


# ---- The sheet ------------------------------------------------------------------------------------


class GuardianPhone(Model):
    name: str
    phone: str
    relationship: str | None = None


class ContactRow(Model):
    user_id: str
    name: str | None = None
    role: ShowRole
    title: str | None = None
    department: str | None = None
    # The parts a cast member plays.
    characters: list[str] = []
    # Left out when the person hasn't shared them with the one looking.
    email: str | None = None
    phone: str | None = None
    # Staff only: under 18, and their guardians' numbers (while the show is active).
    minor: bool | None = None
    guardians: list[GuardianPhone] | None = None
    # Staff only: invited but not joined yet.
    invited: bool | None = None


class ContactSheet(Model):
    show_name: str
    rows: list[ContactRow]
    # Whether the one looking sees everything (and may download the CSV).
    staff: bool
    # How the one looking shares their own details, so the page can nudge them.
    my_share: ContactSharing | None = None
    my_phone_missing: bool = False


def _log_guardian_reads(ctx: Ctx, access: ShowAccess, viewer: User, user_ids: list[str]) -> None:
    if ctx.safety is None:
        return
    at = now_iso()
    title = access.membership.title if access.membership else "Company admin"
    ctx.safety.log_views(
        [
            SafetyAccess(
                user_id=uid,
                viewer_id=viewer.user_id,
                viewer_name=viewer.name or viewer.email,
                viewer_title=title,
                show_id=access.show.show_id,
                show_name=access.show.name,
                view="contacts",
                at=at,
                expires_at=now_epoch() + LOG_TTL_SECONDS,
            )
            for uid in user_ids
            if uid != viewer.user_id
        ]
    )


def contact_sheet(ctx: Ctx, user: User, show_id: str) -> ContactSheet:
    access = readable_show(ctx, show_id, user, "members:read")
    staff = access.can("safety:read")
    members: list[Membership] = [m for m in ctx.store.list_members(show_id) if staff or m.status == "joined"]
    ids = [m.user_id for m in members]
    users = {u.user_id: u for u in ctx.store.get_users(ids)}
    minors = _is_minor(ctx, ids)
    part = ctx.store.load_show(show_id)
    characters: dict[str, list[str]] = {}
    for c in sorted(part.characters, key=lambda c: c.order):
        for uid in c.cast_user_ids:
            characters.setdefault(uid, []).append(c.name)

    guardians: dict[str, list[GuardianPhone]] = {}
    if staff and minors and ctx.safety is not None and access.show.status == "active":
        joined_minors = [m.user_id for m in members if m.user_id in minors and m.status == "joined"]
        for uid, info in ctx.safety.get_many(joined_minors).items():
            guardians[uid] = [
                GuardianPhone(name=c.name, phone=c.phone, relationship=c.relationship)
                for c in info.contacts
                if c.guardian
            ]
        _log_guardian_reads(ctx, access, user, [uid for uid, g in guardians.items() if g])

    rows = []
    for m in members:
        u = users.get(m.user_id)
        shared = (
            staff
            or m.user_id == user.user_id
            or (u is not None and u.share_contact == "show" and m.user_id not in minors)
        )
        rows.append(
            ContactRow(
                user_id=m.user_id,
                name=u.name if u else None,
                role=m.role,
                title=m.title,
                department=m.department,
                characters=characters.get(m.user_id, []),
                email=u.email if u and shared else None,
                phone=u.phone if u and shared else None,
                minor=(m.user_id in minors) if staff else None,
                guardians=guardians.get(m.user_id) if staff and m.user_id in minors else None,
                invited=(m.status != "joined") if staff else None,
            )
        )
    order = {"cast": 0, "crew": 1, "staff": 2}
    rows.sort(key=lambda r: (order[r.role], (r.name or r.email or "").lower()))
    me = users.get(user.user_id)
    return ContactSheet(
        show_name=access.show.name,
        rows=rows,
        staff=staff,
        my_share=me.share_contact if me else None,
        my_phone_missing=bool(me and not me.phone),
    )


# ---- Who staff can message ------------------------------------------------------------------------


class AudienceGroup(Model):
    kind: Literal["call", "department"]
    # Shown on the chip and on the notice, e.g. "Called Thu Dec 3, 7:00 PM".
    label: str
    user_ids: list[str]


class Audiences(Model):
    groups: list[AudienceGroup]


def audiences(ctx: Ctx, user: User, show_id: str) -> Audiences:
    """Ready-made groups for the callboard composer: each upcoming call's people, and each department."""
    access = readable_show(ctx, show_id, user, "callboard:post")
    cast, _ = _load_cast(ctx, access.show)
    today, _ = local_now(access.show.timezone)
    until = (date.fromisoformat(today) + timedelta(days=CALL_DAYS_AHEAD)).isoformat()
    groups: list[AudienceGroup] = []
    calls = sorted(ctx.store.list_calls(show_id, today, until), key=lambda c: (c.date, c.start))
    for call in calls:
        content = _content(call.type, call.published, content_of(call))
        if not content or content.cancelled:
            continue
        people = [uid for uid in cast.called(content) if uid != user.user_id]
        if not people:
            continue
        day = date.fromisoformat(content.date)
        when = f"{day:%a} {day:%b} {day.day}, {mailer.pretty_time(content.start)}"
        what = content.title or content.type.capitalize()
        groups.append(AudienceGroup(kind="call", label=f"Called {when} ({what})", user_ids=people))
        if len(groups) == MAX_CALL_GROUPS:
            break
    departments: dict[str, list[str]] = {}
    for m in cast.members.values():
        if m.department and m.user_id != user.user_id:
            departments.setdefault(m.department, []).append(m.user_id)
    for name in sorted(departments, key=str.lower):
        groups.append(AudienceGroup(kind="department", label=name, user_ids=departments[name]))
    return Audiences(groups=groups)
