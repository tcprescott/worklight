"""GraphQL for costumes and props."""

import strawberry

from places_please.gql import GInfo, build
from places_please.services import wardrobe as wardrobe_service

# Refused while the company has this switched off (see services/features.py).
FEATURE = "wardrobe"


@strawberry.type
class WardrobeItem:
    item_id: strawberry.ID
    kind: str = strawberry.field(description="costume or prop")
    name: str
    char_ids: list[strawberry.ID]
    scene_ids: list[strawberry.ID]
    status: str = strawberry.field(description="needed, pulled, building or ready")
    source: str | None = strawberry.field(description="stock, bought, built, rented, borrowed or actor")
    lender: str | None
    due_back: str | None
    returned_at: str | None
    cost_cents: int | None
    rental_fee_cents: int | None
    deposit_cents: int | None


@strawberry.type
class Query:
    @strawberry.field(description="The show's costumes and props, with status, source and costs")
    def costumes_and_props(self, info: GInfo, show_id: strawberry.ID) -> list[WardrobeItem]:
        c = info.context
        tracker = wardrobe_service.get_tracker(c.ctx, c.principal.user, c.show_id(show_id))
        return [build(WardrobeItem, i) for i in tracker.items]
