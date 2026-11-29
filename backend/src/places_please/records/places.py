"""Places call records.

SHOW#<showId>  PLACES#<date>   a performance night's curtain time and the calls sent
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from places_please.keys import Key
from places_please.models import Model

if TYPE_CHECKING:
    from places_please.store import DynamoStore

PLACES = "PLACES#"


def night_key(show_id: str, date: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"{PLACES}{date}"}


PlacesMark = Literal["half", "fifteen", "five", "places"]


class PlacesCallSent(Model):
    mark: PlacesMark
    sent_at: str
    sent_by: str
    # How many people it went to, and how many of them have a phone that got it.
    called: int = 0
    reached: int = 0


class PlacesNight(Model):
    """One performance night's curtain time, the calls stage management sent, and who they nudged."""

    SHOW_PREFIX = PLACES
    ENTITY = "placesNight"

    show_id: str
    date: str
    curtain: str | None = None
    calls: list[PlacesCallSent] = []
    # user id -> when stage management last sent them "We don't have you signed in".
    nudged: dict[str, str] = {}
    updated_at: str

    def db_key(self) -> Key:
        return night_key(self.show_id, self.date)


def list_nights(store: DynamoStore, show_id: str) -> list[PlacesNight]:
    return sorted(store.query(PlacesNight, f"SHOW#{show_id}", PLACES), key=lambda n: n.date)
