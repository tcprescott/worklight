"""Blocking records.

SHOW#<showId>  BEAT#<beatId>                one beat of blocking in a scene
SHOW#<showId>  BEATSEEN#<userId>#<sceneId>  when a person last opened a scene's blocking
SHOW#<showId>  MYBLOCK#<userId>#<noteId>    a person's own blocking note (private unless sent to staff)
"""

from typing import Annotated

from pydantic import Field

from places_please.keys import Key
from places_please.models import Model

BEAT = "BEAT#"
BEATSEEN = "BEATSEEN#"
MYBLOCK = "MYBLOCK#"


def beat_key(show_id: str, beat_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"{BEAT}{beat_id}"}


def seen_key(show_id: str, user_id: str, scene_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"{BEATSEEN}{user_id}#{scene_id}"}


def my_note_key(show_id: str, user_id: str, note_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"{MYBLOCK}{user_id}#{note_id}"}


# Positions on the stage diagram are percentages: x 0 = stage right edge ... 100 = stage left edge as the
# house sees it (left to right on screen), y 0 = upstage ... 100 = downstage, with the house below.
StageCoord = Annotated[float, Field(ge=0, le=100)]


class StageMark(Model):
    """Where one character stands at the end of a beat."""

    char_id: str
    x: StageCoord
    y: StageCoord


class StageArrow(Model):
    """A cross drawn on the diagram, usually from a character's last mark to the new one."""

    char_id: str | None = None
    x1: StageCoord
    y1: StageCoord
    x2: StageCoord
    y2: StageCoord


class StagePiece(Model):
    """A set piece or furniture on the diagram (a bench, a door), as a labelled box."""

    label: str = Field(min_length=1, max_length=30)
    x: StageCoord
    y: StageCoord
    w: StageCoord
    h: StageCoord


class BlockingBeat(Model):
    """One moment of movement in a scene: where in the script, the written blocking, and a stage picture.

    The whole company can read it. Only staff change it; a change keeps the text it replaced, so people
    who looked before see what moved."""

    SHOW_PREFIX = BEAT
    ENTITY = "blockingBeat"

    beat_id: str
    show_id: str
    scene_id: str
    order: int
    # Script page as printed, e.g. "31" or "31a".
    page: str | None = None
    # The line it happens on.
    cue: str | None = None
    # The blocking in stage shorthand, e.g. "HER X SL to bank, sits".
    text: str
    marks: list[StageMark] = []
    arrows: list[StageArrow] = []
    pieces: list[StagePiece] = []
    photo_ids: list[str] = []
    # Set when the text, cue or stage picture changes after the beat was first written.
    changed_at: str | None = None
    changed_by: str | None = None
    prev_text: str | None = None
    prev_cue: str | None = None
    created_by: str
    created_at: str
    updated_at: str

    def db_key(self) -> Key:
        return beat_key(self.show_id, self.beat_id)


class BlockingSeen(Model):
    """When a person last opened one scene's blocking, so changes since then can be flagged."""

    SHOW_PREFIX = BEATSEEN
    ENTITY = "blockingSeen"

    show_id: str
    scene_id: str
    user_id: str
    at: str

    def db_key(self) -> Key:
        return seen_key(self.show_id, self.user_id, self.scene_id)


class MyBlockingNote(Model):
    """A person's own blocking note on a scene (or one beat of it). Private until they send it to staff."""

    SHOW_PREFIX = MYBLOCK
    ENTITY = "myBlockingNote"

    note_id: str
    show_id: str
    user_id: str
    scene_id: str
    beat_id: str | None = None
    page: str | None = None
    text: str
    # Sent to stage management as a suggestion; staff then add it to the blocking or set it aside.
    sent_at: str | None = None
    handled_at: str | None = None
    handled_by: str | None = None
    # "added" or "dismissed".
    handled_as: str | None = None
    created_at: str
    updated_at: str

    def db_key(self) -> Key:
        return my_note_key(self.show_id, self.user_id, self.note_id)
