from typing import Annotated

from fastapi import APIRouter, Depends, Response

from places_please.models import User
from places_please.records.notebook import PersonalNote
from places_please.rest import UserDep
from places_please.services import notebook
from places_please.services.base import Ctx

# Refused while the company has this switched off (see services/features.py).
FEATURE = "blocking"

# Private notes: the app only, not /api/v1 company keys.
PUBLIC_API = False


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base)
    CurrentUser = Annotated[User, Depends(current_user)]

    @r.get("/shows/{show_id}/notebook", response_model=notebook.Notebook, response_model_exclude_none=True)
    def get_notebook(show_id: str, user: CurrentUser) -> notebook.Notebook:
        return notebook.get_notebook(ctx, user, show_id)

    @r.post(
        "/shows/{show_id}/notebook",
        status_code=201,
        response_model=PersonalNote,
        response_model_exclude_none=True,
    )
    def add_note(show_id: str, user: CurrentUser, body: notebook.PersonalNoteBody) -> PersonalNote:
        return notebook.add_note(ctx, user, show_id, body)

    @r.patch(
        "/shows/{show_id}/notebook/{note_id}", response_model=PersonalNote, response_model_exclude_none=True
    )
    def update_note(
        show_id: str, note_id: str, user: CurrentUser, body: notebook.UpdatePersonalNoteBody
    ) -> PersonalNote:
        return notebook.update_note(ctx, user, show_id, note_id, body)

    @r.delete("/shows/{show_id}/notebook/{note_id}", status_code=204)
    def delete_note(show_id: str, note_id: str, user: CurrentUser) -> Response:
        notebook.delete_note(ctx, user, show_id, note_id)
        return Response(status_code=204)

    return r
