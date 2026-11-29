from datetime import UTC, datetime
from typing import Any

import pytest

from places_please import clock
from tests.client import DIRECTOR, Client, join
from tests.fakes import FakeMailer
from tests.test_schedule import _show


@pytest.fixture(autouse=True)
def _monday(monkeypatch: pytest.MonkeyPatch) -> None:
    # 9:30 PM on Monday Nov 9 where the show is (Chicago).
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 11, 10, 3, 30, tzinfo=UTC))


def _team(call: Client, mailer: FakeMailer) -> dict[str, Any]:
    """Midsummer, with Sam on lights (from _show) and Pat on props."""
    show = _show(call, mailer)
    show["pat"] = join(call, mailer, show["id"], "pat@example.org", role="crew", department="Props")
    home = call.ok(DIRECTOR, "GET", f"{show['base']}/meetings")
    show["director"] = next(p["userId"] for p in home["team"] if p["role"] == "staff")
    depts = {d["name"]: d["key"] for d in home["departments"]}
    show["lights"], show["props"] = depts["Lights"], depts["Props"]
    return show


def _meeting(call: Client, show: dict[str, Any], day: str = "2026-11-11", **extra: Any) -> dict[str, Any]:
    body = {
        "date": day,
        "start": "17:30",
        "end": "18:30",
        "userIds": [show["director"], show["sam"], show["pat"]],
        "topics": ["Tech week schedule"],
        **extra,
    }
    return call.ok(DIRECTOR, "POST", f"{show['base']}/meetings", body)


def test_meeting_runs_as_a_roll_call_and_emails_each_person_their_items(
    call: Client, mailer: FakeMailer
) -> None:
    show = _team(call, mailer)
    base = show["base"]

    # Only staff and crew can be invited, and cast can't see meetings at all.
    bad = {"date": "2026-11-11", "start": "17:30", "end": "18:30", "userIds": [show["maya"]]}
    assert call(DIRECTOR, "POST", f"{base}/meetings", bad)[0] == 400
    assert call("maya@example.org", "GET", f"{base}/meetings")[0] == 403
    assert call("sam@example.org", "POST", f"{base}/meetings", bad)[0] == 403

    detail = _meeting(call, show)
    cid = detail["meeting"]["callId"]
    assert detail["meeting"]["title"] == "Production meeting"
    assert [s["name"] for s in detail["sections"]][:3] == ["Direction", "Stage management", "Set"]
    assert detail["topics"] == ["Tech week schedule"]

    # It's a call on the schedule, called for just the people invited.
    week = call.ok(DIRECTOR, "GET", f"{base}/schedule?from=2026-11-09&to=2026-11-15")
    meeting_call = next(c for d in week["days"] for c in d["calls"] if c["callId"] == cid)
    assert meeting_call["type"] == "meeting"

    # Invited crew don't see it until the schedule is published.
    assert call.ok("sam@example.org", "GET", f"{base}/meetings")["upcoming"] == []
    assert call("sam@example.org", "GET", f"{base}/meetings/{cid}")[0] == 404
    call.ok(DIRECTOR, "POST", f"{base}/schedule/publish", {"from": "2026-11-09", "to": "2026-11-15"})
    [listed] = call.ok("sam@example.org", "GET", f"{base}/meetings")["upcoming"]
    assert listed["callId"] == cid

    # The stage manager takes notes: minutes per department and action items.
    call.ok(
        DIRECTOR, "PATCH", f"{base}/meetings/{cid}", {"minutes": {show["props"]: "Lanterns are on order."}}
    )
    items = call.ok(
        DIRECTOR,
        "POST",
        f"{base}/meetings/{cid}/items",
        {
            "items": [
                {"department": show["props"], "text": "Find a second lantern"},
                {"department": show["lights"], "text": "Gel the moon special", "ownerId": show["sam"]},
            ]
        },
    )
    assert all(i["draft"] for i in items)

    # Until the notes go out, invitees see the agenda but no minutes or items, and the items stay off the
    # open lists.
    seen = call.ok("sam@example.org", "GET", f"{base}/meetings/{cid}")
    props = next(s for s in seen["sections"] if s["key"] == show["props"])
    assert props.get("minutes") is None and props["items"] == []
    assert call.ok(DIRECTOR, "GET", f"{base}/dept-notes")["notes"] == []

    before = len(mailer.sent)
    result = call.ok(DIRECTOR, "POST", f"{base}/meetings/{cid}/publish")
    assert result["recipients"] == 3
    sent = {e.to: e for e in mailer.sent[before:]}
    assert set(sent) == {DIRECTOR, "sam@example.org", "pat@example.org"}
    pat_mail = sent["pat@example.org"].text
    assert pat_mail.startswith("YOUR ACTION ITEMS\n[ ] Find a second lantern")
    assert "Lanterns are on order." in pat_mail
    assert "Gel the moon special" not in pat_mail.split("TOPICS")[0]
    assert sent["sam@example.org"].text.startswith("YOUR ACTION ITEMS\n[ ] Gel the moon special")
    assert sent["sam@example.org"].subject == "Our Town: Production meeting notes, Wednesday, November 11"

    # Now they're out: invitees see them, and they're on the shared open list for reports too.
    seen = call.ok("pat@example.org", "GET", f"{base}/meetings/{cid}")
    props = next(s for s in seen["sections"] if s["key"] == show["props"])
    assert props["minutes"] == "Lanterns are on order."
    [lantern] = props["items"]
    assert lantern["canClose"] is True
    assert len(call.ok(DIRECTOR, "GET", f"{base}/dept-notes")["notes"]) == 2

    # Pat closes theirs; the moon special carries into the next meeting.
    call.ok("pat@example.org", "PATCH", f"{base}/dept-notes/{lantern['noteId']}", {"status": "done"})
    nxt = _meeting(call, show, day="2026-11-18", topics=[])
    lights = next(s for s in nxt["sections"] if s["key"] == show["lights"])
    [carried] = lights["carried"]
    assert carried["text"] == "Gel the moon special" and carried["sourceDate"] == "2026-11-11"
    assert next(s for s in nxt["sections"] if s["key"] == show["props"])["carried"] == []

    # Changes after sending are flagged, and sending again says it's an update.
    call.ok(DIRECTOR, "PATCH", f"{base}/meetings/{cid}", {"topics": ["Tech week schedule", "Program ads"]})
    assert call.ok(DIRECTOR, "GET", f"{base}/meetings/{cid}")["unsentChanges"] is True
    before = len(mailer.sent)
    call.ok(DIRECTOR, "POST", f"{base}/meetings/{cid}/publish")
    assert all(e.subject.startswith("Our Town: Updated: ") for e in mailer.sent[before:])


def test_invitees_change_with_the_call_and_uninvited_crew_cant_see_it(
    call: Client, mailer: FakeMailer
) -> None:
    show = _team(call, mailer)
    base = show["base"]
    cid = _meeting(call, show, userIds=[show["director"], show["sam"]])["meeting"]["callId"]
    call.ok(DIRECTOR, "POST", f"{base}/schedule/publish", {"from": "2026-11-09", "to": "2026-11-15"})
    assert call.ok("pat@example.org", "GET", f"{base}/meetings")["upcoming"] == []
    assert call("pat@example.org", "GET", f"{base}/meetings/{cid}")[0] == 404

    detail = call.ok(
        DIRECTOR, "PATCH", f"{base}/meetings/{cid}", {"userIds": [show["director"], show["sam"], show["pat"]]}
    )
    assert {p["userId"] for p in detail["invitees"]} == {show["director"], show["sam"], show["pat"]}
    call.ok(DIRECTOR, "POST", f"{base}/schedule/publish", {"from": "2026-11-09", "to": "2026-11-15"})
    assert call.ok("pat@example.org", "GET", f"{base}/meetings/{cid}")["meeting"]["callId"] == cid

    # Drafts can be deleted; meetings can come before rehearsals start but not long after closing.
    [item] = call.ok(
        DIRECTOR,
        "POST",
        f"{base}/meetings/{cid}/items",
        {"items": [{"department": show["props"], "text": "x"}]},
    )
    call.ok(DIRECTOR, "DELETE", f"{base}/meetings/{cid}/items/{item['noteId']}")
    assert call(DIRECTOR, "POST", f"{base}/meetings", {**_body(show), "date": "2027-02-01"})[0] == 400


def _body(show: dict[str, Any]) -> dict[str, Any]:
    return {"date": "2026-11-11", "start": "17:30", "end": "18:30", "userIds": [show["director"]]}
