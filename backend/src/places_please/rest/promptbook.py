from typing import Annotated

from fastapi import APIRouter, Depends, Response

from places_please.models import Cue, CueDept, User
from places_please.rest import UserDep
from places_please.services import promptbook
from places_please.services.base import Ctx

# Refused while the company has this switched off (see services/features.py).
FEATURE = "prompt_book"

# Staff and crew tooling; keep it off /api/v1 until someone asks for it there.
PUBLIC_API = False


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base)
    CurrentUser = Annotated[User, Depends(current_user)]

    @r.get("/shows/{show_id}/cues", response_model=promptbook.PromptBook, response_model_exclude_none=True)
    def get_prompt_book(
        show_id: str, user: CurrentUser, dept: CueDept | None = None
    ) -> promptbook.PromptBook:
        return promptbook.get_prompt_book(ctx, user, show_id, dept)

    @r.post("/shows/{show_id}/cues", status_code=201, response_model=Cue, response_model_exclude_none=True)
    def create_cue(show_id: str, user: CurrentUser, body: promptbook.CueBody) -> Cue:
        return promptbook.create_cue(ctx, user, show_id, body)

    @r.patch("/shows/{show_id}/cues/{cue_id}", response_model=Cue, response_model_exclude_none=True)
    def update_cue(show_id: str, cue_id: str, user: CurrentUser, body: promptbook.UpdateCueBody) -> Cue:
        return promptbook.update_cue(ctx, user, show_id, cue_id, body)

    @r.delete("/shows/{show_id}/cues/{cue_id}", status_code=204)
    def delete_cue(show_id: str, cue_id: str, user: CurrentUser) -> Response:
        promptbook.delete_cue(ctx, user, show_id, cue_id)
        return Response(status_code=204)

    @r.post("/shows/{show_id}/cues/{cue_id}/move", response_model=list[Cue], response_model_exclude_none=True)
    def move_cue(show_id: str, cue_id: str, user: CurrentUser, body: promptbook.MoveCueBody) -> list[Cue]:
        return promptbook.move_cue(ctx, user, show_id, cue_id, body)

    @r.post("/shows/{show_id}/cues/import", response_model=promptbook.ImportResult)
    def import_cues(
        show_id: str, user: CurrentUser, body: promptbook.ImportCuesBody
    ) -> promptbook.ImportResult:
        return promptbook.import_cues(ctx, user, show_id, body)

    return r
