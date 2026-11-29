from typing import Annotated

from fastapi import APIRouter, Depends, Response

from places_please.models import Report, User
from places_please.rest import UserDep
from places_please.services import departments, reports
from places_please.services.base import Ctx


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base)
    CurrentUser = Annotated[User, Depends(current_user)]

    @r.get("/shows/{show_id}/reports", response_model=reports.ReportsHome, response_model_exclude_none=True)
    def get_home(show_id: str, user: CurrentUser) -> reports.ReportsHome:
        return reports.get_home(ctx, user, show_id)

    @r.post(
        "/shows/{show_id}/reports", status_code=201, response_model=Report, response_model_exclude_none=True
    )
    def create_report(show_id: str, user: CurrentUser, body: reports.CreateReportBody) -> Report:
        return reports.create_report(ctx, user, show_id, body)

    @r.get(
        "/shows/{show_id}/reports/{report_id}",
        response_model=reports.ReportDetail,
        response_model_exclude_none=True,
    )
    def get_report(show_id: str, report_id: str, user: CurrentUser) -> reports.ReportDetail:
        return reports.get_report(ctx, user, show_id, report_id)

    @r.patch("/shows/{show_id}/reports/{report_id}", response_model=Report, response_model_exclude_none=True)
    def update_report(
        show_id: str, report_id: str, user: CurrentUser, body: reports.UpdateReportBody
    ) -> Report:
        return reports.update_report(ctx, user, show_id, report_id, body)

    @r.delete("/shows/{show_id}/reports/{report_id}", status_code=204)
    def delete_report(show_id: str, report_id: str, user: CurrentUser) -> Response:
        reports.delete_report(ctx, user, show_id, report_id)
        return Response(status_code=204)

    @r.post(
        "/shows/{show_id}/reports/{report_id}/notes",
        status_code=201,
        response_model=list[departments.DeptNoteView],
        response_model_exclude_none=True,
    )
    def add_notes(
        show_id: str, report_id: str, user: CurrentUser, body: reports.AddNotesBody
    ) -> list[departments.DeptNoteView]:
        return reports.add_notes(ctx, user, show_id, report_id, body)

    @r.delete("/shows/{show_id}/reports/{report_id}/notes/{note_id}", status_code=204)
    def delete_note(show_id: str, report_id: str, note_id: str, user: CurrentUser) -> Response:
        reports.delete_note(ctx, user, show_id, report_id, note_id)
        return Response(status_code=204)

    @r.patch(
        "/shows/{show_id}/dept-notes/{note_id}",
        response_model=departments.DeptNoteView,
        response_model_exclude_none=True,
    )
    def update_note(
        show_id: str, note_id: str, user: CurrentUser, body: departments.UpdateNoteBody
    ) -> departments.DeptNoteView:
        return reports.update_note(ctx, user, show_id, note_id, body)

    @r.post(
        "/shows/{show_id}/reports/{report_id}/send",
        response_model=reports.SendResult,
        response_model_exclude_none=True,
    )
    def send(show_id: str, report_id: str, user: CurrentUser) -> reports.SendResult:
        return reports.send_report(ctx, user, show_id, report_id)

    return r
