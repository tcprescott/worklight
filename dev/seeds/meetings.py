"""Production meetings: last week's, with its notes sent (one item already done), and one coming up."""

from datetime import date, timedelta

from places_please.ids import now_iso
from places_please.models import User
from places_please.services import departments, meetings
from places_please.services.base import Ctx
from places_please.services.schedule import content_of
from places_please.services.tech import local_now

# After reports, so its open notes carry into the meeting.
ORDER = 50


def _on_schedule(ctx: Ctx, call_id: str) -> None:
    """Puts the meeting's call on the published schedule without publishing anything else."""
    call = next(c for c in ctx.store.list_calls("midsummer") if c.call_id == call_id)
    ctx.store.put_call(
        call.model_copy(
            update={"published": content_of(call), "status": "published", "published_at": now_iso()}
        )
    )


def seed(ctx: Ctx, director: User, users: dict[str, User]) -> None:
    show = ctx.store.get_show("midsummer")
    assert show
    today, _ = local_now(show.timezone)
    priya = users["Priya Nair"]
    team = [m.user_id for m in ctx.store.list_members("midsummer") if m.role in ("staff", "crew")]
    day = date.fromisoformat(today)

    last = meetings.create_meeting(
        ctx,
        priya,
        "midsummer",
        meetings.CreateMeetingBody(
            date=(day - timedelta(days=6)).isoformat(),
            start="17:30",
            end="18:30",
            location="Green room",
            user_ids=team,
            topics=["Tech week schedule", "Program ad deadline"],
        ),
    )
    cid = last.meeting.call_id
    _on_schedule(ctx, cid)
    meetings.update_meeting(
        ctx,
        priya,
        "midsummer",
        cid,
        meetings.UpdateMeetingBody(
            minutes={
                "set": "Load-in confirmed for the Saturday before tech, 9 AM.",
                "costumes": "Fittings for the fairies are done; mechanicals next week.",
            }
        ),
    )
    added = meetings.add_items(
        ctx,
        priya,
        "midsummer",
        cid,
        meetings.AddMeetingItemsBody.model_validate(
            {
                "items": [
                    {"department": "set", "text": "Second coat on the bower platform."},
                    {"department": "costumes", "text": "Second fitting for Bottom's donkey head."},
                    {"department": "sound", "text": "Send the director the thunder options."},
                ]
            }
        ),
    )
    meetings.publish_notes(ctx, priya, "midsummer", cid)
    sound = next(n for n in added if n.department == "sound")
    departments.update_note(ctx, priya, "midsummer", sound.note_id, departments.UpdateNoteBody(status="done"))

    upcoming = meetings.create_meeting(
        ctx,
        priya,
        "midsummer",
        meetings.CreateMeetingBody(
            date=(day + timedelta(days=1)).isoformat(),
            start="17:30",
            end="18:30",
            location="Green room",
            user_ids=team,
            topics=["Tech week schedule"],
        ),
    )
    _on_schedule(ctx, upcoming.meeting.call_id)
