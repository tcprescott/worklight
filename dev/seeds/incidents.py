"""Incident reports (after safety, so Nao shows as a minor)."""

from places_please.incident_store import FollowUp, Incident, IncidentStore
from places_please.models import User
from places_please.services.base import Ctx
from places_please.services.incidents import KEEP_SECONDS

ORDER = 45

# 2026-11-20 in epoch seconds, so the seeded reports keep their seven years.
FILED = 1_795_132_800


def seed(ctx: Ctx, director: User, users: dict[str, User]) -> None:
    """Nao's twisted ankle (open, guardian not told yet), Rosa's private report of a loose rail with a reply,
    and a resolved one from earlier in the month."""
    if ctx.safety is None:
        return
    store = IncidentStore(ctx.safety.table, ctx.safety.db)
    priya, nao, rosa, kofi = (users[n] for n in ("Priya Nair", "Nao Sato", "Rosa Alvarez", "Kofi Mensah"))
    base = {"show_id": "midsummer", "theater_id": "maplewood", "expires_at": FILED + KEEP_SECONDS}
    _put_all(
        store,
        Incident(
            incident_id="ankle",
            kind="injury",
            people_ids=[nao.user_id],
            minor_ids=[nao.user_id],
            occurred_at="2026-11-26T20:40",
            location="Stair unit, stage left",
            what_happened="Missed the second tread on her exit in 2.1 and rolled her right ankle.",
            action_taken="Ice and elevation, sat out the rest of the act. Walking without a limp by 9.",
            filed_by_id=priya.user_id,
            filed_by_name=priya.name,
            filed_at="2026-11-27T03:05:00.000Z",
            **base,
        ),
        Incident(
            incident_id="rail",
            kind="hazard",
            occurred_at="2026-11-25",
            location="Stage-left escape stairs",
            what_happened="The handrail on the escape stairs wobbles when you lean on it.",
            filed_by_id=rosa.user_id,
            filed_by_name=rosa.name,
            private=True,
            filed_at="2026-11-26T01:12:00.000Z",
            notes=[
                FollowUp(
                    by_id=priya.user_id,
                    by_name=priya.name,
                    at="2026-11-26T15:30:00.000Z",
                    text="Thanks Rosa. Sam is re-bolting it before Friday's run.",
                    to_reporter=True,
                )
            ],
            **base,
        ),
        Incident(
            incident_id="faint",
            kind="illness",
            people_ids=[kofi.user_id],
            occurred_at="2026-11-09T21:15",
            location="Rehearsal hall",
            what_happened="Felt light-headed after the fight call. Hadn't eaten since lunch.",
            action_taken="Sat down with water and a granola bar. Fine after 15 minutes.",
            filed_by_id=priya.user_id,
            filed_by_name=priya.name,
            filed_at="2026-11-10T03:30:00.000Z",
            status="resolved",
            resolved_at="2026-11-10T15:00:00.000Z",
            resolved_by_name=priya.name,
            **base,
        ),
    )


def _put_all(store: IncidentStore, *incidents: Incident) -> None:
    for i in incidents:
        store.put(i)
