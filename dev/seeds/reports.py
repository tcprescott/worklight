"""Rehearsal reports: last rehearsal's report sent with department notes (one already done), and a draft
for the most recent rehearsal before today."""

from places_please.models import User
from places_please.services import departments, reports, shows
from places_please.services.base import Ctx
from places_please.services.schedule import content_of
from places_please.services.tech import local_now

ORDER = 40


def seed(ctx: Ctx, director: User, users: dict[str, User]) -> None:
    show = ctx.store.get_show("midsummer")
    assert show
    today, _ = local_now(show.timezone)
    part = ctx.store.load_show("midsummer")
    past = sorted(
        (
            c
            for c in part.calls
            if c.published
            and not c.published.cancelled
            and c.published.type in ("rehearsal", "run", "music", "choreography")
            and not (c.published.title or "").lower().startswith("costume")
            and content_of(c).date < today
        ),
        key=lambda c: (content_of(c).date, content_of(c).start),
    )
    if len(past) < 2:
        return
    priya = users["Priya Nair"]
    lin = users["Lin Park"]
    sam = users["Sam Whitfield"]
    # Sam (technical director) writes reports when Priya is out.
    shows.update_member(
        ctx, director, "midsummer", sam.user_id, shows.UpdateMemberBody(access={"reports": True})
    )

    first = reports.create_report(ctx, priya, "midsummer", reports.CreateReportBody(call_id=past[-2].call_id))
    reports.update_report(
        ctx,
        priya,
        "midsummer",
        first.report_id,
        reports.UpdateReportBody(
            start=first.start, general="Good, focused night. Fight in 3.1 needs a fight call before tech."
        ),
    )
    added = reports.add_notes(
        ctx,
        priya,
        "midsummer",
        first.report_id,
        reports.AddNotesBody.model_validate(
            {
                "notes": [
                    {"department": "props", "text": "Puck needs a rehearsal flower by Saturday."},
                    {"department": "props", "text": "Bottom's ass head is too heavy for the dance."},
                    {"department": "costumes", "text": "Titania's train caught on the bower platform."},
                    {"department": "lights", "text": "Director would like a special on the bower for 2.2."},
                    {
                        "department": "set",
                        "text": "Stage-left masking flat wobbles when the lovers run past.",
                    },
                ]
            }
        ),
    )
    reports.send_report(ctx, priya, "midsummer", first.report_id)
    train = next(n for n in added if n.department == "costumes")
    departments.update_note(ctx, lin, "midsummer", train.note_id, departments.UpdateNoteBody(status="done"))

    draft = reports.create_report(ctx, priya, "midsummer", reports.CreateReportBody(call_id=past[-1].call_id))
    reports.add_notes(
        ctx,
        priya,
        "midsummer",
        draft.report_id,
        reports.AddNotesBody.model_validate(
            {"notes": [{"department": "sound", "text": "Need a thunder cue for the storm in 2.1."}]}
        ),
    )
