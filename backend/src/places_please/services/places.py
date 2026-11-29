"""Performance nights: curtain time, the half hour / fifteen / five / places calls, and nudging the late.

Stage management taps each call when it's time (holds happen), and it goes to the phone of everyone
called that night. Who has arrived comes from attendance (services/tech.py): "I'm here", or staff
checking someone in.
"""

from dataclasses import dataclass

from places_please.ids import now_iso
from places_please.mailer import pretty_time
from places_please.models import CheckIn, Model, Show, User
from places_please.push import PushMessage
from places_please.records import places as places_records
from places_please.records.places import PlacesCallSent, PlacesMark, PlacesNight
from places_please.services.base import Ctx, Invalid, NotFound, OptionalTime, editable_show, readable_show
from places_please.services.push import push_to
from places_please.services.schedule import Called, _load_cast, from_minutes, to_minutes
from places_please.services.tech import _called_by_day, local_now

# Each call, counted back from curtain the theater way: half hour is called 35 minutes before curtain.
MARKS: list[tuple[PlacesMark, str, int]] = [
    ("half", "Half hour", 35),
    ("fifteen", "Fifteen", 20),
    ("five", "Five", 10),
    ("places", "Places", 5),
]
_PUSH_TITLE: dict[PlacesMark, str] = {
    "half": "Half hour, please",
    "fifteen": "Fifteen minutes, please",
    "five": "Five minutes, please",
    "places": "Places, please",
}
# Nights that get call buttons.
PLACES_TYPES = ("performance", "dress")
# With nothing saved yet, curtain is guessed this long after the night's first call.
CURTAIN_AFTER_CALL_MINUTES = 60


class PlacesMarkView(Model):
    mark: PlacesMark
    label: str
    # When it's due, from curtain.
    due: str
    sent_at: str | None = None
    sent_by_name: str | None = None
    called: int = 0
    reached: int = 0


class PlacesView(Model):
    date: str
    curtain: str
    # True until someone saves tonight's curtain: it's a guess from the call time or an earlier night.
    curtain_guessed: bool
    marks: list[PlacesMarkView]
    # The first call not sent yet.
    next_mark: PlacesMark | None = None
    # user id -> when they were last nudged.
    nudged: dict[str, str] = {}
    # Whether this deployment can push at all.
    push_on: bool
    # Calls and nudges only go out on the night itself.
    live: bool


class CurtainBody(Model):
    curtain: OptionalTime = None


class NudgeBody(Model):
    # Leave out to nudge everyone called tonight who isn't in and hasn't said they're out.
    user_ids: list[str] | None = None


class NudgeResult(Model):
    night: PlacesView
    nudged: int
    reached: int


@dataclass
class _Night:
    """What the service needs about one night: who's called, and when the night's first call is."""

    show: Show
    first_call: str
    called: dict[str, Called]
    checkins: dict[str, CheckIn]


def _night(ctx: Ctx, show: Show, date: str) -> _Night:
    cast, _ = _load_cast(ctx, show)
    found = _called_by_day(ctx, show.show_id, cast).get(date)
    if not found or not any(c.type in PLACES_TYPES for c in found[0]):
        raise NotFound("There's no performance or dress rehearsal that day")
    calls, called = found
    checkins = {c.user_id: c for c in ctx.store.list_checkins(show.show_id, date)}
    return _Night(show=show, first_call=min(c.start for c in calls), called=called, checkins=checkins)


def _record(ctx: Ctx, show_id: str, date: str) -> PlacesNight:
    return ctx.store.get(PlacesNight, places_records.night_key(show_id, date)) or PlacesNight(
        show_id=show_id, date=date, updated_at=now_iso()
    )


def _curtain(ctx: Ctx, record: PlacesNight, night: _Night) -> tuple[str, bool]:
    if record.curtain:
        return record.curtain, False
    # The most recent night before this one with a curtain saved, else an hour after call.
    earlier = [
        n for n in places_records.list_nights(ctx.store, record.show_id) if n.curtain and n.date < record.date
    ]
    if earlier:
        return earlier[-1].curtain or "", True
    return from_minutes(to_minutes(night.first_call) + CURTAIN_AFTER_CALL_MINUTES), True


def _view(ctx: Ctx, record: PlacesNight, night: _Night) -> PlacesView:
    curtain, guessed = _curtain(ctx, record, night)
    sent = {c.mark: c for c in record.calls}
    names = {u.user_id: u.name for u in ctx.store.get_users({c.sent_by for c in record.calls})}
    marks = []
    for mark, label, before in MARKS:
        s = sent.get(mark)
        marks.append(
            PlacesMarkView(
                mark=mark,
                label=label,
                due=from_minutes(to_minutes(curtain) - before),
                sent_at=s.sent_at if s else None,
                sent_by_name=(names.get(s.sent_by) or "Staff") if s else None,
                called=s.called if s else 0,
                reached=s.reached if s else 0,
            )
        )
    today, _ = local_now(night.show.timezone)
    return PlacesView(
        date=record.date,
        curtain=curtain,
        curtain_guessed=guessed,
        marks=marks,
        next_mark=next((m.mark for m in marks if not m.sent_at), None),
        nudged=record.nudged,
        push_on=bool(ctx.push.enabled),
        live=record.date == today,
    )


def _out(c: CheckIn | None) -> bool:
    return bool(c and (c.report == "absent" or c.status == "absent"))


def _here(c: CheckIn | None) -> bool:
    return bool(c and c.status in ("on_time", "late"))


def get_night(ctx: Ctx, user: User, show_id: str, date: str) -> PlacesView:
    show = readable_show(ctx, show_id, user, "schedule:edit").show
    return _view(ctx, _record(ctx, show_id, date), _night(ctx, show, date))


def set_curtain(ctx: Ctx, user: User, show_id: str, date: str, body: CurtainBody) -> PlacesView:
    """Saves (or, with null, forgets) the night's curtain time."""
    show = editable_show(ctx, show_id, user, "schedule:edit").show
    night = _night(ctx, show, date)
    record = _record(ctx, show_id, date).model_copy(update={"curtain": body.curtain, "updated_at": now_iso()})
    ctx.store.put(record)
    return _view(ctx, record, night)


def _live(night: _Night, date: str) -> None:
    today, _ = local_now(night.show.timezone)
    if date != today:
        raise Invalid("Calls and nudges only go out on the night itself")


def send_call(ctx: Ctx, user: User, show_id: str, date: str, mark: PlacesMark) -> PlacesView:
    """Sends half hour, fifteen, five or places to everyone called tonight who hasn't said they're out.

    Sending one again (it was missed, or the house is held) sends it again and updates the time."""
    show = editable_show(ctx, show_id, user, "schedule:edit").show
    night = _night(ctx, show, date)
    _live(night, date)
    record = _record(ctx, show_id, date)
    curtain, _ = _curtain(ctx, record, night)
    # Not the person sending it: they know.
    audience = [uid for uid in night.called if uid != user.user_id and not _out(night.checkins.get(uid))]
    message = PushMessage(
        title=_PUSH_TITLE[mark],
        body=f"Curtain at {pretty_time(curtain)}. {show.name}",
        url=ctx.link(f"/shows/{show_id}/calls"),
        # A newer call replaces the older one on the lock screen.
        tag=f"places-{show_id}-{date}",
        urgent=True,
    )
    reached = 0
    if ctx.push.enabled:
        reached = sum(1 for uid in audience if push_to(ctx, uid, message) > 0)
    stamp = now_iso()
    entry = PlacesCallSent(
        mark=mark, sent_at=stamp, sent_by=user.user_id, called=len(audience), reached=reached
    )
    record = record.model_copy(
        update={"calls": [c for c in record.calls if c.mark != mark] + [entry], "updated_at": stamp}
    )
    ctx.store.put(record)
    return _view(ctx, record, night)


def nudge(ctx: Ctx, user: User, show_id: str, date: str, body: NudgeBody) -> NudgeResult:
    """Pushes "We don't have you signed in" to people called tonight who aren't in yet."""
    show = editable_show(ctx, show_id, user, "schedule:edit").show
    night = _night(ctx, show, date)
    _live(night, date)
    missing = [
        uid
        for uid in night.called
        if uid != user.user_id and not _here(night.checkins.get(uid)) and not _out(night.checkins.get(uid))
    ]
    if body.user_ids is None:
        targets = missing
    else:
        if any(uid not in night.called for uid in body.user_ids):
            raise Invalid("userIds can only name people called that night")
        targets = [uid for uid in dict.fromkeys(body.user_ids) if uid in missing]
    record = _record(ctx, show_id, date)
    curtain, _ = _curtain(ctx, record, night)
    message = PushMessage(
        title="We don't have you signed in",
        body=(
            f'{show.name}: curtain is at {pretty_time(curtain)}. Tap "I\'m here" when you arrive, '
            "or let stage management know if you're running late."
        ),
        url=ctx.link(f"/shows/{show_id}/calls"),
        tag=f"nudge-{show_id}-{date}",
        urgent=True,
    )
    reached = 0
    if ctx.push.enabled:
        reached = sum(1 for uid in targets if push_to(ctx, uid, message) > 0)
    stamp = now_iso()
    record = record.model_copy(
        update={"nudged": {**record.nudged, **{uid: stamp for uid in targets}}, "updated_at": stamp}
    )
    if targets:
        ctx.store.put(record)
    return NudgeResult(night=_view(ctx, record, night), nudged=len(targets), reached=reached)
