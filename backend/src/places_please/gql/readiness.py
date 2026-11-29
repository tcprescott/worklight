"""GraphQL for scene readiness and milestones."""

import strawberry

from places_please.gql import GInfo, build
from places_please.services import readiness as service

# Refused while the company has this switched off (see services/features.py).
FEATURE = "readiness"


@strawberry.type
class ReadinessItem:
    item_id: strawberry.ID
    label: str
    short: str


@strawberry.type
class ReadinessScene:
    scene_id: strawberry.ID
    number: str
    name: str
    done: list[str]
    not_needed: list[str]
    off_book_date: str | None


@strawberry.type
class ReadinessMilestone:
    milestone_id: strawberry.ID
    title: str
    date: str
    item_id: str | None
    covered_scene_ids: list[str]
    done_count: int
    state: str


@strawberry.type
class ReadinessBoard:
    items: list[ReadinessItem]
    scenes: list[ReadinessScene]
    milestones: list[ReadinessMilestone]


@strawberry.type
class Query:
    @strawberry.field(description="The show's scene readiness board: checklist items, scenes and milestones")
    def readiness(self, info: GInfo, show_id: strawberry.ID) -> ReadinessBoard:
        c = info.context
        board = service.get_board(c.ctx, c.principal.user, c.show_id(show_id))
        return ReadinessBoard(
            items=[build(ReadinessItem, i) for i in board.items],
            scenes=[build(ReadinessScene, s) for s in board.scenes],
            milestones=[build(ReadinessMilestone, m) for m in board.milestones],
        )
