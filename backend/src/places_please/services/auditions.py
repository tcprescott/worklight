"""Auditions and casting.

Anyone with a show's sign-up link fills in one form and picks a slot, without an account. Show staff run the
day from a running-order board (check-in, private notes and 1-3 stars, callbacks), then cast role by role.
Posting the cast list invites everyone cast to the show in their parts, the normal way, and copies the nights
they said they can't make into their own conflicts.

Only show staff (members:invite) see anything here. Auditioners see only their own sign-up, through the link
emailed to them.
"""

from datetime import date, datetime, time, timedelta
from html import escape
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import Field, model_validator

from places_please import clock
from places_please.audition_store import AuditionStore
from places_please.calendar import DayKind, show_days
from places_please.ids import new_id, new_token, now_iso, sha256
from places_please.mailer import Email, _layout, _pretty_date, _pretty_time
from places_please.models import (
    Auditioner,
    AuditionNote,
    AuditionQuestion,
    AuditionQuestionKind,
    AuditionSetup,
    AuditionSlot,
    Character,
    DateConflict,
    Model,
    Show,
    User,
)
from places_please.roles import ShowAction
from places_please.services import features
from places_please.services.base import (
    Conflict,
    Ctx,
    Invalid,
    IsoDate,
    NotFound,
    Time,
    editable_show,
    optional_text,
    readable_show,
    text,
)
from places_please.services.base import (
    Email as EmailField,
)

# How long after closing night audition records stay before DynamoDB deletes them.
KEEP_DAYS_AFTER_CLOSING = 30
MAX_PEOPLE = 400
MAX_SLOTS = 200
ACTION: ShowAction = "members:invite"


def _db(ctx: Ctx) -> AuditionStore:
    return AuditionStore(ctx.store)


def _expires(show: Show) -> int:
    end = date.fromisoformat(show.end_date) + timedelta(days=KEEP_DAYS_AFTER_CLOSING)
    return int(datetime.combine(end, time(), tzinfo=ZoneInfo(show.timezone)).timestamp())


# ---- Views ----------------------------------------------------------------------------------------


class AuditionRole(Model):
    char_id: str
    name: str
    ensemble: bool = False
    # Already cast in the show's breakdown (by someone not from auditions, or posted earlier).
    cast_names: list[str] = []


class AuditionDay(Model):
    """A date the show needs people, for the conflicts step."""

    date: str
    kind: DayKind
    start: str | None = None
    end: str | None = None


class SlotView(Model):
    slot_id: str
    date: str
    start: str
    capacity: int
    location: str | None = None
    taken: int = 0


class PublicAudition(Model):
    """What the sign-up page shows. Nothing about who else signed up beyond how full each slot is."""

    show_name: str
    theater_name: str
    open: bool
    intro: str | None = None
    location: str | None = None
    venue: str | None = None
    roles: list[AuditionRole]
    days: list[AuditionDay]
    # The first night that's "no conflicts allowed" (tech and performances), if set.
    no_conflicts_from: str | None = None
    slots: list[SlotView]
    questions: list[AuditionQuestion]


class MySignup(Model):
    """An auditioner's own sign-up, as they entered it."""

    name: str
    email: str
    phone: str | None = None
    minor: bool = False
    age: int | None = None
    guardian_name: str | None = None
    guardian_phone: str | None = None
    guardian_email: str | None = None
    char_ids: list[str] = []
    any_role: bool = False
    conflict_dates: list[str] = []
    conflict_note: str | None = None
    answers: dict[str, list[str]] = {}
    slot_id: str | None = None
    status: Literal["signed_up", "cancelled"] = "signed_up"


class SignupPage(Model):
    audition: PublicAudition
    signup: MySignup


class SignedUp(Model):
    name: str
    slot: SlotView | None = None
    email: str


class StaffNote(Model):
    user_id: str
    name: str
    text: str | None = None
    stars: int = 0
    mine: bool = False
    updated_at: str


class AuditionerView(Model):
    person_id: str
    name: str
    email: str
    phone: str | None = None
    minor: bool = False
    age: int | None = None
    guardian_name: str | None = None
    guardian_phone: str | None = None
    guardian_email: str | None = None
    char_ids: list[str] = []
    any_role: bool = False
    conflict_dates: list[str] = []
    conflict_note: str | None = None
    answers: dict[str, list[str]] = {}
    slot_id: str | None = None
    walk_in: bool = False
    cancelled: bool = False
    checked_in_at: str | None = None
    seen: bool = False
    callback: bool = False
    callback_char_ids: list[str] = []
    callback_sent_at: str | None = None
    cast_char_ids: list[str] = []
    invited_user_id: str | None = None
    thanked_at: str | None = None
    notes: list[StaffNote] = []
    # Average of the staff ratings that have one; 0 when nobody has rated.
    stars: float = 0
    created_at: str


class AuditionBoard(Model):
    show_id: str
    open: bool
    # The public sign-up link, ready to share.
    link: str
    intro: str | None = None
    location: str | None = None
    questions: list[AuditionQuestion]
    callback_when: str | None = None
    callback_note: str | None = None
    cast_posted_at: str | None = None
    roles: list[AuditionRole]
    days: list[AuditionDay]
    slots: list[SlotView]
    people: list[AuditionerView]


# ---- Loading --------------------------------------------------------------------------------------


def _new_setup(show: Show) -> AuditionSetup:
    at = now_iso()
    return AuditionSetup(
        show_id=show.show_id,
        theater_id=show.theater_id,
        link_token=new_token(),
        created_at=at,
        updated_at=at,
        expires_at=_expires(show),
    )


def _setup(ctx: Ctx, show: Show, setup: AuditionSetup | None) -> AuditionSetup:
    """The show's setup, made (closed, with a fresh link) the first time anyone looks."""
    if setup:
        return setup
    setup = _new_setup(show)
    _db(ctx).put_setup(setup)
    return setup


def _roles(ctx: Ctx, show_id: str) -> tuple[list[AuditionRole], list[Character]]:
    characters = ctx.store.load_show(show_id).characters
    cast_ids = {u for c in characters for u in c.cast_user_ids}
    names: dict[str, str] = {}
    for uid in cast_ids:
        user = ctx.store.get_user(uid)
        if user:
            names[uid] = user.name or user.email
    roles = [
        AuditionRole(
            char_id=c.char_id,
            name=c.name,
            ensemble=c.ensemble,
            cast_names=[names[u] for u in c.cast_user_ids if u in names],
        )
        for c in characters
    ]
    return roles, characters


def _days(show: Show) -> list[AuditionDay]:
    today = clock.today().isoformat()
    return [
        AuditionDay(date=d.date, kind=d.kind, start=d.start, end=d.end)
        for d in show_days(show)
        if d.date >= today
    ]


def _slot_views(slots: list[AuditionSlot], people: list[Auditioner]) -> list[SlotView]:
    taken: dict[str, int] = {}
    for p in people:
        if p.slot_id and p.status == "signed_up":
            taken[p.slot_id] = taken.get(p.slot_id, 0) + 1
    return [
        SlotView(
            slot_id=s.slot_id,
            date=s.date,
            start=s.start,
            capacity=s.capacity,
            location=s.location,
            taken=taken.get(s.slot_id, 0),
        )
        for s in slots
    ]


def _public(
    ctx: Ctx, show: Show, setup: AuditionSetup, slots: list[AuditionSlot], people: list[Auditioner]
) -> PublicAudition:
    theater = ctx.store.get_theater(show.theater_id)
    roles, _ = _roles(ctx, show.show_id)
    today = clock.today().isoformat()
    return PublicAudition(
        show_name=show.name,
        theater_name=theater.name if theater else "",
        open=setup.open,
        intro=setup.intro,
        location=setup.location,
        venue=show.venue,
        # Auditioners see the parts, not who's already cast in them.
        roles=[r.model_copy(update={"cast_names": []}) for r in roles],
        days=_days(show),
        no_conflicts_from=show.tech_start or show.opening_date,
        slots=[s for s in _slot_views(slots, people) if s.date >= today],
        questions=setup.questions,
    )


# ---- The public form ------------------------------------------------------------------------------


Answer = Annotated[str, text(2000)]


class SignupBody(Model):
    name: Annotated[str, text(100)]
    email: EmailField
    phone: optional_text(40) = None  # type: ignore[valid-type]
    minor: bool = False
    age: int | None = Field(default=None, ge=3, le=120)
    guardian_name: optional_text(100) = None  # type: ignore[valid-type]
    guardian_phone: optional_text(40) = None  # type: ignore[valid-type]
    guardian_email: EmailField | None = None
    char_ids: list[str] = Field(default=[], max_length=50)
    any_role: bool = False
    conflict_dates: list[IsoDate] = Field(default=[], max_length=200)
    conflict_note: optional_text(1000) = None  # type: ignore[valid-type]
    answers: dict[str, list[Answer]] = Field(default={}, max_length=50)
    slot_id: str | None = None
    # Left blank by people; bots that fill every field get a polite "thanks" and nothing is saved.
    website: str | None = None

    @model_validator(mode="after")
    def _guardian(self) -> "SignupBody":
        if self.minor and not (self.guardian_name and (self.guardian_phone or self.guardian_email)):
            raise ValueError("For anyone under 18, add a parent or guardian's name and phone or email")
        return self


def _clean(
    body: SignupBody, setup: AuditionSetup, characters: list[Character], show: Show
) -> dict[str, object]:
    """Checks the form against this show and returns the fields to store."""
    known = {c.char_id for c in characters}
    if any(c not in known for c in body.char_ids):
        raise Invalid("One of those parts isn't in this show")
    if not body.char_ids and not body.any_role and characters:
        raise Invalid("Pick at least one part, or say you'd take any part")
    days = {d.date for d in show_days(show)}
    answers: dict[str, list[str]] = {}
    for q in setup.questions:
        given = [a for a in body.answers.get(q.question_id, []) if a.strip()]
        if q.kind in ("one", "yesno", "short", "paragraph"):
            given = given[:1]
        if q.kind in ("one", "many") and any(a not in q.options for a in given):
            raise Invalid(f"Pick from the choices for “{q.label}”")
        if q.kind == "yesno" and any(a not in ("Yes", "No") for a in given):
            raise Invalid(f"Answer yes or no for “{q.label}”")
        if q.kind == "short" and given and len(given[0]) > 200:
            raise Invalid(f"Keep “{q.label}” under 200 characters")
        if q.required and not given:
            raise Invalid(f"Please answer “{q.label}”")
        if given:
            answers[q.question_id] = given
    return {
        "name": body.name,
        "email": body.email,
        "phone": body.phone,
        "minor": body.minor,
        "age": body.age if body.minor else None,
        "guardian_name": body.guardian_name if body.minor else None,
        "guardian_phone": body.guardian_phone if body.minor else None,
        "guardian_email": body.guardian_email if body.minor else None,
        "char_ids": list(dict.fromkeys(body.char_ids)),
        "any_role": body.any_role,
        "conflict_dates": sorted({d for d in body.conflict_dates if d in days}),
        "conflict_note": body.conflict_note,
        "answers": answers,
    }


def _check_slot(
    slot_id: str | None, slots: list[AuditionSlot], people: list[Auditioner], me: str | None
) -> AuditionSlot | None:
    if not slot_id:
        if slots:
            raise Invalid("Pick an audition time")
        return None
    slot = next((s for s in slots if s.slot_id == slot_id), None)
    if not slot:
        raise Invalid("That audition time isn't available any more")
    taken = sum(1 for p in people if p.slot_id == slot_id and p.status == "signed_up" and p.person_id != me)
    if taken >= slot.capacity:
        raise Conflict("That time just filled up. Please pick another.")
    return slot


def _by_link(ctx: Ctx, token: str) -> tuple[Show, AuditionSetup, list[AuditionSlot], list[Auditioner]]:
    show_id = _db(ctx).show_for_link(token)
    show = ctx.store.get_show(show_id) if show_id else None
    # A company that switched auditions off has closed its sign-up form too.
    if not show or not features.show_on(ctx, show, FEATURE):
        raise NotFound("This audition link isn't working. Ask the theater for a new one.")
    setup, slots, people, _ = _db(ctx).load(show.show_id)
    if not setup or setup.link_token != token:
        raise NotFound("This audition link isn't working. Ask the theater for a new one.")
    return show, setup, slots, people


def public_audition(ctx: Ctx, token: str) -> PublicAudition:
    show, setup, slots, people = _by_link(ctx, token)
    return _public(ctx, show, setup, slots, people)


def sign_up(ctx: Ctx, token: str, body: SignupBody) -> SignedUp:
    show, setup, slots, people = _by_link(ctx, token)
    if body.website:
        return SignedUp(name=body.name, email=body.email)
    if not setup.open or show.status == "archived":
        raise Conflict("Sign-ups for these auditions are closed")
    if len(people) >= MAX_PEOPLE:
        raise Conflict("Sign-ups for these auditions are full")
    if any(
        p.email == body.email and p.name.lower() == body.name.lower() and p.status == "signed_up"
        for p in people
    ):
        raise Conflict("You're already signed up. Use the link in your confirmation email to change it.")
    _, characters = _roles(ctx, show.show_id)
    fields = _clean(body, setup, characters, show)
    slot = _check_slot(body.slot_id, [s for s in slots if s.date >= clock.today().isoformat()], people, None)
    edit_token = new_token()
    at = now_iso()
    person = Auditioner.model_validate(
        {
            **fields,
            "person_id": new_id(),
            "show_id": show.show_id,
            "slot_id": slot.slot_id if slot else None,
            "edit_hash": sha256(edit_token),
            "created_at": at,
            "updated_at": at,
            "expires_at": _expires(show),
        }
    )
    _db(ctx).put_person(person, new=True)
    _send_confirmation(ctx, show, setup, person, slot, edit_token)
    views = _slot_views(slots, [*people, person])
    return SignedUp(
        name=person.name,
        email=person.email,
        slot=next((v for v in views if slot and v.slot_id == slot.slot_id), None),
    )


def _by_edit(
    ctx: Ctx, edit_token: str
) -> tuple[Show, AuditionSetup, list[AuditionSlot], list[Auditioner], Auditioner]:
    found = _db(ctx).person_for_edit(sha256(edit_token))
    show = ctx.store.get_show(found.show_id) if found else None
    if not found or not show or not features.show_on(ctx, show, FEATURE):
        raise NotFound("This link isn't working any more")
    setup, slots, people, _ = _db(ctx).load(show.show_id)
    if not setup:
        raise NotFound("This link isn't working any more")
    return show, setup, slots, people, found


def _my_signup(p: Auditioner) -> MySignup:
    return MySignup.model_validate(p.model_dump())


def my_signup(ctx: Ctx, edit_token: str) -> SignupPage:
    show, setup, slots, people, me = _by_edit(ctx, edit_token)
    return SignupPage(audition=_public(ctx, show, setup, slots, people), signup=_my_signup(me))


def update_signup(ctx: Ctx, edit_token: str, body: SignupBody) -> SignupPage:
    show, setup, slots, people, me = _by_edit(ctx, edit_token)
    if show.status == "archived" or setup.cast_posted_at:
        raise Conflict("Auditions for this show are over, so sign-ups can't be changed")
    _, characters = _roles(ctx, show.show_id)
    fields = _clean(body, setup, characters, show)
    slot_id = me.slot_id
    if body.slot_id != me.slot_id or me.status == "cancelled":
        today = clock.today().isoformat()
        slot = _check_slot(body.slot_id, [s for s in slots if s.date >= today], people, me.person_id)
        slot_id = slot.slot_id if slot else None
    me = me.model_copy(update={**fields, "slot_id": slot_id, "status": "signed_up", "updated_at": now_iso()})
    _db(ctx).put_person(me)
    people = [me if p.person_id == me.person_id else p for p in people]
    return SignupPage(audition=_public(ctx, show, setup, slots, people), signup=_my_signup(me))


def cancel_signup(ctx: Ctx, edit_token: str) -> SignupPage:
    show, setup, slots, people, me = _by_edit(ctx, edit_token)
    me = me.model_copy(update={"status": "cancelled", "updated_at": now_iso()})
    _db(ctx).put_person(me)
    people = [me if p.person_id == me.person_id else p for p in people]
    return SignupPage(audition=_public(ctx, show, setup, slots, people), signup=_my_signup(me))


# ---- Staff: the board -----------------------------------------------------------------------------


def _board(ctx: Ctx, user: User, show: Show) -> AuditionBoard:
    setup, slots, people, notes = _db(ctx).load(show.show_id)
    setup = _setup(ctx, show, setup)
    roles, _ = _roles(ctx, show.show_id)
    authors: dict[str, str] = {}
    for uid in {n.user_id for n in notes}:
        author = ctx.store.get_user(uid)
        authors[uid] = (author.name or author.email) if author else "Staff"
    views: list[AuditionerView] = []
    for p in people:
        mine = [n for n in notes if n.person_id == p.person_id]
        rated = [n.stars for n in mine if n.stars]
        views.append(
            AuditionerView.model_validate(
                {
                    **p.model_dump(),
                    "cancelled": p.status == "cancelled",
                    "notes": [
                        StaffNote(
                            user_id=n.user_id,
                            name=authors.get(n.user_id, "Staff"),
                            text=n.text,
                            stars=n.stars,
                            mine=n.user_id == user.user_id,
                            updated_at=n.updated_at,
                        )
                        for n in sorted(mine, key=lambda n: n.updated_at)
                    ],
                    "stars": round(sum(rated) / len(rated), 1) if rated else 0,
                }
            )
        )
    return AuditionBoard(
        show_id=show.show_id,
        open=setup.open,
        link=ctx.link(f"/audition/{setup.link_token}"),
        intro=setup.intro,
        location=setup.location,
        questions=setup.questions,
        callback_when=setup.callback_when,
        callback_note=setup.callback_note,
        cast_posted_at=setup.cast_posted_at,
        roles=roles,
        days=_days(show),
        slots=_slot_views(slots, people),
        people=views,
    )


def get_board(ctx: Ctx, user: User, show_id: str) -> AuditionBoard:
    show = readable_show(ctx, show_id, user, ACTION).show
    return _board(ctx, user, show)


class QuestionBody(Model):
    # Leave out for a new question.
    question_id: str | None = None
    label: Annotated[str, text(200)]
    kind: AuditionQuestionKind
    help: optional_text(300) = None  # type: ignore[valid-type]
    required: bool = False
    options: list[Annotated[str, text(100)]] = Field(default=[], max_length=30)


class SetupBody(Model):
    open: bool | None = None
    intro: optional_text(2000) = None  # type: ignore[valid-type]
    location: optional_text(200) = None  # type: ignore[valid-type]
    # The whole list, in order, when sent.
    questions: list[QuestionBody] | None = Field(default=None, max_length=40)
    callback_when: optional_text(300) = None  # type: ignore[valid-type]
    callback_note: optional_text(2000) = None  # type: ignore[valid-type]


def update_setup(ctx: Ctx, user: User, show_id: str, body: SetupBody) -> AuditionBoard:
    show = editable_show(ctx, show_id, user, ACTION).show
    setup = _setup(ctx, show, _db(ctx).get_setup(show_id))
    changes: dict[str, object] = {"updated_at": now_iso(), "expires_at": _expires(show)}
    for name in ("open", "intro", "location", "callback_when", "callback_note"):
        if name in body.model_fields_set:
            changes[name] = getattr(body, name)
    if body.questions is not None:
        questions: list[AuditionQuestion] = []
        for q in body.questions:
            options = list(dict.fromkeys(q.options)) if q.kind in ("one", "many") else []
            if q.kind in ("one", "many") and len(options) < 2:
                raise Invalid(f"Give “{q.label}” at least two choices")
            questions.append(
                AuditionQuestion(
                    question_id=q.question_id or new_id(),
                    label=q.label,
                    kind=q.kind,
                    help=q.help,
                    required=q.required,
                    options=options,
                )
            )
        changes["questions"] = questions
    _db(ctx).put_setup(setup.model_copy(update=changes))
    return _board(ctx, user, show)


def new_link(ctx: Ctx, user: User, show_id: str) -> AuditionBoard:
    """A fresh public link; the old one stops working."""
    show = editable_show(ctx, show_id, user, ACTION).show
    setup = _setup(ctx, show, _db(ctx).get_setup(show_id))
    _db(ctx).put_setup(
        setup.model_copy(update={"link_token": new_token(), "updated_at": now_iso()}),
        old_token=setup.link_token,
    )
    return _board(ctx, user, show)


class AddSlotsBody(Model):
    date: IsoDate
    start: Time
    # Several slots in a row: this many, this many minutes apart.
    count: int = Field(default=1, ge=1, le=60)
    every_minutes: int = Field(default=30, ge=5, le=240)
    capacity: int = Field(default=1, ge=1, le=100)
    location: optional_text(200) = None  # type: ignore[valid-type]


def add_slots(ctx: Ctx, user: User, show_id: str, body: AddSlotsBody) -> AuditionBoard:
    show = editable_show(ctx, show_id, user, ACTION).show
    setup, slots, _, _ = _db(ctx).load(show_id)
    _setup(ctx, show, setup)
    if len(slots) + body.count > MAX_SLOTS:
        raise Invalid(f"A show can have up to {MAX_SLOTS} audition times")
    start = datetime.combine(date.fromisoformat(body.date), time.fromisoformat(body.start))
    made: list[AuditionSlot] = []
    for i in range(body.count):
        at = start + timedelta(minutes=body.every_minutes * i)
        if at.date() != start.date():
            break
        made.append(
            AuditionSlot(
                slot_id=new_id(),
                show_id=show_id,
                date=body.date,
                start=at.strftime("%H:%M"),
                capacity=body.capacity,
                location=body.location,
                expires_at=_expires(show),
            )
        )
    _db(ctx).put_slots(made)
    return _board(ctx, user, show)


def delete_slot(ctx: Ctx, user: User, show_id: str, slot_id: str) -> AuditionBoard:
    show = editable_show(ctx, show_id, user, ACTION).show
    _, _, people, _ = _db(ctx).load(show_id)
    if any(p.slot_id == slot_id and p.status == "signed_up" for p in people):
        raise Conflict("Someone is signed up for that time. Move them to another time first.")
    _db(ctx).delete_slot(show_id, slot_id)
    return _board(ctx, user, show)


def add_walk_in(ctx: Ctx, user: User, show_id: str, body: SignupBody) -> AuditionerView:
    """Someone who turned up without signing up, entered at the door. They're checked in straight away."""
    show = editable_show(ctx, show_id, user, ACTION).show
    setup, slots, people, _ = _db(ctx).load(show_id)
    setup = _setup(ctx, show, setup)
    if len(people) >= MAX_PEOPLE:
        raise Conflict("This show has as many auditioners as it can hold")
    _, characters = _roles(ctx, show_id)
    # Staff can skip the director's questions at the door.
    fields = _clean(body, setup.model_copy(update={"questions": []}), characters, show)
    slot = next((s for s in slots if s.slot_id == body.slot_id), None)
    at = now_iso()
    person = Auditioner.model_validate(
        {
            **fields,
            "person_id": new_id(),
            "show_id": show_id,
            "slot_id": slot.slot_id if slot else None,
            "walk_in": True,
            "checked_in_at": at,
            "edit_hash": sha256(new_token()),
            "created_at": at,
            "updated_at": at,
            "expires_at": _expires(show),
        }
    )
    _db(ctx).put_person(person, new=True)
    return _person_view(ctx, user, show, person.person_id)


def _person_view(ctx: Ctx, user: User, show: Show, person_id: str) -> AuditionerView:
    found = next((p for p in _board(ctx, user, show).people if p.person_id == person_id), None)
    if not found:
        raise NotFound("Auditioner not found")
    return found


def _person(ctx: Ctx, show_id: str, person_id: str) -> Auditioner:
    person = _db(ctx).get_person(show_id, person_id)
    if not person:
        raise NotFound("Auditioner not found")
    return person


class UpdatePersonBody(Model):
    checked_in: bool | None = None
    seen: bool | None = None
    callback: bool | None = None
    callback_char_ids: list[str] | None = Field(default=None, max_length=50)
    cast_char_ids: list[str] | None = Field(default=None, max_length=20)
    # Move them to another time ("" for no time).
    slot_id: str | None = None


def update_person(
    ctx: Ctx, user: User, show_id: str, person_id: str, body: UpdatePersonBody
) -> AuditionerView:
    show = editable_show(ctx, show_id, user, ACTION).show
    person = _person(ctx, show_id, person_id)
    changes: dict[str, object] = {"updated_at": now_iso()}
    if body.checked_in is not None:
        changes["checked_in_at"] = (person.checked_in_at or now_iso()) if body.checked_in else None
    if body.seen is not None:
        changes["seen"] = body.seen
    if body.callback is not None:
        changes["callback"] = body.callback
    known = {c.char_id for c in ctx.store.load_show(show_id).characters}
    for name in ("callback_char_ids", "cast_char_ids"):
        ids = getattr(body, name)
        if ids is not None:
            if any(c not in known for c in ids):
                raise Invalid("One of those parts isn't in this show")
            changes[name] = list(dict.fromkeys(ids))
    if body.cast_char_ids and person.status == "cancelled":
        raise Conflict(f"{person.name} cancelled their audition")
    if body.cast_char_ids is not None and person.invited_user_id:
        raise Conflict(f"{person.name} is already in the show. Change their part on the Breakdown page.")
    if "slot_id" in body.model_fields_set:
        _, slots, people, _ = _db(ctx).load(show_id)
        if body.slot_id and not any(s.slot_id == body.slot_id for s in slots):
            raise NotFound("That audition time is gone")
        changes["slot_id"] = body.slot_id or None
    _db(ctx).put_person(person.model_copy(update=changes))
    return _person_view(ctx, user, show, person_id)


def delete_person(ctx: Ctx, user: User, show_id: str, person_id: str) -> None:
    editable_show(ctx, show_id, user, ACTION)
    person = _person(ctx, show_id, person_id)
    _, _, _, notes = _db(ctx).load(show_id)
    _db(ctx).delete_person(person, [n for n in notes if n.person_id == person_id])


class NoteBody(Model):
    text: optional_text(2000) = None  # type: ignore[valid-type]
    stars: int = Field(default=0, ge=0, le=3)


def put_note(ctx: Ctx, user: User, show_id: str, person_id: str, body: NoteBody) -> AuditionerView:
    """The caller's own note and rating. Each staff member has one per auditioner."""
    show = editable_show(ctx, show_id, user, ACTION).show
    _person(ctx, show_id, person_id)
    _db(ctx).put_note(
        AuditionNote(
            show_id=show_id,
            person_id=person_id,
            user_id=user.user_id,
            text=body.text,
            stars=body.stars,
            updated_at=now_iso(),
            expires_at=_expires(show),
        )
    )
    return _person_view(ctx, user, show, person_id)


# ---- Callbacks and the cast list ------------------------------------------------------------------


class Sent(Model):
    sent: int
    # Names of people who couldn't be emailed or invited, with why.
    skipped: list[str] = []


def send_callbacks(ctx: Ctx, user: User, show_id: str) -> Sent:
    """Emails everyone on the callback list who hasn't been told yet."""
    show = editable_show(ctx, show_id, user, ACTION).show
    setup, _, people, _ = _db(ctx).load(show_id)
    setup = _setup(ctx, show, setup)
    if not setup.callback_when:
        raise Invalid("Say when and where callbacks are first")
    names = {c.char_id: c.name for c in ctx.store.load_show(show_id).characters}
    sent = 0
    for p in people:
        if not p.callback or p.callback_sent_at or p.status == "cancelled":
            continue
        parts = [names[c] for c in (p.callback_char_ids or p.char_ids) if c in names]
        for to in _recipients(p):
            ctx.mailer.send(_callback_email(to, show, setup, p, parts))
        _db(ctx).put_person(p.model_copy(update={"callback_sent_at": now_iso()}))
        sent += 1
    return Sent(sent=sent)


class PostCastBody(Model):
    # Also email everyone not cast a short "thanks for auditioning".
    thank_others: bool = False


def post_cast_list(ctx: Ctx, user: User, show_id: str, body: PostCastBody) -> Sent:
    """The one step from auditions to a cast: invites everyone cast to the show in their parts."""
    from places_please.services.shows import CreateInviteBody, create_invite

    show = editable_show(ctx, show_id, user, ACTION).show
    setup, _, people, _ = _db(ctx).load(show_id)
    setup = _setup(ctx, show, setup)
    to_cast = [p for p in people if p.cast_char_ids and not p.invited_user_id and p.status == "signed_up"]
    if not to_cast and not body.thank_others:
        raise Invalid("Cast someone first")
    sent = 0
    skipped: list[str] = []
    for p in to_cast:
        try:
            invited = create_invite(
                ctx,
                user,
                show_id,
                CreateInviteBody(email=p.email, name=p.name, role="cast", character_ids=p.cast_char_ids),
            )
            user_id = invited.user_id
        except Conflict:
            # Already in the show (say, from an earlier production): just put them in their parts.
            from places_please.services.base import user_for_email
            from places_please.services.breakdown import cast_in

            user_id = user_for_email(ctx, p.email).user_id
            cast_in(ctx, show_id, user_id, p.cast_char_ids)
            skipped.append(f"{p.name} was already in the show, so they were cast without a new invite")
        _carry_conflicts(ctx, user_id, p)
        _db(ctx).put_person(p.model_copy(update={"invited_user_id": user_id, "updated_at": now_iso()}))
        sent += 1
    if body.thank_others:
        for p in people:
            if p.cast_char_ids or p.invited_user_id or p.thanked_at or p.status == "cancelled":
                continue
            for to in _recipients(p):
                ctx.mailer.send(_thanks_email(to, show, p))
            _db(ctx).put_person(p.model_copy(update={"thanked_at": now_iso()}))
    _db(ctx).put_setup(setup.model_copy(update={"cast_posted_at": now_iso(), "open": False}))
    return Sent(sent=sent, skipped=skipped)


def _carry_conflicts(ctx: Ctx, user_id: str, p: Auditioner) -> None:
    """The nights they said they can't make become "can't come" in their own conflicts, unless they
    already said something about that date."""
    if not p.conflict_dates:
        return
    _, existing = ctx.store.get_conflicts(user_id)
    have = {c.date for c in existing}
    for day in p.conflict_dates:
        if day in have:
            continue
        ctx.store.put_date_conflict(
            DateConflict(
                user_id=user_id,
                date=day,
                level="hard",
                note=p.conflict_note[:200] if p.conflict_note else "From your audition form",
                updated_at=now_iso(),
            )
        )


# ---- Emails ---------------------------------------------------------------------------------------


def _plain(heading: str, body_html: str) -> str:
    """The app's email look, without a button."""
    return (
        '<!doctype html><html><body style="margin:0;background:#FAF7F2">'
        "<div style=\"font-family:'IBM Plex Sans',system-ui,sans-serif;max-width:480px;margin:0 auto;"
        'padding:28px 20px;color:#1E1A16">'
        f'<h2 style="margin:0 0 12px;font-family:Georgia,serif;font-size:24px">{escape(heading)}</h2>'
        f'<p style="line-height:1.5;margin:0 0 20px">{body_html}</p></div></body></html>'
    )


def _recipients(p: Auditioner) -> list[str]:
    """The auditioner, and for a minor their guardian too when that's a different address."""
    out = [p.email]
    if p.minor and p.guardian_email and p.guardian_email != p.email:
        out.append(p.guardian_email)
    return out


def _send_confirmation(
    ctx: Ctx, show: Show, setup: AuditionSetup, p: Auditioner, slot: AuditionSlot | None, edit_token: str
) -> None:
    url = ctx.link(f"/audition/edit/{edit_token}")
    when = f"{_pretty_date(slot.date)} at {_pretty_time(slot.start)}" if slot else None
    where = (slot.location if slot else None) or setup.location or show.venue
    lines = [f"You're signed up to audition for {show.name}."]
    if when:
        lines.append(f"Your time: {when}" + (f", {where}" if where else ""))
    lines.append("Use the button to change your time or details, or to cancel.")
    for to in _recipients(p):
        ctx.mailer.send(
            Email(
                to=to,
                subject=f"Auditions for {show.name}" + (f": {when}" if when else ""),
                text="\n\n".join([*lines, url]),
                html=_layout(
                    f"See you at auditions, {p.name.split()[0]}",
                    "<br>".join(escape(line) for line in lines),
                    "Change or cancel",
                    url,
                ),
            )
        )


def _callback_email(to: str, show: Show, setup: AuditionSetup, p: Auditioner, parts: list[str]) -> Email:
    lines = [f"You have a callback for {show.name}!", f"When and where: {setup.callback_when}"]
    if parts:
        lines.append("You'll read for: " + ", ".join(parts))
    if setup.callback_note:
        lines.append(setup.callback_note)
    html = _plain(f"Callback for {show.name}", "<br><br>".join(escape(line) for line in lines))
    return Email(to=to, subject=f"Callback: {show.name}", text="\n\n".join(lines), html=html)


def _thanks_email(to: str, show: Show, p: Auditioner) -> Email:
    line = (
        f"Thank you for auditioning for {show.name}. We weren't able to offer you a part this time, but we "
        "loved seeing you and hope you'll audition again."
    )
    html = _plain(f"Thank you, {p.name.split()[0]}", escape(line))
    return Email(to=to, subject=f"{show.name}: thank you for auditioning", text=line, html=html)


# This feature's per-company switch (see services/features.py).
FEATURE = features.register(
    features.Toggle(
        name="auditions",
        label="Auditions",
        hint="Audition sign-up form, time slots, callbacks and casting.",
        default=True,
        order=10,
    )
)
