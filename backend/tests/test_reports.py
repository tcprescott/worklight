from datetime import UTC, datetime
from typing import Any

import pytest

from places_please import clock
from tests.client import DIRECTOR, Client, join
from tests.fakes import FakeMailer
from tests.test_schedule import _show


@pytest.fixture(autouse=True)
def _tonight(monkeypatch: pytest.MonkeyPatch) -> None:
    # 9:30 PM on Monday Nov 9 where the show is (Chicago).
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 11, 10, 3, 30, tzinfo=UTC))


def _night(call: Client, mailer: FakeMailer) -> dict[str, Any]:
    """The show, with a rehearsal of 1.1 and 1.2 on Nov 9, a props person and a lighting person."""
    show = _show(call, mailer)
    base = show["base"]
    call.ok(DIRECTOR, "POST", f"{base}/schedule/2026-11-09/scenes", {"sceneId": show["s1"]})
    call.ok(DIRECTOR, "POST", f"{base}/schedule/2026-11-09/scenes", {"sceneId": show["s2"]})
    show["props"] = join(call, mailer, show["id"], "pat@example.org", role="crew", department="Props")
    return show


def test_report_goes_to_staff_and_crew_with_their_notes_first(call: Client, mailer: FakeMailer) -> None:
    show = _night(call, mailer)
    base = show["base"]
    # Maya is absent tonight.
    call.ok(DIRECTOR, "PUT", f"{base}/attendance/2026-11-09/{show['maya']}", {"status": "absent"})

    home = call.ok(DIRECTOR, "GET", f"{base}/reports")
    assert home["canWrite"] is True
    [tonight] = home["calls"]
    assert tonight["date"] == "2026-11-09" and tonight["hasReport"] is False

    # Cast never see reports; crew without the tick can't write one.
    assert call("maya@example.org", "GET", f"{base}/reports")[0] == 403
    assert call("pat@example.org", "POST", f"{base}/reports", {"callId": tonight["callId"]})[0] == 403

    report = call.ok(DIRECTOR, "POST", f"{base}/reports", {"callId": tonight["callId"]})
    assert (report["kind"], report["start"], report["end"]) == ("rehearsal", "19:00", "21:30")
    assert "Theseus's palace" in report["worked"] and "Quince's house" in report["worked"]
    rid = report["reportId"]

    depts = call.ok(DIRECTOR, "GET", f"{base}/departments")
    by_name = {d["name"]: d for d in depts["departments"]}
    # People land in departments from their department or title: Sam does lighting, Pat props.
    assert show["sam"] in by_name["Lights"]["userIds"] and show["props"] in by_name["Props"]["userIds"]

    call.ok(
        DIRECTOR,
        "PATCH",
        f"{base}/reports/{rid}",
        {"start": "19:04", "end": "21:52", "general": "Good night. Fight call needed before Tuesday."},
    )
    added = call.ok(
        DIRECTOR,
        "POST",
        f"{base}/reports/{rid}/notes",
        {
            "notes": [
                {"department": "props", "text": "Puck needs a rehearsal flower by Saturday."},
                {"department": "props", "text": "Lysander's bag strap broke."},
                {"department": "lights", "text": "Need a special on the bower."},
            ]
        },
    )
    assert all(n["draft"] for n in added)
    # Drafts aren't on anyone's open list yet, and crew can't see the draft.
    assert call.ok("pat@example.org", "GET", f"{base}/dept-notes")["notes"] == []
    assert call("pat@example.org", "GET", f"{base}/reports/{rid}")[0] == 404

    detail = call.ok(DIRECTOR, "GET", f"{base}/reports/{rid}")
    assert [(a["userId"], a["status"]) for a in detail["attendance"]] == [(show["maya"], "absent")]
    props = next(s for s in detail["sections"] if s["key"] == "props")
    assert [n["text"] for n in props["notes"]][0].startswith("Puck")

    sent_before = len(mailer.sent)
    sent = call.ok(DIRECTOR, "POST", f"{base}/reports/{rid}/send")
    new = mailer.sent[sent_before:]
    recipients = sorted(e.to for e in new)
    assert "maya@example.org" not in recipients and "pat@example.org" in recipients
    assert sent["recipients"] == len(recipients)
    pat_mail = next(e for e in new if e.to == "pat@example.org")
    assert "For Props (you): 2 new notes." in pat_mail.text
    assert pat_mail.text.index("PROPS") < pat_mail.text.index("LIGHTS")
    assert "Absent: Maya Chen" in pat_mail.text and "Ran: 7:04 PM to 9:52 PM" in pat_mail.text
    assert "no notes, thank you" in pat_mail.text

    # Sent: Pat sees it and the open props notes, and can close one; not a lights note.
    assert [r["reportId"] for r in call.ok("pat@example.org", "GET", f"{base}/reports")["reports"]] == [rid]
    open_props = call.ok("pat@example.org", "GET", f"{base}/dept-notes?department=props")["notes"]
    assert len(open_props) == 2 and all(n["canClose"] for n in open_props)
    lights = next(n for n in added if n["department"] == "lights")
    assert (
        call("pat@example.org", "PATCH", f"{base}/dept-notes/{lights['noteId']}", {"status": "done"})[0]
        == 403
    )
    done = call.ok(
        "pat@example.org", "PATCH", f"{base}/dept-notes/{open_props[1]['noteId']}", {"status": "done"}
    )
    assert done["status"] == "done" and done["closedAt"]
    # Pat can't rewrite a note someone else filed.
    assert (
        call("pat@example.org", "PATCH", f"{base}/dept-notes/{open_props[0]['noteId']}", {"text": "nope"})[0]
        == 403
    )

    # A sent report can't be deleted.
    assert call(DIRECTOR, "DELETE", f"{base}/reports/{rid}")[0] == 409

    # The next report carries the still-open props note forward.
    nxt = call.ok(DIRECTOR, "POST", f"{base}/reports", {"date": "2026-11-10"})
    detail = call.ok(DIRECTOR, "GET", f"{base}/reports/{nxt['reportId']}")
    props = next(s for s in detail["sections"] if s["key"] == "props")
    assert props["notes"] == [] and [n["text"] for n in props["carried"]] == [open_props[0]["text"]]
    home = call.ok(DIRECTOR, "GET", f"{base}/reports")
    assert {c["key"]: c["open"] for c in home["open"]}["props"] == 1
    # A draft can be deleted, with its notes.
    call.ok(
        DIRECTOR,
        "POST",
        f"{base}/reports/{nxt['reportId']}/notes",
        {"notes": [{"department": "set", "text": "x"}]},
    )
    assert call(DIRECTOR, "DELETE", f"{base}/reports/{nxt['reportId']}")[0] == 204


def test_crew_report_writer(call: Client, mailer: FakeMailer) -> None:
    show = _night(call, mailer)
    base = show["base"]
    call.ok(DIRECTOR, "PATCH", f"{base}/members/{show['sam']}", {"access": {"reports": True}})
    made = call.ok(
        "sam@example.org", "POST", f"{base}/reports", {"date": "2026-11-09", "kind": "performance"}
    )
    assert made["kind"] == "performance"
    call.ok(
        "sam@example.org",
        "PATCH",
        f"{base}/reports/{made['reportId']}",
        {"curtainUp": "19:32", "houseCount": 84},
    )
    sent = call.ok("sam@example.org", "POST", f"{base}/reports/{made['reportId']}/send")
    assert sent["report"]["sentAt"]
    mail = next(e for e in reversed(mailer.sent) if e.to == "pat@example.org")
    assert "Curtain up: 7:32 PM" in mail.text and "House: 84" in mail.text
    assert "Performance report" in mail.subject
    # Cast can't be made report writers.
    assert call(DIRECTOR, "PATCH", f"{base}/members/{show['maya']}", {"access": {"reports": True}})[0] == 400


def test_staff_edit_departments(call: Client, mailer: FakeMailer) -> None:
    show = _night(call, mailer)
    base = show["base"]
    saved = call.ok(
        DIRECTOR,
        "PUT",
        f"{base}/departments",
        {
            "departments": [
                {"key": "props", "name": "Props and puppets", "userIds": [show["props"]]},
                {"name": "Fly"},
            ]
        },
    )
    assert [(d["key"], d["name"]) for d in saved["departments"]] == [
        ("props", "Props and puppets"),
        ("fly", "Fly"),
    ]
    assert saved["saved"] is True
    assert call("pat@example.org", "PUT", f"{base}/departments", {"departments": [{"name": "X"}]})[0] == 403
    assert (
        call(
            DIRECTOR,
            "PUT",
            f"{base}/departments",
            {"departments": [{"name": "X", "userIds": [show["maya"]]}]},
        )[0]
        == 400
    )
