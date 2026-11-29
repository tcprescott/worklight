"""Incident log routes. Only for people signed in to the app: never served under /api/v1 to API keys,
nor through GraphQL or MCP, the same as safety info."""

from typing import Annotated

from fastapi import APIRouter, Depends

from places_please.models import User
from places_please.rest import UserDep
from places_please.services import incidents as service
from places_please.services.base import Ctx
from places_please.services.incidents import IncidentView as View

PUBLIC_API = False
# Refused while the company has this switched off (see services/features.py).
FEATURE = "incidents"


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base)
    CurrentUser = Annotated[User, Depends(current_user)]

    @r.get(
        "/shows/{show_id}/incidents", response_model=service.IncidentsPage, response_model_exclude_none=True
    )
    def list_incidents(show_id: str, user: CurrentUser) -> service.IncidentsPage:
        return service.list_incidents(ctx, user, show_id)

    @r.post(
        "/shows/{show_id}/incidents", status_code=201, response_model=View, response_model_exclude_none=True
    )
    def file_incident(show_id: str, user: CurrentUser, body: service.IncidentBody) -> View:
        return service.file_incident(ctx, user, show_id, body)

    @r.get("/shows/{show_id}/incidents/{incident_id}", response_model=View, response_model_exclude_none=True)
    def get_incident(show_id: str, incident_id: str, user: CurrentUser) -> View:
        return service.get_incident(ctx, user, show_id, incident_id)

    @r.post(
        "/shows/{show_id}/incidents/{incident_id}/notes",
        response_model=View,
        response_model_exclude_none=True,
    )
    def add_note(show_id: str, incident_id: str, user: CurrentUser, body: service.IncidentNoteBody) -> View:
        return service.add_note(ctx, user, show_id, incident_id, body)

    @r.post(
        "/shows/{show_id}/incidents/{incident_id}/guardian",
        response_model=View,
        response_model_exclude_none=True,
    )
    def guardian_told(
        show_id: str, incident_id: str, user: CurrentUser, body: service.IncidentGuardianBody
    ) -> View:
        return service.guardian_told(ctx, user, show_id, incident_id, body)

    @r.put(
        "/shows/{show_id}/incidents/{incident_id}/status",
        response_model=View,
        response_model_exclude_none=True,
    )
    def set_status(
        show_id: str, incident_id: str, user: CurrentUser, body: service.IncidentStatusBody
    ) -> View:
        return service.set_status(ctx, user, show_id, incident_id, body)

    @r.get(
        "/theaters/{theater_id}/incidents",
        response_model=service.CompanyIncidents,
        response_model_exclude_none=True,
    )
    def company_incidents(theater_id: str, user: CurrentUser) -> service.CompanyIncidents:
        return service.company_incidents(ctx, user, theater_id)

    return r
