"""GraphQL for blocking (read-only)."""

import strawberry

from places_please.gql import GInfo, build
from places_please.services import blocking as blocking_service

# Refused while the company has this switched off (see services/features.py).
FEATURE = "blocking"


@strawberry.type
class StageMark:
    char_id: strawberry.ID
    x: float
    y: float


@strawberry.type
class BlockingBeat:
    beat_id: strawberry.ID
    scene_id: strawberry.ID
    order: int
    page: str | None
    cue: str | None
    text: str
    marks: list[StageMark]
    changed_at: str | None


@strawberry.type
class Query:
    @strawberry.field(description="One scene's blocking, beat by beat, in order")
    def blocking(self, info: GInfo, show_id: strawberry.ID, scene_id: strawberry.ID) -> list[BlockingBeat]:
        c = info.context
        scene = blocking_service.get_scene(c.ctx, c.principal.user, c.show_id(show_id), str(scene_id))
        return [build(BlockingBeat, b, marks=[build(StageMark, m) for m in b.marks]) for b in scene.beats]
