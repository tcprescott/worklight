from typing import Annotated

from fastapi import APIRouter, Depends, Response

from places_please.models import User
from places_please.rest import UserDep
from places_please.services import auditions as service
from places_please.services.auditions import AuditionBoard as Board
from places_please.services.auditions import AuditionerView as Person
from places_please.services.auditions import SignupPage as Page
from places_please.services.base import Ctx

# Refused while the company has this switched off (see services/features.py).
FEATURE = "auditions"

# Auditioners' details are for show staff in the app only, not the API-key API.
PUBLIC_API = False


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base + "/shows/{show_id}/auditions")
    CurrentUser = Annotated[User, Depends(current_user)]

    @r.get("", response_model=Board, response_model_exclude_none=True)
    def get_auditions(show_id: str, user: CurrentUser) -> Board:
        return service.get_board(ctx, user, show_id)

    @r.patch("", response_model=Board, response_model_exclude_none=True)
    def update_auditions(show_id: str, user: CurrentUser, body: service.SetupBody) -> Board:
        return service.update_setup(ctx, user, show_id, body)

    @r.post("/link", response_model=Board, response_model_exclude_none=True)
    def new_audition_link(show_id: str, user: CurrentUser) -> Board:
        return service.new_link(ctx, user, show_id)

    @r.post("/slots", response_model=Board, response_model_exclude_none=True)
    def add_audition_slots(show_id: str, user: CurrentUser, body: service.AddSlotsBody) -> Board:
        return service.add_slots(ctx, user, show_id, body)

    @r.delete("/slots/{slot_id}", response_model=Board, response_model_exclude_none=True)
    def delete_audition_slot(show_id: str, slot_id: str, user: CurrentUser) -> Board:
        return service.delete_slot(ctx, user, show_id, slot_id)

    @r.post("/people", status_code=201, response_model=Person, response_model_exclude_none=True)
    def add_walk_in(show_id: str, user: CurrentUser, body: service.SignupBody) -> Person:
        return service.add_walk_in(ctx, user, show_id, body)

    @r.patch("/people/{person_id}", response_model=Person, response_model_exclude_none=True)
    def update_auditioner(
        show_id: str, person_id: str, user: CurrentUser, body: service.UpdatePersonBody
    ) -> Person:
        return service.update_person(ctx, user, show_id, person_id, body)

    @r.delete("/people/{person_id}", status_code=204)
    def delete_auditioner(show_id: str, person_id: str, user: CurrentUser) -> Response:
        service.delete_person(ctx, user, show_id, person_id)
        return Response(status_code=204)

    @r.put("/people/{person_id}/note", response_model=Person, response_model_exclude_none=True)
    def put_audition_note(show_id: str, person_id: str, user: CurrentUser, body: service.NoteBody) -> Person:
        return service.put_note(ctx, user, show_id, person_id, body)

    @r.post("/callbacks/send", response_model=service.Sent, response_model_exclude_none=True)
    def send_callbacks(show_id: str, user: CurrentUser) -> service.Sent:
        return service.send_callbacks(ctx, user, show_id)

    @r.post("/cast", response_model=service.Sent, response_model_exclude_none=True)
    def post_cast_list(show_id: str, user: CurrentUser, body: service.PostCastBody) -> service.Sent:
        return service.post_cast_list(ctx, user, show_id, body)

    return r


def extra_routers(ctx: Ctx, current_user: UserDep) -> list[APIRouter]:
    """The public sign-up form and each auditioner's change-or-cancel link: no account involved."""
    r = APIRouter(prefix="/api/public")

    @r.get("/auditions/{token}", response_model=service.PublicAudition, response_model_exclude_none=True)
    def public_audition(token: str) -> service.PublicAudition:
        return service.public_audition(ctx, token)

    @r.post(
        "/auditions/{token}",
        status_code=201,
        response_model=service.SignedUp,
        response_model_exclude_none=True,
    )
    def audition_sign_up(token: str, body: service.SignupBody) -> service.SignedUp:
        return service.sign_up(ctx, token, body)

    @r.get("/audition-signups/{token}", response_model=Page, response_model_exclude_none=True)
    def my_audition_signup(token: str) -> Page:
        return service.my_signup(ctx, token)

    @r.put("/audition-signups/{token}", response_model=Page, response_model_exclude_none=True)
    def update_audition_signup(token: str, body: service.SignupBody) -> Page:
        return service.update_signup(ctx, token, body)

    @r.delete("/audition-signups/{token}", response_model=Page, response_model_exclude_none=True)
    def cancel_audition_signup(token: str) -> Page:
        return service.cancel_signup(ctx, token)

    return [r]
