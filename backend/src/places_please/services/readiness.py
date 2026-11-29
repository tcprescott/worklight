"""Scene readiness, milestones and rehearsal goals.

Each show has a readiness checklist (Blocked, Off-book, Music...), started from a play or musical preset.
Staff tick each scene's items on a grid, or mark an item as not needed for a scene. Milestones are dated
targets ("Act 1 off-book by Dec 12"): one that names a checklist item and some scenes or acts is met when
those scenes have it ticked, and off-book milestones give scenes their off-book dates. Each rehearsal call
can carry goals for the night, which can tick the board and point at a milestone.

Everyone in the show sees the whole board; only staff change it."""

from collections.abc import Callable
from datetime import date, timedelta
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import Field

from places_please import clock, mailer
from places_please.ids import new_id, now_iso
from places_please.models import (
    OFF_BOOK_ITEM,
    CallGoal,
    MarkState,
    Milestone,
    Model,
    ReadinessChecklist,
    ReadinessItem,
    SceneReadiness,
    Show,
    User,
)
from places_please.roles import ShowAction
from places_please.services import features
from places_please.services.base import (
    Ctx,
    Invalid,
    IsoDate,
    NotFound,
    ShowAccess,
    editable_show,
    maybe_text,
    optional_text,
    readable_show,
    text,
)
from places_please.store import ShowPartition

EDIT: ShowAction = "breakdown:edit"
# An off-book date this close shows as due.
DUE_SOON = timedelta(days=14)
MAX_ITEMS = 8
MAX_MILESTONES = 60
MAX_GOALS = 30

Preset = Literal["play", "musical"]

_BLOCKED = ReadinessItem(item_id="blocked", label="Blocked", short="Blk")
_OFF_BOOK = ReadinessItem(item_id=OFF_BOOK_ITEM, label="Off-book", short="Book")
_MUSIC = ReadinessItem(item_id="music", label="Music", short="Music")
_CHOREO = ReadinessItem(item_id="choreo", label="Choreo", short="Dance")
_POLISHED = ReadinessItem(item_id="polished", label="Polished", short="Pol")
PRESETS: dict[Preset, list[ReadinessItem]] = {
    "play": [_BLOCKED, _OFF_BOOK, _POLISHED],
    "musical": [_BLOCKED, _OFF_BOOK, _MUSIC, _CHOREO, _POLISHED],
}

# How a deadline stands: met, past and not met, within two weeks, or further off.
DeadlineState = Literal["done", "late", "due", "later"]


# ---- Views ---------------------------------------------------------------------------------------


class BoardAct(Model):
    act_id: str
    name: str
    # The earliest off-book date for the whole act, for its header.
    off_book_date: str | None = None


class BoardScene(Model):
    scene_id: str
    act_id: str
    number: str
    name: str
    done: list[str] = []
    not_needed: list[str] = []
    off_book_date: str | None = None
    off_book_state: DeadlineState | None = None
    # The person looking is in this scene.
    mine: bool = False


class MilestoneView(Milestone):
    # The scenes it covers once acts are expanded, in script order.
    covered_scene_ids: list[str] = []
    # Of those, how many have the item ticked (or don't need it).
    done_count: int = 0
    state: DeadlineState


class MyOffBook(Model):
    """One off-book date for the person looking, and their scenes due then."""

    date: str
    scene_ids: list[str]
    labels: list[str]
    state: DeadlineState


class GoalCall(Model):
    """A call on the goals picker, with how its goals stand."""

    call_id: str
    date: str
    start: str
    title: str | None = None
    type: str
    goal_count: int = 0
    done_count: int = 0


class ReadinessBoard(Model):
    items: list[ReadinessItem]
    acts: list[BoardAct]
    scenes: list[BoardScene]
    milestones: list[MilestoneView]
    # The show-wide off-book date from show settings: scenes no off-book milestone covers fall back to it.
    show_off_book_date: str | None = None
    # The person's own off-book dates, soonest first (cast only).
    my_off_book: list[MyOffBook] = []
    opening_date: str | None = None
    # Calls that can carry goals: every call for staff, published ones for everyone else.
    calls: list[GoalCall] = []
    can_edit: bool


class GoalView(CallGoal):
    done_by_name: str | None = None
    # "2.2 Blocked", for a goal that ticks the board.
    ticks_label: str | None = None
    milestone_title: str | None = None


class CallGoals(Model):
    call_id: str
    goals: list[GoalView]
    can_edit: bool


# ---- Reading -------------------------------------------------------------------------------------


def checklist_items(part: ShowPartition) -> list[ReadinessItem]:
    saved = part.of(ReadinessChecklist)
    return saved[0].items if saved else list(PRESETS["play"])


def _state(deadline: str, met: bool, today: str) -> DeadlineState:
    if met:
        return "done"
    if deadline < today:
        return "late"
    if deadline <= (date.fromisoformat(today) + DUE_SOON).isoformat():
        return "due"
    return "later"


def _covered(m: Milestone, part: ShowPartition) -> list[str]:
    acts, scenes = set(m.act_ids), set(m.scene_ids)
    return [s.scene_id for s in part.scenes if s.act_id in acts or s.scene_id in scenes]


def _marks(part: ShowPartition) -> dict[str, SceneReadiness]:
    return {r.scene_id: r for r in part.of(SceneReadiness)}


def _ticked(mark: SceneReadiness | None, item_id: str) -> bool:
    return bool(mark and (item_id in mark.done or item_id in mark.not_needed))


def off_book_dates(show: Show, part: ShowPartition) -> dict[str, str]:
    """scene id -> its off-book date: the earliest off-book milestone covering it, else the show's date."""
    out: dict[str, str] = {}
    for m in part.of(Milestone):
        if m.item_id != OFF_BOOK_ITEM:
            continue
        for sid in _covered(m, part):
            if sid not in out or m.date < out[sid]:
                out[sid] = m.date
    if show.off_book_date:
        for s in part.scenes:
            out.setdefault(s.scene_id, show.off_book_date)
    return out


def scenes_for(part: ShowPartition, user_id: str) -> set[str]:
    """The scenes a person is in, through the parts they're cast in."""
    chars = {c.char_id for c in part.characters if user_id in c.cast_user_ids}
    return {a.scene_id for a in part.appearances if a.char_id in chars}


def _scene_label(part: ShowPartition, scene_id: str) -> str:
    s = next((s for s in part.scenes if s.scene_id == scene_id), None)
    return f"{s.number} {s.name}".strip() if s else "?"


def get_board(ctx: Ctx, user: User, show_id: str) -> ReadinessBoard:
    access = readable_show(ctx, show_id, user)
    show = access.show
    part = ctx.store.load_show(show_id)
    today = clock.today().isoformat()
    items = checklist_items(part)
    known = {i.item_id for i in items}
    marks = _marks(part)
    off_book = off_book_dates(show, part)
    mine = scenes_for(part, user.user_id)

    scenes = []
    for s in part.scenes:
        mark = marks.get(s.scene_id)
        when = off_book.get(s.scene_id)
        scenes.append(
            BoardScene(
                scene_id=s.scene_id,
                act_id=s.act_id,
                number=s.number,
                name=s.name,
                done=[i for i in (mark.done if mark else []) if i in known],
                not_needed=[i for i in (mark.not_needed if mark else []) if i in known],
                off_book_date=when,
                off_book_state=_state(when, _ticked(mark, OFF_BOOK_ITEM), today) if when else None,
                mine=s.scene_id in mine,
            )
        )
    acts = []
    for a in part.acts:
        dates = [off_book[s.scene_id] for s in part.scenes if s.act_id == a.act_id and s.scene_id in off_book]
        acts.append(BoardAct(act_id=a.act_id, name=a.name, off_book_date=min(dates) if dates else None))

    milestones = []
    for m in sorted(part.of(Milestone), key=lambda m: (m.date, m.title)):
        covered = _covered(m, part) if m.item_id in known else []
        done = sum(1 for sid in covered if _ticked(marks.get(sid), m.item_id or ""))
        # A milestone with no scenes to tick (a stumble-through) counts as met once its date has passed.
        met = done == len(covered) if covered else m.date < today
        milestones.append(
            MilestoneView(
                **m.model_dump(), covered_scene_ids=covered, done_count=done, state=_state(m.date, met, today)
            )
        )

    my_off_book: dict[str, list[str]] = {}
    for s in part.scenes:
        if (
            s.scene_id in mine
            and s.scene_id in off_book
            and not _ticked(marks.get(s.scene_id), OFF_BOOK_ITEM)
        ):
            my_off_book.setdefault(off_book[s.scene_id], []).append(s.scene_id)

    staff = access.can(EDIT)
    goals_by_call: dict[str, list[CallGoal]] = {}
    for g in part.of(CallGoal):
        goals_by_call.setdefault(g.call_id, []).append(g)
    calls = []
    for c in part.calls:
        content = c if staff else c.published
        if not content or content.cancelled:
            continue
        mine_goals = goals_by_call.get(c.call_id, [])
        calls.append(
            GoalCall(
                call_id=c.call_id,
                date=content.date,
                start=content.start,
                title=content.title,
                type=content.type,
                goal_count=len(mine_goals),
                done_count=sum(1 for g in mine_goals if g.done_at),
            )
        )
    calls.sort(key=lambda c: (c.date, c.start))

    return ReadinessBoard(
        items=items,
        acts=acts,
        scenes=scenes,
        milestones=milestones,
        show_off_book_date=show.off_book_date,
        my_off_book=[
            MyOffBook(
                date=d,
                scene_ids=ids,
                labels=[_scene_label(part, i) for i in ids],
                state=_state(d, False, today),
            )
            for d, ids in sorted(my_off_book.items())
        ],
        opening_date=show.opening_date,
        calls=calls,
        can_edit=staff and show.status != "archived",
    )


# ---- The checklist -------------------------------------------------------------------------------


class ChecklistItemBody(Model):
    # Leave out for a new item.
    item_id: str | None = None
    label: Annotated[str, text(30)]
    short: Annotated[str, text(6)]


class PutChecklistBody(Model):
    """Either a preset to start from, or the full list of items in order."""

    preset: Preset | None = None
    items: list[ChecklistItemBody] | None = Field(default=None, max_length=MAX_ITEMS)


def put_checklist(ctx: Ctx, user: User, show_id: str, body: PutChecklistBody) -> ReadinessBoard:
    editable_show(ctx, show_id, user, EDIT)
    if body.preset:
        items = list(PRESETS[body.preset])
    elif body.items:
        seen: set[str] = set()
        items = []
        for i in body.items:
            item_id = i.item_id or new_id()
            if item_id in seen:
                raise Invalid("Each checklist item can appear once")
            seen.add(item_id)
            items.append(ReadinessItem(item_id=item_id, label=i.label, short=i.short))
        if OFF_BOOK_ITEM not in seen:
            raise Invalid("The checklist needs its off-book item, since off-book dates hang off it")
    else:
        raise Invalid("Send a preset or the list of items")
    ctx.store.put_show_record(ReadinessChecklist(show_id=show_id, items=items, updated_at=now_iso()))
    return get_board(ctx, user, show_id)


# ---- Ticking scenes ------------------------------------------------------------------------------


class ReadinessMarkBody(Model):
    state: MarkState


def _set_mark(
    ctx: Ctx, user: User, part: ShowPartition, show_id: str, scene_id: str, item_id: str, state: str
) -> None:
    if not any(s.scene_id == scene_id for s in part.scenes):
        raise NotFound("Scene not found")
    if item_id not in {i.item_id for i in checklist_items(part)}:
        raise NotFound("That item isn't on this show's checklist")
    mark = _marks(part).get(scene_id)
    done = [i for i in (mark.done if mark else []) if i != item_id]
    not_needed = [i for i in (mark.not_needed if mark else []) if i != item_id]
    if state == "done":
        done.append(item_id)
    elif state == "not_needed":
        not_needed.append(item_id)
    ctx.store.put_show_record(
        SceneReadiness(
            show_id=show_id,
            scene_id=scene_id,
            done=done,
            not_needed=not_needed,
            updated_at=now_iso(),
            updated_by=user.user_id,
        ),
        scene_id,
    )


def set_mark(
    ctx: Ctx, user: User, show_id: str, scene_id: str, item_id: str, body: ReadinessMarkBody
) -> BoardScene:
    editable_show(ctx, show_id, user, EDIT)
    _set_mark(ctx, user, ctx.store.load_show(show_id), show_id, scene_id, item_id, body.state)
    board = get_board(ctx, user, show_id)
    return next(s for s in board.scenes if s.scene_id == scene_id)


# ---- Milestones ----------------------------------------------------------------------------------


class MilestoneBody(Model):
    title: Annotated[str, text(80)]
    date: IsoDate
    item_id: str | None = None
    act_ids: list[str] = Field(default=[], max_length=20)
    scene_ids: list[str] = Field(default=[], max_length=200)
    note: optional_text(300) = None  # type: ignore[valid-type]


class UpdateMilestoneBody(Model):
    title: maybe_text(80) = None  # type: ignore[valid-type]
    date: IsoDate | None = None
    item_id: str | None = None
    act_ids: list[str] | None = Field(default=None, max_length=20)
    scene_ids: list[str] | None = Field(default=None, max_length=200)
    note: optional_text(300) = None  # type: ignore[valid-type]


def _check_targets(part: ShowPartition, m: Milestone) -> None:
    if m.item_id is not None and m.item_id not in {i.item_id for i in checklist_items(part)}:
        raise Invalid("That item isn't on this show's checklist")
    if set(m.act_ids) - {a.act_id for a in part.acts}:
        raise Invalid("One of those acts isn't in this show")
    if set(m.scene_ids) - {s.scene_id for s in part.scenes}:
        raise Invalid("One of those scenes isn't in this show")
    if (m.act_ids or m.scene_ids) and m.item_id is None:
        raise Invalid("Pick the checklist item those scenes need, e.g. Off-book")


def create_milestone(ctx: Ctx, user: User, show_id: str, body: MilestoneBody) -> Milestone:
    editable_show(ctx, show_id, user, EDIT)
    part = ctx.store.load_show(show_id)
    if len(part.of(Milestone)) >= MAX_MILESTONES:
        raise Invalid(f"A show can have at most {MAX_MILESTONES} milestones")
    stamp = now_iso()
    m = Milestone(
        milestone_id=new_id(),
        show_id=show_id,
        title=body.title,
        date=body.date,
        item_id=body.item_id,
        act_ids=list(dict.fromkeys(body.act_ids)),
        scene_ids=list(dict.fromkeys(body.scene_ids)),
        note=body.note,
        created_at=stamp,
        updated_at=stamp,
    )
    _check_targets(part, m)
    ctx.store.put_show_record(m, m.milestone_id)
    return m


def _milestone(part: ShowPartition, milestone_id: str) -> Milestone:
    m = next((m for m in part.of(Milestone) if m.milestone_id == milestone_id), None)
    if not m:
        raise NotFound("Milestone not found")
    return m


def update_milestone(
    ctx: Ctx, user: User, show_id: str, milestone_id: str, body: UpdateMilestoneBody
) -> Milestone:
    editable_show(ctx, show_id, user, EDIT)
    part = ctx.store.load_show(show_id)
    m = _milestone(part, milestone_id)
    update: dict[str, object] = {"updated_at": now_iso()}
    for name in ("title", "date", "act_ids", "scene_ids"):
        value = getattr(body, name)
        if value is not None:
            update[name] = list(dict.fromkeys(value)) if isinstance(value, list) else value
    for name in ("item_id", "note"):
        if name in body.model_fields_set:
            update[name] = getattr(body, name)
    updated = m.model_copy(update=update)
    _check_targets(part, updated)
    ctx.store.put_show_record(updated, updated.milestone_id)
    return updated


def delete_milestone(ctx: Ctx, user: User, show_id: str, milestone_id: str) -> None:
    editable_show(ctx, show_id, user, EDIT)
    part = ctx.store.load_show(show_id)
    _milestone(part, milestone_id)
    ctx.store.delete_show_record(Milestone, show_id, milestone_id)
    # Goals that pointed at it just stop pointing anywhere.
    for g in part.of(CallGoal):
        if g.milestone_id == milestone_id:
            _put_goal(ctx, g.model_copy(update={"milestone_id": None}))


# ---- Goals on a call -----------------------------------------------------------------------------


def _put_goal(ctx: Ctx, goal: CallGoal) -> None:
    ctx.store.put_show_record(goal, f"{goal.call_id}#{goal.goal_id}")


def _call_for(access: ShowAccess, part: ShowPartition, call_id: str, staff: bool) -> None:
    call = next((c for c in part.calls if c.call_id == call_id), None)
    # Cast and crew only see calls that have been published.
    if not call or (not staff and not call.published):
        raise NotFound("Call not found")


def _goal_views(ctx: Ctx, part: ShowPartition, goals: list[CallGoal]) -> list[GoalView]:
    items = {i.item_id: i.label for i in checklist_items(part)}
    milestones = {m.milestone_id: m.title for m in part.of(Milestone)}
    names = {u.user_id: u.name for u in ctx.store.get_users({g.done_by for g in goals if g.done_by})}
    out = []
    for g in sorted(goals, key=lambda g: g.order):
        ticks = None
        if g.scene_id and g.item_id in items:
            ticks = f"{_scene_label(part, g.scene_id).split(' ')[0]} {items[g.item_id]}"
        out.append(
            GoalView(
                **g.model_dump(),
                done_by_name=names.get(g.done_by) if g.done_by else None,
                ticks_label=ticks,
                milestone_title=milestones.get(g.milestone_id) if g.milestone_id else None,
            )
        )
    return out


def get_goals(ctx: Ctx, user: User, show_id: str, call_id: str) -> CallGoals:
    access = readable_show(ctx, show_id, user)
    part = ctx.store.load_show(show_id)
    staff = access.can(EDIT)
    _call_for(access, part, call_id, staff)
    goals = [g for g in part.of(CallGoal) if g.call_id == call_id]
    return CallGoals(
        call_id=call_id,
        goals=_goal_views(ctx, part, goals),
        can_edit=staff and access.show.status != "archived",
    )


class GoalBody(Model):
    text: Annotated[str, text(200)]
    scene_id: str | None = None
    item_id: str | None = None
    milestone_id: str | None = None


class UpdateGoalBody(Model):
    text: maybe_text(200) = None  # type: ignore[valid-type]
    scene_id: str | None = None
    item_id: str | None = None
    milestone_id: str | None = None
    # Ticking a goal that names a scene and item ticks them on the board too.
    done: bool | None = None
    # Carry the goal over to another call (one that hasn't happened yet, normally).
    call_id: str | None = None


def _check_goal(part: ShowPartition, g: CallGoal) -> None:
    if (g.scene_id is None) != (g.item_id is None):
        raise Invalid("A goal that ticks the board needs both a scene and a checklist item")
    if g.scene_id and not any(s.scene_id == g.scene_id for s in part.scenes):
        raise Invalid("That scene isn't in this show")
    if g.item_id and g.item_id not in {i.item_id for i in checklist_items(part)}:
        raise Invalid("That item isn't on this show's checklist")
    if g.milestone_id and not any(m.milestone_id == g.milestone_id for m in part.of(Milestone)):
        raise Invalid("Milestone not found")


def add_goal(ctx: Ctx, user: User, show_id: str, call_id: str, body: GoalBody) -> GoalView:
    access = editable_show(ctx, show_id, user, EDIT)
    part = ctx.store.load_show(show_id)
    _call_for(access, part, call_id, True)
    existing = [g for g in part.of(CallGoal) if g.call_id == call_id]
    if len(existing) >= MAX_GOALS:
        raise Invalid(f"A call can have at most {MAX_GOALS} goals")
    stamp = now_iso()
    goal = CallGoal(
        goal_id=new_id(),
        show_id=show_id,
        call_id=call_id,
        text=body.text,
        order=max((g.order for g in existing), default=0) + 1,
        scene_id=body.scene_id,
        item_id=body.item_id,
        milestone_id=body.milestone_id,
        created_at=stamp,
        updated_at=stamp,
    )
    _check_goal(part, goal)
    _put_goal(ctx, goal)
    return _goal_views(ctx, part, [goal])[0]


def _goal(part: ShowPartition, call_id: str, goal_id: str) -> CallGoal:
    g = next((g for g in part.of(CallGoal) if g.call_id == call_id and g.goal_id == goal_id), None)
    if not g:
        raise NotFound("Goal not found")
    return g


def update_goal(
    ctx: Ctx, user: User, show_id: str, call_id: str, goal_id: str, body: UpdateGoalBody
) -> GoalView:
    access = editable_show(ctx, show_id, user, EDIT)
    part = ctx.store.load_show(show_id)
    goal = _goal(part, call_id, goal_id)
    fields = body.model_fields_set
    update: dict[str, object] = {"updated_at": now_iso()}
    if body.text is not None:
        update["text"] = body.text
    for name in ("scene_id", "item_id", "milestone_id"):
        if name in fields:
            update[name] = getattr(body, name)
    if body.done is True and not goal.done_at:
        update["done_at"] = now_iso()
        update["done_by"] = user.user_id
    elif body.done is False:
        update["done_at"] = None
        update["done_by"] = None
    moving = body.call_id is not None and body.call_id != call_id
    if moving:
        assert body.call_id
        _call_for(access, part, body.call_id, True)
        others = [g.order for g in part.of(CallGoal) if g.call_id == body.call_id]
        update["call_id"] = body.call_id
        update["order"] = max(others, default=0) + 1
    updated = goal.model_copy(update=update)
    _check_goal(part, updated)
    _put_goal(ctx, updated)
    if moving:
        ctx.store.delete_show_record(CallGoal, show_id, f"{call_id}#{goal_id}")
    if body.done is True and updated.scene_id and updated.item_id:
        _set_mark(ctx, user, part, show_id, updated.scene_id, updated.item_id, "done")
    return _goal_views(ctx, part, [updated])[0]


def delete_goal(ctx: Ctx, user: User, show_id: str, call_id: str, goal_id: str) -> None:
    editable_show(ctx, show_id, user, EDIT)
    part = ctx.store.load_show(show_id)
    _goal(part, call_id, goal_id)
    ctx.store.delete_show_record(CallGoal, show_id, f"{call_id}#{goal_id}")


# ---- The day-before reminder ---------------------------------------------------------------------

REMINDER_WINDOW = timedelta(days=7)


def reminder_lines(ctx: Ctx, show: Show) -> Callable[[str], list[str]]:
    """For the call reminder: "Off-book for 1.1 and 2.2 by Friday, December 12" when that's within a week."""
    part = ctx.store.load_show(show.show_id)
    today = clock.now().astimezone(ZoneInfo(show.timezone)).date()
    horizon = (today + REMINDER_WINDOW).isoformat()
    off_book = off_book_dates(show, part)
    marks = _marks(part)

    def lines(user_id: str) -> list[str]:
        due: dict[str, list[str]] = {}
        for s in part.scenes:
            when = off_book.get(s.scene_id)
            if (
                when
                and today.isoformat() <= when <= horizon
                and s.scene_id in scenes_for(part, user_id)
                and not _ticked(marks.get(s.scene_id), OFF_BOOK_ITEM)
            ):
                due.setdefault(when, []).append(s.number)
        return [
            f"Off-book for {_and(numbers)} by {mailer.pretty_date(when)}."
            for when, numbers in sorted(due.items())
        ]

    return lines


def _and(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _register() -> None:
    from places_please.services import notify

    notify.REMINDER_EXTRAS.append(reminder_lines)


_register()


# This feature's per-company switch (see services/features.py).
FEATURE = features.register(
    features.Toggle(
        name="readiness",
        label="Readiness",
        hint="Milestones and per-rehearsal goals that show how ready the show is.",
        default=False,
        order=70,
    )
)
