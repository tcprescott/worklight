"""GraphQL for the strike checklist."""

from typing import Any

import strawberry

from places_please.gql import GInfo, build
from places_please.services import strike as strike_service

# Refused while the company has this switched off (see services/features.py).
FEATURE = "strike"


@strawberry.type
class StrikeAssignee:
    user_id: strawberry.ID
    name: str | None


@strawberry.type
class StrikeTask:
    task_id: strawberry.ID
    area: str
    text: str
    note: str | None
    assignees: list[StrikeAssignee]
    done_at: str | None
    done_by_name: str | None


@strawberry.type
class Query:
    @strawberry.field(description="The show's strike checklist, area by area, with who has each task")
    def strike_checklist(self, info: GInfo, show_id: strawberry.ID) -> list[StrikeTask]:
        c = info.context
        checklist = strike_service.get_checklist(c.ctx, c.principal.user, c.show_id(show_id))
        return [
            build(StrikeTask, t, assignees=[build(StrikeAssignee, a) for a in t.assignees])
            for t in checklist.tasks
        ]


@strawberry.type
class Mutation:
    @strawberry.mutation(
        description="Changes a strike task: who it's assigned to (crew and staff only) and whether it's done"
    )
    def update_strike_task(
        self,
        info: GInfo,
        show_id: strawberry.ID,
        task_id: str,
        assignee_ids: list[strawberry.ID] | None = None,
        done: bool | None = None,
    ) -> bool:
        c = info.context
        c.principal.require_write()
        fields: dict[str, Any] = {}
        if assignee_ids is not None:
            fields["assigneeIds"] = [str(a) for a in assignee_ids]
        if done is not None:
            fields["done"] = done
        strike_service.update_task(
            c.ctx,
            c.principal.user,
            c.show_id(show_id),
            task_id,
            strike_service.UpdateTaskBody.model_validate(fields),
        )
        return True
