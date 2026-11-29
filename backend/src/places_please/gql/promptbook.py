"""GraphQL for the prompt book (cue sheet)."""

import strawberry

from places_please.gql import GInfo, build
from places_please.services import promptbook as service

# Refused while the company has this switched off (see services/features.py).
FEATURE = "prompt_book"


@strawberry.type
class PromptBookCue:
    cue_id: strawberry.ID
    dept: str
    number: str
    page: str | None
    scene_id: str | None
    line: str | None
    action: str | None
    note: str | None


@strawberry.type
class Query:
    @strawberry.field(
        description="The show's prompt book: every cue in script order with its page, the line it's called "
        "on and what happens. Staff and crew only"
    )
    def prompt_book(self, info: GInfo, show_id: strawberry.ID) -> list[PromptBookCue]:
        c = info.context
        book = service.get_prompt_book(c.ctx, c.principal.user, c.show_id(show_id))
        return [build(PromptBookCue, cue) for cue in book.cues]
