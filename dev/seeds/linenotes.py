"""Line notes."""

from places_please.models import (
    User,
)
from places_please.services import linenotes, shows
from places_please.services.base import Ctx

ORDER = 30


def seed(ctx: Ctx, director: User, users: dict[str, User]) -> None:
    """Priya's released notes from a run of Act 1 (Maya has read hers), and Ana's draft from last night."""
    part = ctx.store.load_show("midsummer")
    chars = {c.name: c.char_id for c in part.characters}
    scenes = {s.number: s.scene_id for s in part.scenes}
    priya = users["Priya Nair"]
    ana = users["Ana Ruiz"]
    shows.update_member(ctx, director, "midsummer", ana.user_id, shows.UpdateMemberBody(access={"notes": True}))

    def note(char: str, kind: str, page: str, scene: str, **text: str) -> linenotes.NoteFields:
        return linenotes.NoteFields.model_validate(
            {"charId": chars[char], "kind": kind, "page": page, "sceneId": scenes[scene], **text}
        )

    first = linenotes.create_set(
        ctx, priya, "midsummer", linenotes.CreateSetBody(date="2026-11-20", title="Run of Act 1")
    )
    linenotes.add_notes(
        ctx,
        priya,
        "midsummer",
        first.set_id,
        linenotes.AddNotesBody(
            notes=[
                note(
                    "Hermia",
                    "paraphrase",
                    "6",
                    "1.1",
                    scriptText="I would my father looked but with my eyes.",
                    saidText="I wish my father looked but with my eyes.",
                ),
                note("Hermia", "dropped", "8", "1.1", scriptText="O hell! to choose love by another's eyes."),
                note(
                    "Bottom",
                    "added",
                    "14",
                    "1.2",
                    scriptText="Let me play the lion too.",
                    saidText="Oh, let me play the lion too.",
                ),
                note(
                    "Bottom",
                    "called",
                    "15",
                    "1.2",
                    scriptText="I will roar, that I will do any man's heart good to hear me.",
                ),
                note(
                    "Lysander", "jumped", "9", "1.1", comment="Came in on Hermia's line before she finished."
                ),
            ]
        ),
    )
    linenotes.release_set(ctx, director, "midsummer", first.set_id)
    linenotes.get_set(ctx, users["Maya Chen"], "midsummer", first.set_id)

    draft = linenotes.create_set(
        ctx, ana, "midsummer", linenotes.CreateSetBody(date="2026-11-25", title="Run of Acts 2 and 3")
    )
    linenotes.add_notes(
        ctx,
        ana,
        "midsummer",
        draft.set_id,
        linenotes.AddNotesBody(
            notes=[
                note(
                    "Puck",
                    "paraphrase",
                    "22",
                    "2.1",
                    scriptText="I'll put a girdle round about the earth",
                    saidText="I'll put a girdle round the earth",
                ),
                note("Oberon", "late", "20", "2.1", comment="Missed the stage left entrance."),
                note("Titania", "dropped", "21", "2.1", scriptText="These are the forgeries of jealousy"),
            ]
        ),
    )
