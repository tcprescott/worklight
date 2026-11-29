"""Midsummer's prompt book: preshow through Act 2's arrival in the wood."""

from places_please.models import User
from places_please.services import promptbook
from places_please.services.base import Ctx

ORDER = 50

# (scene, dept, number, page, line, action, note)
CUES = [
    ("1.1", "sq", "A", "1", "House to half", "Preshow music out", None),
    ("1.1", "lx", "1", "1", "House to half", "House out, palace state, 5 count", None),
    ("1.1", "lx", "2", "3", "“Four days will quickly steep themselves”", "Warm the window special", None),
    ("1.1", "lx", "3", "7", "Helena's exit", "Fade to black, 3 count", None),
    ("1.1", "deck", "1", "7", "In the blackout", "Palace thrones off SL, workbench on SR", "Riley and Sam"),
    ("1.2", "lx", "4", "8", "Deck clear", "Workshop state", None),
    ("1.2", "sq", "B", "8", "Deck clear", "Village ambience under", None),
    ("1.2", "lx", "5", "11", "“Hold, or cut bow-strings”", "Snap to black", None),
    ("2.1", "fly", "1", "12", "In the blackout", "Palace border out, forest border in", "Rail: Sam"),
    ("2.1", "lx", "6", "12", "Fly 1 complete", "Wood state, 8 count", None),
    ("2.1", "sq", "C", "12", "Fly 1 complete", "Night forest bed", None),
    ("2.1", "spot", "1", "13", "Puck's entrance", "Pick up Puck DSL", None),
    ("2.1", "lx", "7", "15", "“Ill met by moonlight, proud Titania”", "Moon special up", None),
    ("2.1", "fly", "2", "15", "“Ill met by moonlight, proud Titania”", "Moon in to trim", None),
    ("2.1", "lx", "8", "20", "Titania's exit", "Fade to night, 8 count", None),
]


def seed(ctx: Ctx, director: User, users: dict[str, User]) -> None:
    show_id = "midsummer"
    scenes = {s.number: s.scene_id for s in ctx.store.load_show(show_id).scenes}
    for scene, dept, number, page, line, action, note in CUES:
        body = promptbook.CueBody.model_validate(
            {
                "dept": dept,
                "number": number,
                "page": page,
                "sceneId": scenes[scene],
                "line": line,
                "action": action,
                "note": note,
            }
        )
        promptbook.create_cue(ctx, director, show_id, body)
