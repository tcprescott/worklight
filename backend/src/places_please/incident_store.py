"""Incident reports, kept in the safety table next to emergency contacts and medical notes.

They say who got hurt or what went wrong, often about minors, so they live where only the API function can
reach (see safety_store.py), never in the main table the reminder job and sign-in triggers read. Layout:

SHOW#<showId>  INCIDENT#<incidentId>   one incident report (TTL: seven years after it was filed)
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal

from places_please.models import Model
from places_please.store import _from_ddb, _to_ddb

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

PREFIX = "INCIDENT#"

IncidentKind = Literal["injury", "illness", "hazard", "behavior", "property", "other"]
IncidentStatus = Literal["open", "resolved"]


class GuardianTold(Model):
    """Someone on staff telling a minor's guardian about the incident."""

    # The minor this is about.
    user_id: str
    # Who was told and how, e.g. "Ada Okafor (mother), in person at pickup".
    told: str
    # When they were told, as the staff member entered it (local time, free text or ISO).
    told_at: str
    by_id: str
    by_name: str | None = None
    # When it was ticked off in the app.
    at: str


class FollowUp(Model):
    """A note added after the report was filed. The report itself never changes."""

    by_id: str
    by_name: str | None = None
    at: str
    text: str
    # Shown to the person who filed it (for private reports from cast and crew).
    to_reporter: bool = False


class Incident(Model):
    incident_id: str
    show_id: str
    theater_id: str
    kind: IncidentKind
    # Show members involved (injured, ill, or otherwise part of it).
    people_ids: list[str] = []
    # Of those, the ones who were minors when it was filed: each needs a guardian told.
    minor_ids: list[str] = []
    # When it happened, as entered (local time in the show's timezone), and where.
    occurred_at: str
    location: str | None = None
    what_happened: str
    action_taken: str | None = None
    filed_by_id: str
    filed_by_name: str | None = None
    # Filed by cast or crew from "Report a problem", rather than by staff.
    private: bool = False
    filed_at: str
    status: IncidentStatus = "open"
    resolved_at: str | None = None
    resolved_by_name: str | None = None
    guardians: list[GuardianTold] = []
    notes: list[FollowUp] = []
    # Epoch seconds; DynamoDB deletes the report seven years after it was filed.
    expires_at: int

    def guardians_pending(self) -> list[str]:
        told = {g.user_id for g in self.guardians}
        return [u for u in self.minor_ids if u not in told]


def _key(show_id: str, incident_id: str) -> dict[str, str]:
    return {"PK": f"SHOW#{show_id}", "SK": f"{PREFIX}{incident_id}"}


class IncidentStore:
    def __init__(self, table: str, client: DynamoDBClient) -> None:
        self.table = table
        self.db = client

    def put(self, incident: Incident) -> None:
        item = {**_key(incident.show_id, incident.incident_id), **incident.to_item()}
        self.db.put_item(TableName=self.table, Item=_to_ddb(item))

    def get(self, show_id: str, incident_id: str) -> Incident | None:
        item = self.db.get_item(TableName=self.table, Key=_to_ddb(_key(show_id, incident_id))).get("Item")
        return Incident.model_validate(_from_ddb(item)) if item else None

    def delete(self, show_id: str, incident_id: str) -> None:
        self.db.delete_item(TableName=self.table, Key=_to_ddb(_key(show_id, incident_id)))

    def list(self, show_id: str) -> list[Incident]:
        """A show's reports, newest first."""
        out: list[Incident] = []
        kwargs: dict[str, Any] = {
            "TableName": self.table,
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :sk)",
            "ExpressionAttributeValues": {":pk": {"S": f"SHOW#{show_id}"}, ":sk": {"S": PREFIX}},
        }
        while True:
            res = self.db.query(**kwargs)
            out.extend(Incident.model_validate(_from_ddb(i)) for i in res.get("Items", []))
            if "LastEvaluatedKey" not in res:
                break
            kwargs["ExclusiveStartKey"] = res["LastEvaluatedKey"]
        return sorted(out, key=lambda i: i.filed_at, reverse=True)
