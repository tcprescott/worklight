from typing import Annotated

from fastapi import APIRouter, Depends

from places_please.models import User
from places_please.records.places import PlacesMark
from places_please.rest import UserDep
from places_please.services import places
from places_please.services.base import Ctx, IsoDate

# Stage management's own tool; not part of the public API.
PUBLIC_API = False


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base)
    CurrentUser = Annotated[User, Depends(current_user)]

    @r.get(
        "/shows/{show_id}/places/{day}", response_model=places.PlacesView, response_model_exclude_none=True
    )
    def get_night(show_id: str, day: IsoDate, user: CurrentUser) -> places.PlacesView:
        return places.get_night(ctx, user, show_id, day)

    @r.put(
        "/shows/{show_id}/places/{day}/curtain",
        response_model=places.PlacesView,
        response_model_exclude_none=True,
    )
    def set_curtain(
        show_id: str, day: IsoDate, user: CurrentUser, body: places.CurtainBody
    ) -> places.PlacesView:
        return places.set_curtain(ctx, user, show_id, day, body)

    @r.post(
        "/shows/{show_id}/places/{day}/calls/{mark}",
        response_model=places.PlacesView,
        response_model_exclude_none=True,
    )
    def send_call(show_id: str, day: IsoDate, mark: PlacesMark, user: CurrentUser) -> places.PlacesView:
        return places.send_call(ctx, user, show_id, day, mark)

    @r.post(
        "/shows/{show_id}/places/{day}/nudge",
        response_model=places.NudgeResult,
        response_model_exclude_none=True,
    )
    def nudge(show_id: str, day: IsoDate, user: CurrentUser, body: places.NudgeBody) -> places.NudgeResult:
        return places.nudge(ctx, user, show_id, day, body)

    return r
