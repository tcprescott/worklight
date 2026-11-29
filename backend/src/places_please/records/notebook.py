"""Personal notebook records.

SHOW#<showId>  MYNOTE#<userId>#<noteId>   a person's own line or rehearsal note (private)
"""

from typing import Literal

from places_please.keys import Key
from places_please.models import Model

MYNOTE = "MYNOTE#"


def note_key(show_id: str, user_id: str, note_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"{MYNOTE}{user_id}#{note_id}"}


# A line the person keeps missing, or anything else from rehearsal they want to remember.
PersonalNoteKind = Literal["line", "rehearsal"]


class PersonalNote(Model):
    """A note a cast or crew member keeps for themselves. Nobody else ever sees it."""

    SHOW_PREFIX = MYNOTE
    ENTITY = "personalNote"

    note_id: str
    show_id: str
    user_id: str
    # The rehearsal it's from.
    date: str
    kind: PersonalNoteKind
    page: str | None = None
    scene_id: str | None = None
    script_text: str | None = None
    said_text: str | None = None
    comment: str | None = None
    created_at: str
    updated_at: str

    def db_key(self) -> Key:
        return note_key(self.show_id, self.user_id, self.note_id)
