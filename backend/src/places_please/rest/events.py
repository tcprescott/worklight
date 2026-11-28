"""POST /api/events: screens and key actions the web app reports for usage telemetry (see places_please.usage)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import Field, StringConstraints, field_validator

from places_please import usage
from places_please.models import Model, User
from places_please.rest import UserDep
from places_please.services.base import Ctx

# Usage events are for the web app only, not API keys.
PUBLIC_API = False

Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,47}$")]
Short = Annotated[str, StringConstraints(max_length=64)]
PropValue = Annotated[str, StringConstraints(max_length=64)] | int | float | bool


class UsageEvent(Model):
    # "screen" for a page view, otherwise a key action such as "schedule_published".
    name: Name
    # The screen's pattern, such as "/shows/:show/schedule". Never a raw path.
    screen: Annotated[str, StringConstraints(max_length=120)] | None = None
    theater_id: Short | None = None
    show_id: Short | None = None
    role: Short | None = None
    # When it happened in the browser (events are sent in batches).
    at: Short | None = None
    props: dict[Name, PropValue] | None = None

    @field_validator("props")
    @classmethod
    def _few_props(cls, value: dict[str, object] | None) -> dict[str, object] | None:
        if value is not None and len(value) > 10:
            raise ValueError("can have at most 10 entries")
        return value


class UsageBatch(Model):
    events: list[UsageEvent] = Field(max_length=50)
    # Random per browser tab, so a visit's screens can be put in order.
    session: Short | None = None


def record_events(user: User, batch: UsageBatch) -> None:
    # The signed-in user was just read from the table, so this is their current choice.
    if not user.analytics:
        return
    for event in batch.events:
        usage.emit(
            "event",
            user=user.user_id,
            session=batch.session,
            **event.model_dump(exclude_none=True, exclude={"theater_id", "show_id"}),
            theater=event.theater_id,
            show=event.show_id,
        )


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base + "/events")
    CurrentUser = Annotated[User, Depends(current_user)]

    @r.post("", status_code=204)
    def post_events(user: CurrentUser, body: UsageBatch) -> Response:
        record_events(user, body)
        return Response(status_code=204)

    return r
