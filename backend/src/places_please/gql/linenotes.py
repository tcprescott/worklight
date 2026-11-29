"""GraphQL for line notes."""

import strawberry

from places_please.gql import GInfo, build
from places_please.services import linenotes as linenotes_service

# Refused while the company has this switched off (see services/features.py).
FEATURE = "line_notes"


@strawberry.type
class LineNote:
    note_id: strawberry.ID
    actor_id: strawberry.ID
    actor_name: str | None
    char_name: str | None
    kind: str
    kind_label: str
    page: str | None
    scene_label: str | None
    script_text: str | None
    said_text: str | None
    comment: str | None


@strawberry.type
class LineNoteSet:
    set_id: strawberry.ID
    date: str
    title: str
    taken_by_name: str | None
    released_at: str | None
    note_count: int
    actor_count: int


@strawberry.type
class Query:
    @strawberry.field(description="The show's line note sets, newest first, and whether each is released")
    def line_note_sets(self, info: GInfo, show_id: strawberry.ID) -> list[LineNoteSet]:
        c = info.context
        home = linenotes_service.get_home(c.ctx, c.principal.user, c.show_id(show_id))
        return [build(LineNoteSet, s) for s in home.sets]

    @strawberry.field(description="One run's line notes in page order")
    def line_notes(self, info: GInfo, show_id: strawberry.ID, set_id: strawberry.ID) -> list[LineNote]:
        c = info.context
        detail = linenotes_service.get_set(c.ctx, c.principal.user, c.show_id(show_id), str(set_id))
        return [build(LineNote, n) for n in detail.notes]
