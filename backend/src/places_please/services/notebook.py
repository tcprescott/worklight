"""Each person's notebook for a show: the line notes stage management released to them, and notes they
keep for themselves (a line they keep missing, a reminder from rehearsal), in one list by rehearsal date.

Personal notes are private: not even staff can read them. They work whether or not stage management
ever uses line notes.
"""

from typing import Literal

from places_please.ids import new_id, now_iso
from places_please.models import LineNote, LineNoteRead, LineNoteSet, Model, User
from places_please.records import notebook as notebook_records
from places_please.records.notebook import PersonalNote, PersonalNoteKind
from places_please.services.base import (
    Ctx,
    Invalid,
    IsoDate,
    NotFound,
    optional_text,
    readable_show,
)
from places_please.services.linenotes import KIND_LABELS, _page_key
from places_please.store import ShowPartition

MAX_NOTES_PER_PERSON = 1000
PERSONAL_LABELS: dict[PersonalNoteKind, str] = {"line": "Line", "rehearsal": "Rehearsal"}


class NotebookEntry(Model):
    # "staff" for a released line note, "mine" for the person's own.
    source: Literal["staff", "mine"]
    note_id: str
    # The line note set it came from (staff notes).
    set_id: str | None = None
    kind: str
    kind_label: str
    page: str | None = None
    scene_id: str | None = None
    scene_label: str | None = None
    char_name: str | None = None
    script_text: str | None = None
    said_text: str | None = None
    comment: str | None = None
    # Staff notes: who took them, whether they're new to the person, and whether changed after release.
    from_name: str | None = None
    is_new: bool = False
    updated_after_release: bool = False
    created_at: str


class NotebookDay(Model):
    date: str
    # Runs that day with released notes, e.g. ["Run of Act 1"].
    titles: list[str] = []
    entries: list[NotebookEntry]


class SceneOption(Model):
    scene_id: str
    label: str


class Notebook(Model):
    days: list[NotebookDay]
    scenes: list[SceneOption]
    can_write: bool
    new_count: int = 0


def _scene_labels(part: ShowPartition) -> dict[str, str]:
    return {s.scene_id: f"{s.number} {s.name}".strip() for s in part.scenes}


def get_notebook(ctx: Ctx, user: User, show_id: str) -> Notebook:
    """The person's notebook. Released line notes shown here count as opened, as on the line notes page."""
    access = readable_show(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    labels = _scene_labels(part)
    chars = {c.char_id: c.name for c in part.characters}
    me = user.user_id
    sets = {s.set_id: s for s in part.of(LineNoteSet) if s.released_at}
    opened = {r.set_id for r in part.of(LineNoteRead) if r.user_id == me}
    staff_notes = [n for n in part.of(LineNote) if n.actor_id == me and n.set_id in sets]
    takers = {
        u.user_id: u.name for u in ctx.store.get_users({sets[n.set_id].created_by for n in staff_notes})
    }

    days: dict[str, NotebookDay] = {}

    def day(date: str) -> NotebookDay:
        return days.setdefault(date, NotebookDay(date=date, entries=[]))

    for n in sorted(staff_notes, key=_page_key):
        s = sets[n.set_id]
        d = day(s.date)
        if s.title not in d.titles:
            d.titles.append(s.title)
        d.entries.append(
            NotebookEntry(
                source="staff",
                note_id=n.note_id,
                set_id=n.set_id,
                kind=n.kind,
                kind_label=KIND_LABELS[n.kind],
                page=n.page,
                scene_id=n.scene_id,
                scene_label=labels.get(n.scene_id or ""),
                char_name=chars.get(n.char_id or ""),
                script_text=n.script_text,
                said_text=n.said_text,
                comment=n.comment,
                from_name=takers.get(s.created_by),
                is_new=n.set_id not in opened,
                updated_after_release=bool(s.released_at and n.updated_at > s.released_at),
                created_at=n.created_at,
            )
        )
    for p in sorted((p for p in part.of(PersonalNote) if p.user_id == me), key=lambda p: p.created_at):
        day(p.date).entries.append(
            NotebookEntry(
                source="mine",
                note_id=p.note_id,
                kind=p.kind,
                kind_label=PERSONAL_LABELS[p.kind],
                page=p.page,
                scene_id=p.scene_id,
                scene_label=labels.get(p.scene_id or ""),
                script_text=p.script_text,
                said_text=p.said_text,
                comment=p.comment,
                created_at=p.created_at,
            )
        )
    new_sets = {n.set_id for n in staff_notes if n.set_id not in opened}
    stamp = now_iso()
    for set_id in new_sets:
        ctx.store.put_line_note_read(LineNoteRead(show_id=show_id, set_id=set_id, user_id=me, at=stamp))
    return Notebook(
        days=sorted(days.values(), key=lambda d: d.date, reverse=True),
        scenes=[SceneOption(scene_id=s.scene_id, label=labels[s.scene_id]) for s in part.scenes],
        can_write=access.show.status != "archived",
        new_count=sum(1 for d in days.values() for e in d.entries if e.is_new),
    )


class PersonalNoteBody(Model):
    date: IsoDate
    kind: PersonalNoteKind
    page: optional_text(10) = None  # type: ignore[valid-type]
    scene_id: str | None = None
    script_text: optional_text(1000) = None  # type: ignore[valid-type]
    said_text: optional_text(1000) = None  # type: ignore[valid-type]
    comment: optional_text(1000) = None  # type: ignore[valid-type]


class UpdatePersonalNoteBody(Model):
    date: IsoDate | None = None
    kind: PersonalNoteKind | None = None
    page: optional_text(10) = None  # type: ignore[valid-type]
    scene_id: str | None = None
    script_text: optional_text(1000) = None  # type: ignore[valid-type]
    said_text: optional_text(1000) = None  # type: ignore[valid-type]
    comment: optional_text(1000) = None  # type: ignore[valid-type]


def _check(part: ShowPartition, note: PersonalNote) -> None:
    if note.scene_id and not any(s.scene_id == note.scene_id for s in part.scenes):
        raise Invalid("That scene isn't in this show")
    if not (note.script_text or note.said_text or note.comment):
        raise Invalid("Write the line or a note")


def add_note(ctx: Ctx, user: User, show_id: str, body: PersonalNoteBody) -> PersonalNote:
    readable_show(ctx, show_id, user).require_open()
    part = ctx.store.load_show(show_id)
    if sum(1 for p in part.of(PersonalNote) if p.user_id == user.user_id) >= MAX_NOTES_PER_PERSON:
        raise Invalid(f"You can keep up to {MAX_NOTES_PER_PERSON} notes in a show")
    stamp = now_iso()
    note = PersonalNote(
        **body.model_dump(),
        note_id=new_id(),
        show_id=show_id,
        user_id=user.user_id,
        created_at=stamp,
        updated_at=stamp,
    )
    _check(part, note)
    ctx.store.put(note)
    return note


def _mine(part: ShowPartition, user: User, note_id: str) -> PersonalNote:
    note = next(
        (p for p in part.of(PersonalNote) if p.note_id == note_id and p.user_id == user.user_id), None
    )
    if not note:
        raise NotFound("That note wasn't found")
    return note


def update_note(
    ctx: Ctx, user: User, show_id: str, note_id: str, body: UpdatePersonalNoteBody
) -> PersonalNote:
    readable_show(ctx, show_id, user).require_open()
    part = ctx.store.load_show(show_id)
    note = _mine(part, user, note_id)
    update: dict[str, object] = {k: getattr(body, k) for k in body.model_fields_set}
    for k in ("date", "kind"):
        if k in update and update[k] is None:
            del update[k]
    note = note.model_copy(update={**update, "updated_at": now_iso()})
    _check(part, note)
    ctx.store.put(note)
    return note


def delete_note(ctx: Ctx, user: User, show_id: str, note_id: str) -> None:
    readable_show(ctx, show_id, user).require_open()
    _mine(ctx.store.load_show(show_id), user, note_id)
    ctx.store.delete(notebook_records.note_key(show_id, user.user_id, note_id))
