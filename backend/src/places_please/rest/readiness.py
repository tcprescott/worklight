from typing import Annotated

from fastapi import APIRouter, Depends, Response

from places_please.models import Milestone, User
from places_please.rest import UserDep
from places_please.services import readiness
from places_please.services.base import Ctx

# Refused while the company has this switched off (see services/features.py).
FEATURE = "readiness"

# Staff tooling for now; keep it off /api/v1 until someone asks for it there.
PUBLIC_API = False


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base)
    CurrentUser = Annotated[User, Depends(current_user)]

    # ---- the board ----

    @r.get(
        "/shows/{show_id}/readiness",
        response_model=readiness.ReadinessBoard,
        response_model_exclude_none=True,
    )
    def get_board(show_id: str, user: CurrentUser) -> readiness.ReadinessBoard:
        return readiness.get_board(ctx, user, show_id)

    @r.put(
        "/shows/{show_id}/readiness/checklist",
        response_model=readiness.ReadinessBoard,
        response_model_exclude_none=True,
    )
    def put_checklist(
        show_id: str, user: CurrentUser, body: readiness.PutChecklistBody
    ) -> readiness.ReadinessBoard:
        return readiness.put_checklist(ctx, user, show_id, body)

    @r.put(
        "/shows/{show_id}/readiness/scenes/{scene_id}/{item_id}",
        response_model=readiness.BoardScene,
        response_model_exclude_none=True,
    )
    def set_mark(
        show_id: str, scene_id: str, item_id: str, user: CurrentUser, body: readiness.ReadinessMarkBody
    ) -> readiness.BoardScene:
        return readiness.set_mark(ctx, user, show_id, scene_id, item_id, body)

    # ---- milestones ----

    @r.post("/shows/{show_id}/milestones", status_code=201, response_model=Milestone)
    def create_milestone(show_id: str, user: CurrentUser, body: readiness.MilestoneBody) -> Milestone:
        return readiness.create_milestone(ctx, user, show_id, body)

    @r.patch("/shows/{show_id}/milestones/{milestone_id}", response_model=Milestone)
    def update_milestone(
        show_id: str, milestone_id: str, user: CurrentUser, body: readiness.UpdateMilestoneBody
    ) -> Milestone:
        return readiness.update_milestone(ctx, user, show_id, milestone_id, body)

    @r.delete("/shows/{show_id}/milestones/{milestone_id}", status_code=204)
    def delete_milestone(show_id: str, milestone_id: str, user: CurrentUser) -> Response:
        readiness.delete_milestone(ctx, user, show_id, milestone_id)
        return Response(status_code=204)

    # ---- goals on a call ----

    @r.get(
        "/shows/{show_id}/calls/{call_id}/goals",
        response_model=readiness.CallGoals,
        response_model_exclude_none=True,
    )
    def get_goals(show_id: str, call_id: str, user: CurrentUser) -> readiness.CallGoals:
        return readiness.get_goals(ctx, user, show_id, call_id)

    @r.post(
        "/shows/{show_id}/calls/{call_id}/goals",
        status_code=201,
        response_model=readiness.GoalView,
        response_model_exclude_none=True,
    )
    def add_goal(
        show_id: str, call_id: str, user: CurrentUser, body: readiness.GoalBody
    ) -> readiness.GoalView:
        return readiness.add_goal(ctx, user, show_id, call_id, body)

    @r.patch(
        "/shows/{show_id}/calls/{call_id}/goals/{goal_id}",
        response_model=readiness.GoalView,
        response_model_exclude_none=True,
    )
    def update_goal(
        show_id: str, call_id: str, goal_id: str, user: CurrentUser, body: readiness.UpdateGoalBody
    ) -> readiness.GoalView:
        return readiness.update_goal(ctx, user, show_id, call_id, goal_id, body)

    @r.delete("/shows/{show_id}/calls/{call_id}/goals/{goal_id}", status_code=204)
    def delete_goal(show_id: str, call_id: str, goal_id: str, user: CurrentUser) -> Response:
        readiness.delete_goal(ctx, user, show_id, call_id, goal_id)
        return Response(status_code=204)

    return r
