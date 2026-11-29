"""Blocking for 2.2, with one change Maya hasn't seen and a suggestion from her waiting, plus her notebook."""

import time

from places_please.ids import now_iso
from places_please.models import User
from places_please.records.blocking import BlockingSeen, StageArrow, StageMark, StagePiece
from places_please.services import blocking, notebook
from places_please.services.base import Ctx

ORDER = 40


def seed(ctx: Ctx, director: User, users: dict[str, User]) -> None:
    part = ctx.store.load_show("midsummer")
    chars = {c.name: c.char_id for c in part.characters}
    scene = next(s.scene_id for s in part.scenes if s.number == "2.2")
    maya = users["Maya Chen"]
    bank = [StagePiece(label="bank", x=10, y=34, w=20, h=16)]

    def mark(name: str, x: float, y: float) -> StageMark:
        return StageMark(char_id=chars[name], x=x, y=y)

    def beat(text: str, page: str, cue: str, marks: list[StageMark], arrows: list[StageArrow]) -> str:
        made = blocking.create_beat(
            ctx,
            director,
            "midsummer",
            scene,
            blocking.CreateBeatBody(page=page, cue=cue, text=text, marks=marks, arrows=arrows, pieces=bank),
        )
        return made.beat_id

    enter = beat(
        "LYS & HER ENT USR, X DSC",
        "31",
        "Fair love, you faint with wandering in the wood",
        [mark("Lysander", 46, 62), mark("Hermia", 56, 64)],
        [StageArrow(char_id=chars["Hermia"], x1=84, y1=12, x2=56, y2=62)],
    )
    lie = beat(
        "HER X SR to bank. LYS X SL, lies",
        "31",
        "Lie further off, in human modesty",
        [mark("Hermia", 22, 46), mark("Lysander", 78, 54)],
        [StageArrow(char_id=chars["Hermia"], x1=54, y1=64, x2=24, y2=48)],
    )
    beat(
        "PUC ENT USC, circles LYS, X DS of him",
        "32",
        "Through the forest have I gone",
        [mark("Hermia", 22, 46), mark("Lysander", 78, 54), mark("Puck", 70, 76)],
        [StageArrow(char_id=chars["Puck"], x1=50, y1=8, x2=70, y2=72)],
    )
    beat(
        "DEM runs on SL, X off SR. HEL follows to C, stops",
        "33",
        "Stay, though thou kill me, sweet Demetrius",
        [mark("Hermia", 22, 46), mark("Lysander", 78, 54), mark("Helena", 50, 58)],
        [StageArrow(char_id=chars["Demetrius"], x1=96, y1=60, x2=4, y2=64)],
    )
    # Maya has looked since; then the director moved her to the other side, and now she sits.
    ctx.store.put(
        *[BlockingSeen(show_id="midsummer", scene_id=scene, user_id=maya.user_id, at=now_iso())]
    )
    time.sleep(0.01)
    blocking.update_beat(
        ctx,
        director,
        "midsummer",
        lie,
        blocking.UpdateBeatBody(
            text="HER X SR to bank, sits. LYS X SL, lies",
            marks=[mark("Hermia", 22, 46), mark("Lysander", 78, 54)],
        ),
    )

    blocking.add_my_note(
        ctx,
        maya,
        "midsummer",
        blocking.MyNoteBody(
            scene_id=scene,
            beat_id=lie,
            text="Sit on the second count of 'modesty', left hand on the bank edge.",
        ),
    )
    sent = blocking.add_my_note(
        ctx,
        maya,
        "midsummer",
        blocking.MyNoteBody(
            scene_id=scene, beat_id=enter, page="31", text="We pause at C before 'Be it so'."
        ),
    )
    blocking.send_my_note(ctx, maya, "midsummer", sent.note_id)

    for body in (
        notebook.PersonalNoteBody(
            date="2026-11-24",
            kind="line",
            page="32",
            script_text="Do not say so, Lysander; say not so.",
            said_text="Do not say so, Lysander.",
            comment="Keep missing the second 'say not so'",
        ),
        notebook.PersonalNoteBody(
            date="2026-11-24",
            kind="rehearsal",
            comment="Ask about the wake-up scream volume. Bring knee pads Thursday.",
        ),
    ):
        notebook.add_note(ctx, maya, "midsummer", body)
