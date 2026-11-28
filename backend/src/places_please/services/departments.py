"""The show's departments (Props, Lights, ...) and the notes filed for each.

Shared by rehearsal reports and production meetings: both file department notes, one line per thing to
deal with. A note stays open until someone in that department, or staff, marks it done, so open notes
carry forward from one report or meeting to the next. Only staff and crew see any of it; cast never do.

Until staff save a list, the show uses a default one, with people placed by their department or title.
"""

import re
from datetime import datetime, timedelta
from typing import Annotated

from pydantic import Field

from places_please.ids import new_id, now_iso
from places_please.models import (
    Department,
    DeptNote,
    DeptNoteSource,
    DeptNoteStatus,
    Membership,
    Model,
    ShowDepartments,
    User,
)
from places_please.services.base import Ctx, Forbidden, Invalid, NotFound, ShowAccess, readable_show
from places_please.services.base import text as text_field
from places_please.store import ShowPartition

DEFAULT_DEPARTMENTS = [
    "Direction",
    "Stage management",
    "Set",
    "Lights",
    "Sound",
    "Costumes",
    "Props",
    "Hair and makeup",
    "Music",
    "Front of house",
]
MAX_DEPARTMENTS = 30
MAX_NOTE_LENGTH = 1000


# ---- Who can see and do what --------------------------------------------------------------------


def team_access(ctx: Ctx, show_id: str, user: User) -> ShowAccess:
    """Staff and crew: the production team. Cast can't see department notes."""
    access = readable_show(ctx, show_id, user)
    if access.role not in ("staff", "crew"):
        raise Forbidden("Department notes are for staff and crew")
    return access


def is_staff(access: ShowAccess) -> bool:
    return access.role == "staff"


# ---- The list ------------------------------------------------------------------------------------


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "dept"


def _stem(word: str) -> str:
    return word.lower()[:4]


def _placed(name: str, member: Membership) -> bool:
    """Whether a member's department or title suggests this department (Lighting -> Lights)."""
    stem = _stem(name)
    words = re.findall(r"[A-Za-z]{3,}", f"{member.department or ''} {member.title or ''}")
    return any(_stem(w) == stem for w in words)


def _defaults(part: ShowPartition) -> list[Department]:
    team = [m for m in part.members if m.role in ("staff", "crew")]
    names = list(DEFAULT_DEPARTMENTS)
    # Departments people already belong to that the default list doesn't cover.
    for m in team:
        if m.department and not any(_placed(n, m) for n in names) and m.department not in names:
            names.append(m.department)
    out = []
    for name in names:
        out.append(
            Department(key=slug(name), name=name, user_ids=[m.user_id for m in team if _placed(name, m)])
        )
    return out


def departments(part: ShowPartition) -> list[Department]:
    """The show's departments in order: the saved list, or the default one."""
    saved = part.of(ShowDepartments)
    return saved[0].departments if saved else _defaults(part)


def mine(depts: list[Department], user_id: str) -> list[str]:
    return [d.key for d in depts if user_id in d.user_ids]


def can_close(access: ShowAccess, depts: list[Department], note: DeptNote, user_id: str) -> bool:
    if is_staff(access):
        return True
    return any(d.key == note.department and user_id in d.user_ids for d in depts)


class TeamMember(Model):
    user_id: str
    name: str | None = None
    role: str
    title: str | None = None


class DepartmentsView(Model):
    departments: list[Department]
    # Whether staff have saved a list (otherwise it's the default one).
    saved: bool
    can_edit: bool
    # Staff and crew, for placing people in departments.
    team: list[TeamMember]
    # The caller's own departments.
    mine: list[str]


def names(ctx: Ctx, part: ShowPartition) -> dict[str, str | None]:
    return {u.user_id: u.name for u in ctx.store.get_users({m.user_id for m in part.members})}


def get_departments(ctx: Ctx, user: User, show_id: str) -> DepartmentsView:
    access = team_access(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    who = names(ctx, part)
    depts = departments(part)
    return DepartmentsView(
        departments=depts,
        saved=bool(part.of(ShowDepartments)),
        can_edit=is_staff(access) and access.show.status != "archived",
        team=[
            TeamMember(user_id=m.user_id, name=who.get(m.user_id), role=m.role, title=m.title)
            for m in sorted(
                part.members, key=lambda m: (m.role != "staff", (who.get(m.user_id) or "").lower())
            )
            if m.role in ("staff", "crew")
        ],
        mine=mine(depts, user.user_id),
    )


class DepartmentIn(Model):
    # Leave out for a new department; keep it to rename one without losing its notes.
    key: str | None = None
    name: Annotated[str, text_field(60)]
    user_ids: list[str] = Field(default=[], max_length=100)


class SaveDepartmentsBody(Model):
    departments: list[DepartmentIn] = Field(min_length=1, max_length=MAX_DEPARTMENTS)


def save_departments(ctx: Ctx, user: User, show_id: str, body: SaveDepartmentsBody) -> DepartmentsView:
    access = team_access(ctx, show_id, user).require_open()
    if not is_staff(access):
        raise Forbidden("Only staff can change the departments")
    part = ctx.store.load_show(show_id)
    team = {m.user_id for m in part.members if m.role in ("staff", "crew")}
    seen: set[str] = set()
    out = []
    for d in body.departments:
        key = d.key or slug(d.name)
        base, n = key, 2
        while key in seen:
            key, n = f"{base}-{n}", n + 1
        seen.add(key)
        stray = [u for u in d.user_ids if u not in team]
        if stray:
            raise Invalid("Only staff and crew on this show can be in a department")
        out.append(Department(key=key, name=d.name, user_ids=list(dict.fromkeys(d.user_ids))))
    ctx.store.put_show_departments(ShowDepartments(show_id=show_id, departments=out, updated_at=now_iso()))
    return get_departments(ctx, user, show_id)


# ---- Notes ---------------------------------------------------------------------------------------


class DeptNoteView(DeptNote):
    department_name: str
    created_by_name: str | None = None
    closed_by_name: str | None = None
    owner_name: str | None = None
    # Whether the caller may mark it done or open again.
    can_close: bool = False
    # The date of the report or meeting it came from, when the caller knows it.
    source_date: str | None = None


def note_view(
    note: DeptNote, depts: list[Department], who: dict[str, str | None], access: ShowAccess, user_id: str
) -> DeptNoteView:
    dept = next((d for d in depts if d.key == note.department), None)
    return DeptNoteView(
        **note.model_dump(),
        department_name=dept.name if dept else note.department,
        created_by_name=who.get(note.created_by),
        closed_by_name=who.get(note.closed_by) if note.closed_by else None,
        owner_name=who.get(note.owner_id) if note.owner_id else None,
        can_close=can_close(access, depts, note, user_id) and access.show.status != "archived",
    )


def new_notes(
    show_id: str,
    user: User,
    source: DeptNoteSource,
    source_id: str,
    depts: list[Department],
    entries: list[tuple[str, str, str | None]],
    draft: bool = False,
) -> list[DeptNote]:
    """Notes to store, from (department key, text, owner) entries. The caller checks who may file them."""
    known = {d.key for d in depts}
    start = datetime.fromisoformat(now_iso().replace("Z", "+00:00"))
    out = []
    for i, (department, body, owner) in enumerate(entries):
        # A millisecond apart, so notes filed together keep the order they were given in.
        stamp = (start + timedelta(milliseconds=i)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        if department not in known:
            raise Invalid(f"There's no department called {department}")
        body = body.strip()
        if not body:
            raise Invalid("A note needs some text")
        if len(body) > MAX_NOTE_LENGTH:
            raise Invalid(f"Keep each note under {MAX_NOTE_LENGTH} characters")
        out.append(
            DeptNote(
                note_id=new_id(),
                show_id=show_id,
                department=department,
                text=body,
                owner_id=owner,
                source=source,
                source_id=source_id,
                draft=draft,
                created_by=user.user_id,
                created_at=stamp,
                updated_at=stamp,
            )
        )
    return out


class NotesView(Model):
    notes: list[DeptNoteView]
    departments: list[Department]
    mine: list[str]


def list_notes(
    ctx: Ctx,
    user: User,
    show_id: str,
    status: DeptNoteStatus | None = "open",
    department: str | None = None,
) -> NotesView:
    """The show's department notes that have gone out (not drafts), oldest first."""
    access = team_access(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    who = names(ctx, part)
    depts = departments(part)
    notes = [
        n
        for n in part.of(DeptNote)
        if (status is None or n.status == status)
        and (department is None or n.department == department)
        and not n.draft
    ]
    notes.sort(key=lambda n: n.created_at)
    return NotesView(
        notes=[note_view(n, depts, who, access, user.user_id) for n in notes],
        departments=depts,
        mine=mine(depts, user.user_id),
    )


class UpdateNoteBody(Model):
    status: DeptNoteStatus | None = None
    text: Annotated[str, text_field(MAX_NOTE_LENGTH)] | None = None
    owner_id: str | None = None


def update_note(
    ctx: Ctx, user: User, show_id: str, note_id: str, body: UpdateNoteBody, may_edit: bool = False
) -> DeptNoteView:
    """Mark a note done or open again (its department or staff), or change its text or owner (staff, the
    person who wrote it, or whoever the caller says may: `may_edit`)."""
    access = team_access(ctx, show_id, user).require_open()
    part = ctx.store.load_show(show_id)
    depts = departments(part)
    note = next((n for n in part.of(DeptNote) if n.note_id == note_id), None)
    if not note:
        raise NotFound("That note wasn't found")
    fields = body.model_fields_set
    update: dict[str, object] = {"updated_at": now_iso()}
    if "status" in fields and body.status and body.status != note.status:
        if not can_close(access, depts, note, user.user_id):
            raise Forbidden("Only that department or staff can mark this note done")
        if body.status == "done":
            update |= {"status": "done", "closed_by": user.user_id, "closed_at": update["updated_at"]}
        else:
            update |= {"status": "open", "closed_by": None, "closed_at": None}
    if fields & {"text", "owner_id"}:
        if not (may_edit or is_staff(access) or note.created_by == user.user_id):
            raise Forbidden("Only staff or whoever wrote this note can change it")
        if "text" in fields and body.text:
            update["text"] = body.text.strip()
        if "owner_id" in fields:
            team = {m.user_id for m in part.members if m.role in ("staff", "crew")}
            if body.owner_id and body.owner_id not in team:
                raise Invalid("A note's owner has to be on the staff or crew")
            update["owner_id"] = body.owner_id
    note = note.model_copy(update=update)
    ctx.store.put_dept_notes([note])
    return note_view(note, depts, names(ctx, part), access, user.user_id)
