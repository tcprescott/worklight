"""Prompt book: the stage manager's cue sheet (lights, sound, fly, deck...) and the screen they call from.

Each cue sits at a script page and the line it's called on; there's no script text in the app. Cues run in
script order (`position`), new ones slot in by page. Staff edit; crew read (board ops want their cues);
cast don't see it. Calling the show happens on the device: the server keeps no "current cue".
"""

import csv
import io
import re
from typing import Annotated, Literal, get_args

from pydantic import Field

from places_please.ids import new_id, now_iso
from places_please.models import Cue, CueDept, Model, User
from places_please.roles import ShowAction
from places_please.services import features
from places_please.services.base import (
    Ctx,
    Forbidden,
    Invalid,
    NotFound,
    ShowAccess,
    editable_show,
    optional_text,
    readable_show,
    text,
)
from places_please.store import ShowPartition

EDIT: ShowAction = "breakdown:edit"
MAX_CUES = 1500
DEPTS: tuple[CueDept, ...] = get_args(CueDept)
DEPT_LABELS: dict[CueDept, str] = {
    "lx": "LX",
    "sq": "SQ",
    "fly": "FLY",
    "deck": "DECK",
    "spot": "SPOT",
    "video": "VIDEO",
    "other": "OTHER",
}
# Words people use for each department, for CSV import.
_DEPT_WORDS: dict[str, CueDept] = {
    **{d: d for d in DEPTS},
    "l": "lx",
    "lq": "lx",
    "light": "lx",
    "lights": "lx",
    "lighting": "lx",
    "s": "sq",
    "snd": "sq",
    "sound": "sq",
    "audio": "sq",
    "rail": "fly",
    "flys": "fly",
    "flies": "fly",
    "shift": "deck",
    "set": "deck",
    "scenery": "deck",
    "follow": "spot",
    "followspot": "spot",
    "spots": "spot",
    "projection": "video",
    "projections": "video",
    "pj": "video",
}


class PromptBookScene(Model):
    scene_id: str
    number: str
    name: str
    act_name: str | None = None


class PromptBook(Model):
    # In script order.
    cues: list[Cue]
    # The breakdown's scenes in order, for labels and the scene picker.
    scenes: list[PromptBookScene]
    can_edit: bool


# ---- Who can see it -------------------------------------------------------------------------------


def _readable(ctx: Ctx, show_id: str, user: User) -> ShowAccess:
    access = readable_show(ctx, show_id, user)
    if access.role not in ("staff", "crew"):
        raise Forbidden("The prompt book is for staff and crew")
    return access


# ---- Order ----------------------------------------------------------------------------------------


def page_key(page: str | None) -> tuple[int, int, str]:
    """Script order of a printed page: 38 < 38a < 39; pages without a number after those with."""
    if not page:
        return (2, 0, "")
    m = re.match(r"\s*(\d+)\s*(.*)", page)
    if not m:
        return (1, 0, page.lower())
    return (0, int(m.group(1)), m.group(2).strip().lower())


def _sorted(cues: list[Cue]) -> list[Cue]:
    return sorted(cues, key=lambda c: (c.position, c.created_at))


def _position_for(cues: list[Cue], page: str | None, after: Cue | None) -> tuple[float, Cue | None]:
    """Where a new cue goes, and the cue it lands after: after `after`, else after the last cue on or
    before its page, else at the end."""
    ordered = _sorted(cues)
    if after is None and page:
        key = page_key(page)
        before = [c for c in ordered if c.page and page_key(c.page) <= key]
        if before:
            after = before[-1]
        else:
            # Earlier than every paged cue: goes just before the first one.
            k = next((k for k, c in enumerate(ordered) if c.page), None)
            if k is not None:
                if k == 0:
                    return ordered[0].position - 1, None
                prev = ordered[k - 1]
                return (prev.position + ordered[k].position) / 2, prev
    if after is None:
        if not ordered:
            return 1.0, None
        return ordered[-1].position + 1, ordered[-1]
    i = next(i for i, c in enumerate(ordered) if c.cue_id == after.cue_id)
    nxt = ordered[i + 1] if i + 1 < len(ordered) else None
    return ((after.position + nxt.position) / 2 if nxt else after.position + 1), after


def _scenes(part: ShowPartition) -> list[PromptBookScene]:
    acts = {a.act_id: a for a in part.acts}
    act_order = {a.act_id: a.order for a in part.acts}
    scenes = sorted(part.scenes, key=lambda s: (act_order.get(s.act_id, 0), s.order))
    return [
        PromptBookScene(
            scene_id=s.scene_id,
            number=s.number,
            name=s.name,
            act_name=acts[s.act_id].name if s.act_id in acts else None,
        )
        for s in scenes
    ]


def _check_scene(part: ShowPartition, scene_id: str | None) -> None:
    if scene_id is not None and scene_id not in {s.scene_id for s in part.scenes}:
        raise Invalid("That scene isn't in this show")


def _cue(part: ShowPartition, cue_id: str) -> Cue:
    cue = next((c for c in part.of(Cue) if c.cue_id == cue_id), None)
    if not cue:
        raise NotFound("Cue not found")
    return cue


# ---- Reading --------------------------------------------------------------------------------------


def get_prompt_book(ctx: Ctx, user: User, show_id: str, dept: CueDept | None = None) -> PromptBook:
    access = _readable(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    cues = _sorted(part.of(Cue))
    if dept:
        cues = [c for c in cues if c.dept == dept]
    return PromptBook(
        cues=cues,
        scenes=_scenes(part),
        can_edit=access.can(EDIT) and access.show.status != "archived",
    )


# ---- Editing --------------------------------------------------------------------------------------

Number = Annotated[str, text(12)]


class CueBody(Model):
    dept: CueDept
    number: Number
    page: optional_text(8) = None  # type: ignore[valid-type]
    # Left out: the scene of the cue it lands after.
    scene_id: str | None = None
    line: optional_text(300) = None  # type: ignore[valid-type]
    action: optional_text(300) = None  # type: ignore[valid-type]
    note: optional_text(300) = None  # type: ignore[valid-type]
    shift_id: optional_text(60) = None  # type: ignore[valid-type]
    # Put it right after this cue instead of by page.
    after_cue_id: str | None = None


def create_cue(ctx: Ctx, user: User, show_id: str, body: CueBody) -> Cue:
    editable_show(ctx, show_id, user, EDIT)
    part = ctx.store.load_show(show_id)
    cues = part.of(Cue)
    if len(cues) >= MAX_CUES:
        raise Invalid(f"A prompt book holds up to {MAX_CUES} cues")
    after = _cue(part, body.after_cue_id) if body.after_cue_id else None
    position, before = _position_for(cues, body.page, after)
    scene_id = body.scene_id if "scene_id" in body.model_fields_set else (before.scene_id if before else None)
    _check_scene(part, scene_id)
    now = now_iso()
    cue = Cue(
        cue_id=new_id(),
        show_id=show_id,
        dept=body.dept,
        number=body.number,
        page=body.page,
        scene_id=scene_id,
        line=body.line,
        action=body.action,
        note=body.note,
        shift_id=body.shift_id,
        position=position,
        created_at=now,
        updated_at=now,
    )
    ctx.store.put_show_record(cue, cue.cue_id)
    return cue


class UpdateCueBody(Model):
    dept: CueDept | None = None
    number: Number | None = None
    page: optional_text(8) = None  # type: ignore[valid-type]
    scene_id: str | None = None
    line: optional_text(300) = None  # type: ignore[valid-type]
    action: optional_text(300) = None  # type: ignore[valid-type]
    note: optional_text(300) = None  # type: ignore[valid-type]
    shift_id: optional_text(60) = None  # type: ignore[valid-type]


def update_cue(ctx: Ctx, user: User, show_id: str, cue_id: str, body: UpdateCueBody) -> Cue:
    """Changes the cue's fields. It keeps its place, even if its page changes (move it to reorder)."""
    editable_show(ctx, show_id, user, EDIT)
    part = ctx.store.load_show(show_id)
    cue = _cue(part, cue_id)
    update: dict[str, object] = {"updated_at": now_iso()}
    for name in ("dept", "number"):
        if getattr(body, name) is not None:
            update[name] = getattr(body, name)
    for name in ("page", "scene_id", "line", "action", "note", "shift_id"):
        if name in body.model_fields_set:
            update[name] = getattr(body, name)
    if "scene_id" in update:
        _check_scene(part, body.scene_id)
    cue = cue.model_copy(update=update)
    ctx.store.put_show_record(cue, cue.cue_id)
    return cue


def delete_cue(ctx: Ctx, user: User, show_id: str, cue_id: str) -> None:
    editable_show(ctx, show_id, user, EDIT)
    _cue(ctx.store.load_show(show_id), cue_id)
    ctx.store.delete_show_record(Cue, show_id, cue_id)


class MoveCueBody(Model):
    direction: Literal["up", "down"]


def move_cue(ctx: Ctx, user: User, show_id: str, cue_id: str, body: MoveCueBody) -> list[Cue]:
    """Swaps the cue with its neighbour. Returns the two cues that moved (or just the one, at an end)."""
    editable_show(ctx, show_id, user, EDIT)
    ordered = _sorted(ctx.store.load_show(show_id).of(Cue))
    i = next((i for i, c in enumerate(ordered) if c.cue_id == cue_id), None)
    if i is None:
        raise NotFound("Cue not found")
    j = i - 1 if body.direction == "up" else i + 1
    if j < 0 or j >= len(ordered):
        return [ordered[i]]
    a, b = ordered[i], ordered[j]
    now = now_iso()
    pa, pb = b.position, a.position
    if pa == pb:
        pa = pb + (-0.5 if body.direction == "up" else 0.5)
    a = a.model_copy(update={"position": pa, "updated_at": now})
    b = b.model_copy(update={"position": pb, "updated_at": now})
    ctx.store.put_show_record(a, a.cue_id)
    ctx.store.put_show_record(b, b.cue_id)
    return [a, b]


# ---- Import ---------------------------------------------------------------------------------------

_COLUMNS = {
    "dept": ("dept", "department", "type", "board"),
    "number": ("cue", "number", "no", "#", "q", "cue number"),
    "page": ("page", "pg", "p"),
    "line": ("line", "standby", "go", "go line", "cue line", "called on", "when"),
    "action": ("action", "what", "what happens", "description", "effect"),
    "note": ("note", "notes", "comment"),
}
_DEFAULT_ORDER = ("dept", "number", "page", "line", "action", "note")


class ImportCuesBody(Model):
    # CSV with a header row (dept, cue, page, line, action, note) or those columns in that order.
    csv: str = Field(min_length=1, max_length=300_000)
    # Replace the whole prompt book instead of adding to it.
    replace: bool = False


class ImportResult(Model):
    added: int
    skipped: list[str] = []


def _dept(raw: str) -> CueDept | None:
    word = re.sub(r"[^a-z#]", "", raw.lower())
    return _DEPT_WORDS.get(word)


def import_cues(ctx: Ctx, user: User, show_id: str, body: ImportCuesBody) -> ImportResult:
    """Adds cues from a spreadsheet, in the order of its rows, after the existing ones (by page)."""
    editable_show(ctx, show_id, user, EDIT)
    rows = [r for r in csv.reader(io.StringIO(body.csv.lstrip("﻿"))) if any(c.strip() for c in r)]
    if not rows:
        raise Invalid("That file has no rows")
    header = [c.strip().lower() for c in rows[0]]
    columns: dict[str, int] = {}
    for field, names in _COLUMNS.items():
        for i, h in enumerate(header):
            if h in names and field not in columns:
                columns[field] = i
    if "number" in columns and "dept" in columns:
        rows = rows[1:]
    else:
        columns = {f: i for i, f in enumerate(_DEFAULT_ORDER)}

    part = ctx.store.load_show(show_id)
    existing = [] if body.replace else part.of(Cue)
    if len(existing) + len(rows) > MAX_CUES:
        raise Invalid(f"A prompt book holds up to {MAX_CUES} cues")

    def cell(row: list[str], field: str, limit: int) -> str | None:
        i = columns.get(field)
        value = row[i].strip() if i is not None and i < len(row) else ""
        return value[:limit] or None

    skipped: list[str] = []
    new: list[Cue] = []
    now = now_iso()
    start = max((c.position for c in existing), default=0.0)
    for n, row in enumerate(rows, start=1):
        dept = _dept(cell(row, "dept", 40) or "")
        number = cell(row, "number", 12)
        if not dept or not number:
            skipped.append(f"Row {n}: needs a department and a cue number")
            continue
        new.append(
            Cue(
                cue_id=new_id(),
                show_id=show_id,
                dept=dept,
                number=number,
                page=cell(row, "page", 8),
                line=cell(row, "line", 300),
                action=cell(row, "action", 300),
                note=cell(row, "note", 300),
                position=start + len(new) + 1,
                created_at=now,
                updated_at=now,
            )
        )
    if body.replace:
        for c in part.of(Cue):
            ctx.store.delete_show_record(Cue, show_id, c.cue_id)
    for c in new:
        ctx.store.put_show_record(c, c.cue_id)
    return ImportResult(added=len(new), skipped=skipped[:50])


# This feature's per-company switch (see services/features.py).
FEATURE = features.register(
    features.Toggle(
        name="prompt_book",
        label="Prompt book",
        hint="The stage manager's cue list, with standbys and go's.",
        default=False,
        order=50,
    )
)
