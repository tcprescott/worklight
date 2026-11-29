"""Contact sheet routes. Phone numbers are personal, so they stay in the app: never under /api/v1 for
API keys, nor in GraphQL or MCP."""

from typing import Annotated

from fastapi import APIRouter, Depends

from places_please.models import User
from places_please.rest import UserDep
from places_please.services import contacts as service
from places_please.services.base import Ctx

PUBLIC_API = False


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base)
    CurrentUser = Annotated[User, Depends(current_user)]

    @r.get("/me/contact", response_model=service.MyContact, response_model_exclude_none=True)
    def get_mine(user: CurrentUser) -> service.MyContact:
        return service.get_mine(ctx, user)

    @r.put("/me/contact", response_model=service.MyContact, response_model_exclude_none=True)
    def put_mine(user: CurrentUser, body: service.MyContactBody) -> service.MyContact:
        return service.put_mine(ctx, user, body)

    @r.get("/shows/{show_id}/contacts", response_model=service.ContactSheet, response_model_exclude_none=True)
    def contact_sheet(show_id: str, user: CurrentUser) -> service.ContactSheet:
        return service.contact_sheet(ctx, user, show_id)

    @r.get("/shows/{show_id}/notices/audiences", response_model=service.Audiences)
    def audiences(show_id: str, user: CurrentUser) -> service.Audiences:
        return service.audiences(ctx, user, show_id)

    return r
