"""Blocking: where everyone moves, beat by beat, with a stage picture and photos.

Staff write the blocking for each scene as a list of beats (page, cue line, shorthand, and a top-down
stage diagram with a dot per character). The whole company can read it. When staff change a beat, people
who opened the scene before see it flagged, with the old text struck through, until they open it again.

Anyone in the show can also keep their own blocking notes on a scene or a beat. Those are private, unless
the person sends one to stage management as a suggestion (handy when the director never wrote that scene
down); staff then add it to the blocking or set it aside.
"""

import re
from typing import Annotated, Literal

from pydantic import Field

from places_please.ids import new_id, now_iso
from places_please.models import Model, Scene, User
from places_please.records import blocking as blocking_records
from places_please.records.blocking import (
    BlockingBeat,
    BlockingSeen,
    MyBlockingNote,
    StageArrow,
    StageMark,
    StagePiece,
)
from places_please.roles import ShowAction
from places_please.services import features
from places_please.services.base import (
    Conflict,
    Ctx,
    Forbidden,
    Invalid,
    NotFound,
    ShowAccess,
    optional_text,
    readable_show,
)
from places_please.services.base import (
    text as limited,
)
from places_please.services.photo_uploads import Photo, check_photo_ids, drop_photos, photo_views
from places_please.store import ShowPartition

# Staff with the breakdown can change the blocking; that's every staff member.
EDIT: ShowAction = "breakdown:edit"
MAX_BEATS_PER_SCENE = 200
MAX_NOTES_PER_PERSON = 500
ORDER_STEP = 10


# ---- Views ----------------------------------------------------------------------------------------


class StageCharacter(Model):
    """A character the diagram can place, in script order (the app colours dots by this order)."""

    char_id: str
    name: str
    order: int
    # In this scene, per the breakdown grid.
    in_scene: bool = False
    # Played by the person looking.
    mine: bool = False


class BeatView(BlockingBeat):
    photos: list[Photo] = []
    # Since the person last opened this scene: added, or changed (with prevText/prevCue to strike out).
    is_new: bool = False
    is_changed: bool = False


class MyBlockingNoteView(MyBlockingNote):
    pass


class Suggestion(MyBlockingNote):
    """A note someone sent to stage management, waiting to be added or set aside."""

    from_name: str | None = None
    # The beat it was written against, if any, e.g. "p. 31 · Lie further off…".
    beat_label: str | None = None


class SceneSummary(Model):
    scene_id: str
    act_id: str
    number: str
    name: str
    beat_count: int = 0
    # For the person looking.
    changed_count: int = 0
    my_note_count: int = 0
    in_scene: bool = False
    # Staff only.
    suggestion_count: int = 0
    # First and last page with blocking, e.g. "31" and "34".
    first_page: str | None = None
    last_page: str | None = None


class BlockingHome(Model):
    scenes: list[SceneSummary]
    can_edit: bool
    # Everyone can keep their own notes while the show is open.
    can_note: bool
    suggestion_count: int = 0


class SceneBlocking(Model):
    scene: SceneSummary
    beats: list[BeatView]
    characters: list[StageCharacter]
    my_notes: list[MyBlockingNoteView]
    # Staff only.
    suggestions: list[Suggestion] = []
    can_edit: bool
    can_note: bool


# ---- Helpers --------------------------------------------------------------------------------------


def _can_edit(access: ShowAccess) -> bool:
    return access.can(EDIT) and access.show.status != "archived"


def _page_num(page: str | None) -> tuple[int, str]:
    match = re.match(r"\d+", page or "")
    return (int(match.group()) if match else 1_000_000, page or "")


def _beats(part: ShowPartition, scene_id: str) -> list[BlockingBeat]:
    return sorted(
        (b for b in part.of(BlockingBeat) if b.scene_id == scene_id), key=lambda b: (b.order, b.created_at)
    )


def _scene(part: ShowPartition, scene_id: str) -> Scene:
    scene = next((s for s in part.scenes if s.scene_id == scene_id), None)
    if not scene:
        raise NotFound("That scene isn't in this show")
    return scene


def _my_chars(part: ShowPartition, user_id: str) -> set[str]:
    return {c.char_id for c in part.characters if user_id in c.cast_user_ids}


def _seen(part: ShowPartition, user_id: str) -> dict[str, str]:
    return {s.scene_id: s.at for s in part.of(BlockingSeen) if s.user_id == user_id}


def _flags(beat: BlockingBeat, seen_at: str | None, user_id: str) -> tuple[bool, bool]:
    """(is_new, is_changed) for the person, who opened the scene at seen_at. Your own edits aren't news."""
    if not seen_at:
        return False, False
    is_new = beat.created_at > seen_at and beat.created_by != user_id
    is_changed = (
        not is_new and bool(beat.changed_at and beat.changed_at > seen_at) and beat.changed_by != user_id
    )
    return is_new, is_changed


def _summary(
    part: ShowPartition, scene: Scene, user_id: str, seen_at: str | None, staff: bool, mine: set[str]
) -> SceneSummary:
    beats = _beats(part, scene.scene_id)
    pages = sorted((b.page for b in beats if b.page), key=_page_num)
    in_scene = any(a.scene_id == scene.scene_id and a.char_id in mine for a in part.appearances)
    notes = [n for n in part.of(MyBlockingNote) if n.scene_id == scene.scene_id]
    return SceneSummary(
        scene_id=scene.scene_id,
        act_id=scene.act_id,
        number=scene.number,
        name=scene.name,
        beat_count=len(beats),
        changed_count=sum(1 for b in beats if any(_flags(b, seen_at, user_id))),
        my_note_count=sum(1 for n in notes if n.user_id == user_id),
        in_scene=in_scene,
        suggestion_count=sum(1 for n in notes if n.sent_at and not n.handled_at) if staff else 0,
        first_page=pages[0] if pages else None,
        last_page=pages[-1] if pages else None,
    )


def _names(ctx: Ctx, user_ids: set[str]) -> dict[str, str | None]:
    return {u.user_id: u.name for u in ctx.store.get_users(user_ids)} if user_ids else {}


def _beat_label(beat: BlockingBeat | None) -> str | None:
    if not beat:
        return None
    bits = [f"p. {beat.page}" if beat.page else None, beat.cue or beat.text]
    label = " · ".join(b for b in bits if b)
    return label if len(label) <= 80 else label[:79] + "…"


# ---- Reading --------------------------------------------------------------------------------------


def get_home(ctx: Ctx, user: User, show_id: str) -> BlockingHome:
    access = readable_show(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    staff = access.can(EDIT)
    seen = _seen(part, user.user_id)
    mine = _my_chars(part, user.user_id)
    scenes = [_summary(part, s, user.user_id, seen.get(s.scene_id), staff, mine) for s in part.scenes]
    open_show = access.show.status != "archived"
    return BlockingHome(
        scenes=scenes,
        can_edit=_can_edit(access),
        can_note=open_show,
        suggestion_count=sum(s.suggestion_count for s in scenes),
    )


def get_scene(ctx: Ctx, user: User, show_id: str, scene_id: str) -> SceneBlocking:
    """One scene's blocking, with what changed since the person last marked it seen (see mark_seen)."""
    access = readable_show(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    scene = _scene(part, scene_id)
    staff = access.can(EDIT)
    seen_at = _seen(part, user.user_id).get(scene_id)
    mine = _my_chars(part, user.user_id)
    in_scene = {a.char_id for a in part.appearances if a.scene_id == scene_id}
    beats = _beats(part, scene_id)
    theater_id = access.show.theater_id
    views = []
    for b in beats:
        is_new, is_changed = _flags(b, seen_at, user.user_id)
        views.append(
            BeatView(
                **b.model_dump(),
                photos=photo_views(ctx, theater_id, b.photo_ids),
                is_new=is_new,
                is_changed=is_changed,
            )
        )
    notes = [n for n in part.of(MyBlockingNote) if n.scene_id == scene_id]
    my_notes = sorted(
        (MyBlockingNoteView(**n.model_dump()) for n in notes if n.user_id == user.user_id),
        key=lambda n: n.created_at,
    )
    suggestions: list[Suggestion] = []
    if staff:
        waiting = [n for n in notes if n.sent_at and not n.handled_at]
        names = _names(ctx, {n.user_id for n in waiting})
        by_id = {b.beat_id: b for b in beats}
        suggestions = [
            Suggestion(
                **n.model_dump(),
                from_name=names.get(n.user_id),
                beat_label=_beat_label(by_id.get(n.beat_id or "")),
            )
            for n in sorted(waiting, key=lambda n: n.sent_at or "")
        ]
    characters = [
        StageCharacter(
            char_id=c.char_id, name=c.name, order=i, in_scene=c.char_id in in_scene, mine=c.char_id in mine
        )
        for i, c in enumerate(part.characters)
    ]
    return SceneBlocking(
        scene=_summary(part, scene, user.user_id, seen_at, staff, mine),
        beats=views,
        characters=characters,
        my_notes=my_notes,
        suggestions=suggestions,
        can_edit=_can_edit(access),
        can_note=access.show.status != "archived",
    )


def mark_seen(ctx: Ctx, user: User, show_id: str, scene_id: str) -> None:
    """The person has looked at the scene: clears its "changed" flags for next time."""
    readable_show(ctx, show_id, user)
    _scene(ctx.store.load_show(show_id), scene_id)
    ctx.store.put(*[BlockingSeen(show_id=show_id, scene_id=scene_id, user_id=user.user_id, at=now_iso())])


# ---- Beats (staff) --------------------------------------------------------------------------------


class BeatFields(Model):
    page: optional_text(10) = None  # type: ignore[valid-type]
    cue: optional_text(300) = None  # type: ignore[valid-type]
    text: Annotated[str, limited(1000)]
    marks: list[StageMark] = Field(default=[], max_length=60)
    arrows: list[StageArrow] = Field(default=[], max_length=60)
    pieces: list[StagePiece] = Field(default=[], max_length=30)
    photo_ids: list[str] = []


class CreateBeatBody(BeatFields):
    # Put it right after this beat; left out, it goes at the end of the scene.
    after_beat_id: str | None = None


class UpdateBeatBody(Model):
    page: optional_text(10) = None  # type: ignore[valid-type]
    cue: optional_text(300) = None  # type: ignore[valid-type]
    text: Annotated[str, limited(1000)] | None = None
    marks: list[StageMark] | None = Field(default=None, max_length=60)
    arrows: list[StageArrow] | None = Field(default=None, max_length=60)
    pieces: list[StagePiece] | None = Field(default=None, max_length=30)
    photo_ids: list[str] | None = None


class MoveBeatBody(Model):
    direction: Literal["up", "down"]


def _editor(ctx: Ctx, show_id: str, user: User) -> ShowAccess:
    access = readable_show(ctx, show_id, user).require_open()
    if not access.can(EDIT):
        raise Forbidden("Only staff can change the blocking. You can keep your own notes on it.")
    return access


def _check_marks(part: ShowPartition, marks: list[StageMark], arrows: list[StageArrow]) -> list[StageMark]:
    chars = {c.char_id for c in part.characters}
    if any(m.char_id not in chars for m in marks) or any(
        a.char_id and a.char_id not in chars for a in arrows
    ):
        raise Invalid("The diagram has a character that isn't in this show")
    # One mark per character: the last one wins.
    return list({m.char_id: m for m in marks}.values())


def _renumber(beats: list[BlockingBeat]) -> list[BlockingBeat]:
    """Orders 10, 20, 30... for the beats as listed, returning only those whose order changed."""
    changed = []
    for i, b in enumerate(beats):
        want = (i + 1) * ORDER_STEP
        if b.order != want:
            changed.append(b.model_copy(update={"order": want}))
    return changed


def create_beat(ctx: Ctx, user: User, show_id: str, scene_id: str, body: CreateBeatBody) -> BlockingBeat:
    _editor(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    _scene(part, scene_id)
    beats = _beats(part, scene_id)
    if len(beats) >= MAX_BEATS_PER_SCENE:
        raise Invalid(f"A scene can hold at most {MAX_BEATS_PER_SCENE} beats")
    marks = _check_marks(part, body.marks, body.arrows)
    stamp = now_iso()
    beat = BlockingBeat(
        **body.model_dump(exclude={"after_beat_id", "marks", "photo_ids"}),
        marks=marks,
        photo_ids=check_photo_ids(body.photo_ids),
        beat_id=new_id(),
        show_id=show_id,
        scene_id=scene_id,
        order=0,
        created_by=user.user_id,
        created_at=stamp,
        updated_at=stamp,
    )
    at = len(beats)
    if body.after_beat_id:
        at = next((i + 1 for i, b in enumerate(beats) if b.beat_id == body.after_beat_id), -1)
        if at < 0:
            raise Invalid("That beat isn't in this scene")
    listed = [*beats[:at], beat, *beats[at:]]
    renumbered = {b.beat_id: b for b in _renumber(listed)}
    beat = renumbered.pop(beat.beat_id, beat)
    ctx.store.put(*[beat, *renumbered.values()])
    return beat


def _find_beat(part: ShowPartition, beat_id: str) -> BlockingBeat:
    beat = next((b for b in part.of(BlockingBeat) if b.beat_id == beat_id), None)
    if not beat:
        raise NotFound("That beat wasn't found")
    return beat


def update_beat(ctx: Ctx, user: User, show_id: str, beat_id: str, body: UpdateBeatBody) -> BlockingBeat:
    access = _editor(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    beat = _find_beat(part, beat_id)
    fields = body.model_fields_set
    update: dict[str, object] = {k: getattr(body, k) for k in fields}
    for k in ("text", "marks", "arrows", "pieces", "photo_ids"):
        if k in update and update[k] is None:
            del update[k]
    marks = body.marks if body.marks is not None else beat.marks
    arrows = body.arrows if body.arrows is not None else beat.arrows
    if "marks" in update or "arrows" in update:
        update["marks"] = _check_marks(part, marks, arrows)
    if "photo_ids" in update:
        update["photo_ids"] = check_photo_ids(body.photo_ids or [])
    merged = beat.model_copy(update=update)
    stamp = now_iso()
    picture = ("marks", "arrows", "pieces")
    text_changed = merged.text != beat.text
    cue_changed = merged.cue != beat.cue
    moved = any(getattr(merged, k) != getattr(beat, k) for k in picture)
    extra: dict[str, object] = {"updated_at": stamp}
    if text_changed or cue_changed or moved:
        extra |= {
            "changed_at": stamp,
            "changed_by": user.user_id,
            "prev_text": beat.text if text_changed else None,
            "prev_cue": beat.cue if cue_changed else None,
        }
    merged = merged.model_copy(update=extra)
    ctx.store.put(*[merged])
    drop_photos(ctx, access.show.theater_id, [p for p in beat.photo_ids if p not in merged.photo_ids])
    return merged


def move_beat(ctx: Ctx, user: User, show_id: str, beat_id: str, body: MoveBeatBody) -> list[BlockingBeat]:
    """Swaps a beat with the one before or after it. Returns the scene's beats in their new order."""
    _editor(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    beat = _find_beat(part, beat_id)
    beats = _beats(part, beat.scene_id)
    i = next(i for i, b in enumerate(beats) if b.beat_id == beat_id)
    j = i - 1 if body.direction == "up" else i + 1
    if 0 <= j < len(beats):
        beats[i], beats[j] = beats[j], beats[i]
    changed = {b.beat_id: b for b in _renumber(beats)}
    if changed:
        ctx.store.put(*list(changed.values()))
    return [changed.get(b.beat_id, b) for b in beats]


def delete_beat(ctx: Ctx, user: User, show_id: str, beat_id: str) -> None:
    access = _editor(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    beat = _find_beat(part, beat_id)
    ctx.store.delete(blocking_records.beat_key(show_id, beat_id))
    drop_photos(ctx, access.show.theater_id, beat.photo_ids)
    # Private notes on it stay, on the scene.
    for n in part.of(MyBlockingNote):
        if n.beat_id == beat_id:
            ctx.store.put(n.model_copy(update={"beat_id": None}))


# ---- Personal notes (anyone in the show) ----------------------------------------------------------


class MyNoteBody(Model):
    scene_id: str
    beat_id: str | None = None
    page: optional_text(10) = None  # type: ignore[valid-type]
    text: Annotated[str, limited(1000)]


class UpdateMyNoteBody(Model):
    page: optional_text(10) = None  # type: ignore[valid-type]
    text: Annotated[str, limited(1000)] | None = None


def _member(ctx: Ctx, show_id: str, user: User) -> ShowAccess:
    return readable_show(ctx, show_id, user).require_open()


def _my_note(part: ShowPartition, user: User, note_id: str) -> MyBlockingNote:
    note = next(
        (n for n in part.of(MyBlockingNote) if n.note_id == note_id and n.user_id == user.user_id), None
    )
    if not note:
        raise NotFound("That note wasn't found")
    return note


def add_my_note(ctx: Ctx, user: User, show_id: str, body: MyNoteBody) -> MyBlockingNote:
    _member(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    _scene(part, body.scene_id)
    if body.beat_id:
        beat = _find_beat(part, body.beat_id)
        if beat.scene_id != body.scene_id:
            raise Invalid("That beat is in another scene")
    if sum(1 for n in part.of(MyBlockingNote) if n.user_id == user.user_id) >= MAX_NOTES_PER_PERSON:
        raise Invalid(f"You can keep up to {MAX_NOTES_PER_PERSON} blocking notes in a show")
    stamp = now_iso()
    note = MyBlockingNote(
        **body.model_dump(),
        note_id=new_id(),
        show_id=show_id,
        user_id=user.user_id,
        created_at=stamp,
        updated_at=stamp,
    )
    ctx.store.put(note)
    return note


def update_my_note(
    ctx: Ctx, user: User, show_id: str, note_id: str, body: UpdateMyNoteBody
) -> MyBlockingNote:
    _member(ctx, show_id, user)
    note = _my_note(ctx.store.load_show(show_id), user, note_id)
    if note.sent_at and not note.handled_at:
        raise Conflict("Stage management has this note now. Take it back to change it.")
    update: dict[str, object] = {k: getattr(body, k) for k in body.model_fields_set}
    if update.get("text") is None:
        update.pop("text", None)
    note = note.model_copy(update={**update, "updated_at": now_iso()})
    ctx.store.put(note)
    return note


def delete_my_note(ctx: Ctx, user: User, show_id: str, note_id: str) -> None:
    _member(ctx, show_id, user)
    _my_note(ctx.store.load_show(show_id), user, note_id)
    ctx.store.delete(blocking_records.my_note_key(show_id, user.user_id, note_id))


def send_my_note(ctx: Ctx, user: User, show_id: str, note_id: str) -> MyBlockingNote:
    """Shares one of your notes with stage management as a suggestion for the blocking."""
    _member(ctx, show_id, user)
    note = _my_note(ctx.store.load_show(show_id), user, note_id)
    if note.sent_at and not note.handled_at:
        raise Conflict("You've already sent this note")
    stamp = now_iso()
    note = note.model_copy(
        update={
            "sent_at": stamp,
            "handled_at": None,
            "handled_by": None,
            "handled_as": None,
            "updated_at": stamp,
        }
    )
    ctx.store.put(note)
    return note


def unsend_my_note(ctx: Ctx, user: User, show_id: str, note_id: str) -> MyBlockingNote:
    """Takes a suggestion back before staff get to it. It stays as your own note."""
    _member(ctx, show_id, user)
    note = _my_note(ctx.store.load_show(show_id), user, note_id)
    if not note.sent_at or note.handled_at:
        raise Conflict("That note isn't waiting with stage management")
    note = note.model_copy(update={"sent_at": None, "updated_at": now_iso()})
    ctx.store.put(note)
    return note


# ---- Suggestions (staff) --------------------------------------------------------------------------


class HandleBody(Model):
    # "add" makes a beat from it (placed after the beat it was written on, or at the end of the scene).
    action: Literal["add", "dismiss"]


class HandleResult(Model):
    note: MyBlockingNote
    beat: BlockingBeat | None = None


def handle_suggestion(ctx: Ctx, user: User, show_id: str, note_id: str, body: HandleBody) -> HandleResult:
    _editor(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    note = next((n for n in part.of(MyBlockingNote) if n.note_id == note_id and n.sent_at), None)
    if not note:
        raise NotFound("That suggestion wasn't found")
    if note.handled_at:
        raise Conflict("Someone has already dealt with that suggestion")
    beat = None
    if body.action == "add":
        after = note.beat_id if any(b.beat_id == note.beat_id for b in part.of(BlockingBeat)) else None
        beat = create_beat(
            ctx,
            user,
            show_id,
            note.scene_id,
            CreateBeatBody(page=note.page, text=note.text, after_beat_id=after),
        )
    stamp = now_iso()
    note = note.model_copy(
        update={
            "handled_at": stamp,
            "handled_by": user.user_id,
            "handled_as": "added" if body.action == "add" else "dismissed",
        }
    )
    ctx.store.put(note)
    return HandleResult(note=note, beat=beat)


# This feature's per-company switch (see services/features.py).
FEATURE = features.register(
    features.Toggle(
        name="blocking",
        label="Blocking",
        hint="Blocking notes by scene, and each actor's own notebook.",
        default=False,
        order=40,
    )
)
