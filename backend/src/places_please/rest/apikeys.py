from typing import Annotated

from fastapi import APIRouter, Depends, Response

from places_please.models import ApiKey, User
from places_please.rest import UserDep
from places_please.services import apikeys as service
from places_please.services.base import Ctx

# Refused while the company has this switched off (see services/features.py).
FEATURE = "integrations"

# Managing keys (and signed-in apps) is only for people in the app, never for a key itself.
PUBLIC_API = False


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base + "/theaters/{theater_id}/api-keys")
    CurrentUser = Annotated[User, Depends(current_user)]

    @r.get("", response_model=list[ApiKey], response_model_exclude_none=True)
    def list_keys(theater_id: str, user: CurrentUser) -> list[ApiKey]:
        return service.list_keys(ctx, user, theater_id)

    @r.post("", status_code=201, response_model=service.NewApiKey, response_model_exclude_none=True)
    def create_key(theater_id: str, user: CurrentUser, body: service.CreateApiKeyBody) -> service.NewApiKey:
        return service.create_key(ctx, user, theater_id, body)

    @r.delete("/{key_id}", status_code=204)
    def revoke_key(theater_id: str, key_id: str, user: CurrentUser) -> Response:
        service.revoke_key(ctx, user, theater_id, key_id)
        return Response(status_code=204)

    return r


def connections_router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    """Apps, such as Claude, that someone signed in to with their Places, Please account."""
    r = APIRouter(prefix=base + "/me/connections")
    CurrentUser = Annotated[User, Depends(current_user)]

    @r.get("", response_model=list[ApiKey], response_model_exclude_none=True)
    def list_connections(user: CurrentUser) -> list[ApiKey]:
        return service.list_connections(ctx, user)

    @r.delete("/{key_id}", status_code=204)
    def disconnect(key_id: str, user: CurrentUser) -> Response:
        service.disconnect(ctx, user, key_id)
        return Response(status_code=204)

    return r


def extra_routers(ctx: Ctx, current_user: UserDep) -> list[APIRouter]:
    return [connections_router(ctx, current_user)]
