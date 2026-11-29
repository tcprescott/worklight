from typing import Annotated

from fastapi import APIRouter, Depends, Response

from places_please.models import User
from places_please.records.blocking import BlockingBeat, MyBlockingNote
from places_please.rest import UserDep
from places_please.services import blocking
from places_please.services.base import Ctx

# Refused while the company has this switched off (see services/features.py).
FEATURE = "blocking"

# Personal notes live here, so keep it to the app (not /api/v1 company keys).
PUBLIC_API = False


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base)
    CurrentUser = Annotated[User, Depends(current_user)]

    @r.get(
        "/shows/{show_id}/blocking", response_model=blocking.BlockingHome, response_model_exclude_none=True
    )
    def get_home(show_id: str, user: CurrentUser) -> blocking.BlockingHome:
        return blocking.get_home(ctx, user, show_id)

    @r.get(
        "/shows/{show_id}/blocking/scenes/{scene_id}",
        response_model=blocking.SceneBlocking,
        response_model_exclude_none=True,
    )
    def get_scene(show_id: str, scene_id: str, user: CurrentUser) -> blocking.SceneBlocking:
        return blocking.get_scene(ctx, user, show_id, scene_id)

    @r.post("/shows/{show_id}/blocking/scenes/{scene_id}/seen", status_code=204)
    def mark_seen(show_id: str, scene_id: str, user: CurrentUser) -> Response:
        """Called once the person has had the scene on screen; clears its "changed" flags."""
        blocking.mark_seen(ctx, user, show_id, scene_id)
        return Response(status_code=204)

    @r.post(
        "/shows/{show_id}/blocking/scenes/{scene_id}/beats",
        status_code=201,
        response_model=BlockingBeat,
        response_model_exclude_none=True,
    )
    def create_beat(
        show_id: str, scene_id: str, user: CurrentUser, body: blocking.CreateBeatBody
    ) -> BlockingBeat:
        return blocking.create_beat(ctx, user, show_id, scene_id, body)

    @r.patch(
        "/shows/{show_id}/blocking/beats/{beat_id}",
        response_model=BlockingBeat,
        response_model_exclude_none=True,
    )
    def update_beat(
        show_id: str, beat_id: str, user: CurrentUser, body: blocking.UpdateBeatBody
    ) -> BlockingBeat:
        return blocking.update_beat(ctx, user, show_id, beat_id, body)

    @r.post(
        "/shows/{show_id}/blocking/beats/{beat_id}/move",
        response_model=list[BlockingBeat],
        response_model_exclude_none=True,
    )
    def move_beat(
        show_id: str, beat_id: str, user: CurrentUser, body: blocking.MoveBeatBody
    ) -> list[BlockingBeat]:
        return blocking.move_beat(ctx, user, show_id, beat_id, body)

    @r.delete("/shows/{show_id}/blocking/beats/{beat_id}", status_code=204)
    def delete_beat(show_id: str, beat_id: str, user: CurrentUser) -> Response:
        blocking.delete_beat(ctx, user, show_id, beat_id)
        return Response(status_code=204)

    @r.post(
        "/shows/{show_id}/blocking/my-notes",
        status_code=201,
        response_model=MyBlockingNote,
        response_model_exclude_none=True,
    )
    def add_my_note(show_id: str, user: CurrentUser, body: blocking.MyNoteBody) -> MyBlockingNote:
        return blocking.add_my_note(ctx, user, show_id, body)

    @r.patch(
        "/shows/{show_id}/blocking/my-notes/{note_id}",
        response_model=MyBlockingNote,
        response_model_exclude_none=True,
    )
    def update_my_note(
        show_id: str, note_id: str, user: CurrentUser, body: blocking.UpdateMyNoteBody
    ) -> MyBlockingNote:
        return blocking.update_my_note(ctx, user, show_id, note_id, body)

    @r.delete("/shows/{show_id}/blocking/my-notes/{note_id}", status_code=204)
    def delete_my_note(show_id: str, note_id: str, user: CurrentUser) -> Response:
        blocking.delete_my_note(ctx, user, show_id, note_id)
        return Response(status_code=204)

    @r.post(
        "/shows/{show_id}/blocking/my-notes/{note_id}/send",
        response_model=MyBlockingNote,
        response_model_exclude_none=True,
    )
    def send_my_note(show_id: str, note_id: str, user: CurrentUser) -> MyBlockingNote:
        return blocking.send_my_note(ctx, user, show_id, note_id)

    @r.post(
        "/shows/{show_id}/blocking/my-notes/{note_id}/unsend",
        response_model=MyBlockingNote,
        response_model_exclude_none=True,
    )
    def unsend_my_note(show_id: str, note_id: str, user: CurrentUser) -> MyBlockingNote:
        return blocking.unsend_my_note(ctx, user, show_id, note_id)

    @r.post(
        "/shows/{show_id}/blocking/suggestions/{note_id}",
        response_model=blocking.HandleResult,
        response_model_exclude_none=True,
    )
    def handle_suggestion(
        show_id: str, note_id: str, user: CurrentUser, body: blocking.HandleBody
    ) -> blocking.HandleResult:
        return blocking.handle_suggestion(ctx, user, show_id, note_id, body)

    return r
