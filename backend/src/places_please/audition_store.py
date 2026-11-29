"""Audition records, in their own partition per show (PK AUDITION#<showId>).

Auditioners aren't show members and have no account, so their details stay out of the show's partition
(which every show page loads). Every record carries expiresAt, so DynamoDB deletes them on its own a while
after the show closes.
"""

from typing import Any

from places_please.models import Auditioner, AuditionNote, AuditionSetup, AuditionSlot, Model
from places_please.store import _KEY_ATTRS, DynamoStore, _to_ddb

Key = dict[str, str]


def _pk(show_id: str) -> str:
    return f"AUDITION#{show_id}"


def setup_key(show_id: str) -> Key:
    return {"PK": _pk(show_id), "SK": "SETUP"}


def slot_key(show_id: str, slot_id: str) -> Key:
    return {"PK": _pk(show_id), "SK": f"SLOT#{slot_id}"}


def person_key(show_id: str, person_id: str) -> Key:
    return {"PK": _pk(show_id), "SK": f"PERSON#{person_id}"}


def note_key(show_id: str, person_id: str, user_id: str) -> Key:
    return {"PK": _pk(show_id), "SK": f"NOTE#{person_id}#{user_id}"}


def link_key(token: str) -> Key:
    """The public sign-up link, pointing at its show."""
    return {"PK": f"AUDLINK#{token}", "SK": "AUDLINK"}


def edit_key(edit_hash: str) -> Key:
    """An auditioner's change-or-cancel link (by its hash), pointing at their record."""
    return {"PK": f"AUDEDIT#{edit_hash}", "SK": "AUDEDIT"}


class AuditionStore:
    def __init__(self, store: DynamoStore) -> None:
        self.s = store

    def _put(self, key: Key, kind: str, record: Model) -> None:
        self.s._put_item(key, kind, record)

    def _pointer(self, key: Key, kind: str, data: dict[str, Any], expires_at: int | None) -> None:
        item = {**key, "entity": kind, **data}
        if expires_at:
            item["expiresAt"] = expires_at
        self.s.db.put_item(TableName=self.s.table, Item=_to_ddb(item))

    def _read(self, key: Key) -> dict[str, Any] | None:
        return self.s._get(key)

    # ---- the whole show -------------------------------------------------------------------------

    def load(
        self, show_id: str
    ) -> tuple[AuditionSetup | None, list[AuditionSlot], list[Auditioner], list[AuditionNote]]:
        setup: AuditionSetup | None = None
        slots: list[AuditionSlot] = []
        people: list[Auditioner] = []
        notes: list[AuditionNote] = []
        for item in self.s._query_raw(_pk(show_id), ""):
            sk = str(item["SK"])
            data = {k: v for k, v in item.items() if k not in _KEY_ATTRS}
            if sk == "SETUP":
                setup = AuditionSetup.model_validate(data)
            elif sk.startswith("SLOT#"):
                slots.append(AuditionSlot.model_validate(data))
            elif sk.startswith("PERSON#"):
                people.append(Auditioner.model_validate(data))
            elif sk.startswith("NOTE#"):
                notes.append(AuditionNote.model_validate(data))
        slots.sort(key=lambda s: (s.date, s.start))
        people.sort(key=lambda p: p.created_at)
        return setup, slots, people, notes

    # ---- setup and links ------------------------------------------------------------------------

    def get_setup(self, show_id: str) -> AuditionSetup | None:
        item = self._read(setup_key(show_id))
        return AuditionSetup.model_validate(item) if item else None

    def put_setup(self, setup: AuditionSetup, old_token: str | None = None) -> None:
        self._put(setup_key(setup.show_id), "auditionSetup", setup)
        if old_token and old_token != setup.link_token:
            self.s._delete(link_key(old_token))
        self._pointer(link_key(setup.link_token), "auditionLink", {"showId": setup.show_id}, setup.expires_at)

    def show_for_link(self, token: str) -> str | None:
        item = self._read(link_key(token))
        return str(item["showId"]) if item else None

    # ---- slots ----------------------------------------------------------------------------------

    def put_slots(self, slots: list[AuditionSlot]) -> None:
        self.s._batch_put([(slot_key(s.show_id, s.slot_id), "auditionSlot", s) for s in slots])

    def delete_slot(self, show_id: str, slot_id: str) -> None:
        self.s._delete(slot_key(show_id, slot_id))

    # ---- people ---------------------------------------------------------------------------------

    def get_person(self, show_id: str, person_id: str) -> Auditioner | None:
        item = self._read(person_key(show_id, person_id))
        return Auditioner.model_validate(item) if item else None

    def put_person(self, person: Auditioner, *, new: bool = False) -> None:
        self._put(person_key(person.show_id, person.person_id), "auditioner", person)
        if new:
            self._pointer(
                edit_key(person.edit_hash),
                "auditionEdit",
                {"showId": person.show_id, "personId": person.person_id},
                person.expires_at,
            )

    def person_for_edit(self, edit_hash: str) -> Auditioner | None:
        item = self._read(edit_key(edit_hash))
        if not item:
            return None
        return self.get_person(str(item["showId"]), str(item["personId"]))

    def delete_person(self, person: Auditioner, notes: list[AuditionNote]) -> None:
        self.s._batch_delete(
            [
                person_key(person.show_id, person.person_id),
                edit_key(person.edit_hash),
                *(note_key(n.show_id, n.person_id, n.user_id) for n in notes),
            ]
        )

    # ---- notes ----------------------------------------------------------------------------------

    def put_note(self, note: AuditionNote) -> None:
        self._put(note_key(note.show_id, note.person_id, note.user_id), "auditionNote", note)
