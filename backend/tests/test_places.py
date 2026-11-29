from datetime import UTC, datetime

import pytest

from places_please import clock
from tests.client import DIRECTOR, Client
from tests.fakes import FakeMailer, FakePush
from tests.test_push import FCM, _subscribe
from tests.test_schedule import _show

OPENING = "2026-12-04"


def test_curtain_calls_and_nudges(
    call: Client, mailer: FakeMailer, pusher: FakePush, monkeypatch: pytest.MonkeyPatch
) -> None:
    show = _show(call, mailer)
    base = show["base"]
    call.ok(DIRECTOR, "POST", f"{base}/tech-calls", {"start": "18:30", "end": "22:30", "crewStart": "18:00"})
    call.ok(DIRECTOR, "POST", f"{base}/schedule/publish", {"from": "2026-11-29", "to": "2026-12-06"})
    for who in ("maya", "jay", "george", "sam"):
        _subscribe(call, f"{who}@example.org", FCM + who)

    # Curtain is guessed an hour after cast call until someone saves it.
    night = call.ok(DIRECTOR, "GET", f"{base}/places/{OPENING}")
    assert (night["curtain"], night["curtainGuessed"]) == ("19:30", True)
    night = call.ok(DIRECTOR, "PUT", f"{base}/places/{OPENING}/curtain", {"curtain": "19:30"})
    assert not night["curtainGuessed"]
    assert [(m["mark"], m["due"]) for m in night["marks"]] == [
        ("half", "18:55"),
        ("fifteen", "19:10"),
        ("five", "19:20"),
        ("places", "19:25"),
    ]
    assert night["nextMark"] == "half" and not night["live"]
    # The next night starts from the curtain saved for this one.
    assert call.ok(DIRECTOR, "GET", f"{base}/places/2026-12-05")["curtain"] == "19:30"
    # Rehearsal nights don't have calls.
    assert call(DIRECTOR, "GET", f"{base}/places/2026-11-16")[0] == 404
    # Not tonight yet.
    assert call(DIRECTOR, "POST", f"{base}/places/{OPENING}/calls/half")[0] == 400

    # 6:50 PM in Chicago on opening night. Maya is in, George said he can't come.
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 5, 0, 50, tzinfo=UTC))
    call.ok("maya@example.org", "POST", f"{base}/check-in", {})
    call.ok("george@example.org", "POST", f"{base}/absences", {"dates": [OPENING], "kind": "absent"})

    pusher.sent.clear()
    night = call.ok(DIRECTOR, "POST", f"{base}/places/{OPENING}/calls/half")
    half = night["marks"][0]
    assert half["sentAt"] and half["sentByName"] and night["nextMark"] == "fifteen"
    assert sorted(d.endpoint for d, _ in pusher.sent) == [FCM + "jay", FCM + "maya", FCM + "sam"]
    assert pusher.sent[0][1].title == "Half hour, please"
    assert "7:30 PM" in pusher.sent[0][1].body and pusher.sent[0][1].urgent
    assert (half["called"], half["reached"]) == (3, 3)

    # Nudge everyone missing: Jay and Sam, not Maya (here) or George (out).
    pusher.sent.clear()
    nudged = call.ok(DIRECTOR, "POST", f"{base}/places/{OPENING}/nudge", {})
    assert nudged["nudged"] == 2 and nudged["reached"] == 2
    assert set(nudged["night"]["nudged"]) == {show["jay"], show["sam"]}
    assert pusher.titles_for(FCM + "jay") == ["We don't have you signed in"]
    # One person; someone who isn't called is refused.
    assert (
        call.ok(DIRECTOR, "POST", f"{base}/places/{OPENING}/nudge", {"userIds": [show["jay"]]})["nudged"] == 1
    )
    status, _ = call(DIRECTOR, "POST", f"{base}/places/{OPENING}/nudge", {"userIds": ["nobody"]})
    assert status == 400

    # Cast can't see or send calls.
    assert call("maya@example.org", "GET", f"{base}/places/{OPENING}")[0] == 403
    assert call("maya@example.org", "POST", f"{base}/places/{OPENING}/calls/places")[0] == 403
