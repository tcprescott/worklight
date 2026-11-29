from typing import Annotated

from fastapi import APIRouter, Depends, Response

from places_please.models import User
from places_please.rest import UserDep
from places_please.services import departments, meetings
from places_please.services.base import Ctx

# Refused while the company has this switched off (see services/features.py).
FEATURE = "meetings"

# Staff and crew tooling; keep it off /api/v1 until someone asks for it there.
PUBLIC_API = False


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base)
    CurrentUser = Annotated[User, Depends(current_user)]

    @r.get(
        "/shows/{show_id}/meetings", response_model=meetings.MeetingsHome, response_model_exclude_none=True
    )
    def get_home(show_id: str, user: CurrentUser) -> meetings.MeetingsHome:
        return meetings.get_home(ctx, user, show_id)

    @r.post(
        "/shows/{show_id}/meetings",
        status_code=201,
        response_model=meetings.MeetingDetail,
        response_model_exclude_none=True,
    )
    def create_meeting(
        show_id: str, user: CurrentUser, body: meetings.CreateMeetingBody
    ) -> meetings.MeetingDetail:
        return meetings.create_meeting(ctx, user, show_id, body)

    @r.get(
        "/shows/{show_id}/meetings/{call_id}",
        response_model=meetings.MeetingDetail,
        response_model_exclude_none=True,
    )
    def get_meeting(show_id: str, call_id: str, user: CurrentUser) -> meetings.MeetingDetail:
        return meetings.get_meeting(ctx, user, show_id, call_id)

    @r.patch(
        "/shows/{show_id}/meetings/{call_id}",
        response_model=meetings.MeetingDetail,
        response_model_exclude_none=True,
    )
    def update_meeting(
        show_id: str, call_id: str, user: CurrentUser, body: meetings.UpdateMeetingBody
    ) -> meetings.MeetingDetail:
        return meetings.update_meeting(ctx, user, show_id, call_id, body)

    @r.post(
        "/shows/{show_id}/meetings/{call_id}/items",
        status_code=201,
        response_model=list[departments.DeptNoteView],
        response_model_exclude_none=True,
    )
    def add_items(
        show_id: str, call_id: str, user: CurrentUser, body: meetings.AddMeetingItemsBody
    ) -> list[departments.DeptNoteView]:
        return meetings.add_items(ctx, user, show_id, call_id, body)

    @r.delete("/shows/{show_id}/meetings/{call_id}/items/{note_id}", status_code=204)
    def delete_item(show_id: str, call_id: str, note_id: str, user: CurrentUser) -> Response:
        meetings.delete_item(ctx, user, show_id, call_id, note_id)
        return Response(status_code=204)

    @r.post(
        "/shows/{show_id}/meetings/{call_id}/publish",
        response_model=meetings.MeetingPublishResult,
        response_model_exclude_none=True,
    )
    def publish_notes(show_id: str, call_id: str, user: CurrentUser) -> meetings.MeetingPublishResult:
        return meetings.publish_notes(ctx, user, show_id, call_id)

    return r
