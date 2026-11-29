from typing import Annotated

from fastapi import APIRouter, Depends

from places_please.models import DeptNoteStatus, User
from places_please.rest import UserDep
from places_please.services import departments
from places_please.services.base import Ctx


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base)
    CurrentUser = Annotated[User, Depends(current_user)]

    @r.get(
        "/shows/{show_id}/departments",
        response_model=departments.DepartmentsView,
        response_model_exclude_none=True,
    )
    def get_departments(show_id: str, user: CurrentUser) -> departments.DepartmentsView:
        return departments.get_departments(ctx, user, show_id)

    @r.put(
        "/shows/{show_id}/departments",
        response_model=departments.DepartmentsView,
        response_model_exclude_none=True,
    )
    def save_departments(
        show_id: str, user: CurrentUser, body: departments.SaveDepartmentsBody
    ) -> departments.DepartmentsView:
        return departments.save_departments(ctx, user, show_id, body)

    @r.get(
        "/shows/{show_id}/dept-notes",
        response_model=departments.NotesView,
        response_model_exclude_none=True,
    )
    def list_notes(
        show_id: str,
        user: CurrentUser,
        status: DeptNoteStatus | None = "open",
        department: str | None = None,
    ) -> departments.NotesView:
        return departments.list_notes(ctx, user, show_id, status, department)

    return r
