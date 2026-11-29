import pytest

from places_please.models import Membership
from places_please.services.incidents import runs_safety
from tests.client import DIRECTOR, Client, join, set_up_show
from tests.fakes import FakeMailer

MAYA = "maya@example.org"  # a minor in the cast
ROSA = "rosa@example.org"  # an adult in the cast
JESS = "jess@example.org"  # stage manager
LEE = "lee@example.org"  # lighting designer, on staff

MAYA_INFO = {
    "minor": True,
    "contacts": [
        {"name": "Ada Okafor", "relationship": "Mother", "phone": "555-0142", "guardian": True},
        {"name": "Coach Ray", "phone": "555-0199"},
    ],
}

INJURY = {
    "kind": "injury",
    "occurredAt": "2026-10-29T19:40",
    "location": "Stair unit",
    "whatHappened": "Missed the second tread on the exit and twisted an ankle.",
    "actionTaken": "Ice, sat out the rest of the act.",
}


def _company(call: Client, mailer: FakeMailer) -> dict[str, str]:
    theater_id, show_id = set_up_show(call)
    return {
        "theater": theater_id,
        "show": show_id,
        "base": f"/api/shows/{show_id}/incidents",
        "maya": join(call, mailer, show_id, MAYA, name="Maya Okafor"),
        "rosa": join(call, mailer, show_id, ROSA, name="Rosa Díaz"),
        "jess": join(call, mailer, show_id, JESS, role="staff", title="Stage manager"),
        "lee": join(call, mailer, show_id, LEE, role="staff", title="Lighting designer"),
    }


def test_stage_managers_read_the_log_and_other_staff_only_their_own(call: Client, mailer: FakeMailer) -> None:
    c = _company(call, mailer)
    filed = call.ok(LEE, "POST", c["base"], {**INJURY, "peopleIds": [c["rosa"]]})
    assert filed["status"] == "open" and filed["private"] is False
    assert filed["people"] == [{"userId": c["rosa"], "name": "Rosa Díaz", "minor": False}]

    log = call.ok(JESS, "GET", c["base"])
    assert log["canRead"] and log["openCount"] == 1
    assert log["incidents"][0]["whatHappened"].startswith("Missed")

    # Lee filed it, so sees it, but not a report someone else files.
    call.ok(JESS, "POST", c["base"], {**INJURY, "kind": "hazard", "peopleIds": []})
    mine = call.ok(LEE, "GET", c["base"])
    assert mine["canRead"] is False and [i["kind"] for i in mine["incidents"]] == ["injury"]

    # Ticking "Can see incident reports" opens the whole log for Lee.
    call.ok(DIRECTOR, "PATCH", f"/api/shows/{c['show']}/members/{c['lee']}", {"access": {"incidents": True}})
    assert len(call.ok(LEE, "GET", c["base"])["incidents"]) == 2

    # Cast never read the log, and strangers can't see the show at all.
    assert call.ok(ROSA, "GET", c["base"])["incidents"] == []
    assert call("stranger@example.org", "GET", c["base"])[0] == 403


def test_cast_reports_are_private_and_see_only_replies_meant_for_them(
    call: Client, mailer: FakeMailer
) -> None:
    c = _company(call, mailer)
    sent = call.ok(
        ROSA, "POST", c["base"], {"kind": "hazard", "occurredAt": "Wed", "whatHappened": "The rail wobbles"}
    )
    assert sent["private"] is True and sent["mineOnly"] is True
    path = f"{c['base']}/{sent['incidentId']}"

    call.ok(JESS, "POST", f"{path}/notes", {"text": "Called the carpenter"})
    call.ok(JESS, "POST", f"{path}/notes", {"text": "Fixed before Friday", "toReporter": True})
    assert [n["text"] for n in call.ok(JESS, "GET", path)["notes"]] == [
        "Called the carpenter",
        "Fixed before Friday",
    ]
    assert [n["text"] for n in call.ok(ROSA, "GET", path)["notes"]] == ["Fixed before Friday"]

    # Rosa can't follow up herself, and Maya can't open Rosa's report.
    assert call(ROSA, "PUT", f"{path}/status", {"status": "resolved"})[0] == 403
    assert call(MAYA, "GET", path)[0] == 404


def test_a_minor_needs_a_guardian_told_before_the_report_is_resolved(
    call: Client, mailer: FakeMailer
) -> None:
    c = _company(call, mailer)
    call.ok(MAYA, "PUT", "/api/me/safety", MAYA_INFO)
    filed = call.ok(JESS, "POST", c["base"], {**INJURY, "peopleIds": [c["maya"]]})
    path = f"{c['base']}/{filed['incidentId']}"
    assert filed["people"][0]["minor"] is True
    # Only the guardian's number, not every contact.
    pending = filed["guardiansPending"]
    assert [p["name"] for p in pending] == ["Maya Okafor"]
    assert [x["name"] for x in pending[0]["contacts"]] == ["Ada Okafor"]

    assert call(JESS, "PUT", f"{path}/status", {"status": "resolved"})[0] == 409
    assert (
        call(JESS, "POST", f"{path}/guardian", {"userId": c["rosa"], "told": "x", "toldAt": "9pm"})[0] == 400
    )

    told = call.ok(
        JESS, "POST", f"{path}/guardian", {"userId": c["maya"], "told": "Ada, at pickup", "toldAt": "9:15 PM"}
    )
    assert told["guardiansPending"] == [] and told["guardians"][0]["told"] == "Ada, at pickup"

    done = call.ok(JESS, "PUT", f"{path}/status", {"status": "resolved"})
    assert done["status"] == "resolved" and done["resolvedByName"]
    assert call.ok(JESS, "GET", c["base"])["openCount"] == 0

    # Looking up the guardian's number shows in Maya's own "who has looked" log.
    assert any(v["viewerName"] for v in call.ok(MAYA, "GET", "/api/me/safety/views"))


def test_after_archiving_only_company_admins_read_reports(call: Client, mailer: FakeMailer) -> None:
    c = _company(call, mailer)
    call.ok(JESS, "POST", c["base"], INJURY)
    call.ok(DIRECTOR, "POST", f"/api/shows/{c['show']}/archive")

    assert call.ok(JESS, "GET", c["base"])["canRead"] is False
    assert call.ok(JESS, "GET", c["base"])["incidents"][0]["kind"] == "injury"  # her own
    assert call(JESS, "POST", c["base"], INJURY)[0] == 409

    company = call.ok(DIRECTOR, "GET", f"/api/theaters/{c['theater']}/incidents")
    assert company["openCount"] == 1 and company["incidents"][0]["showName"] == "Our Town"
    assert call(JESS, "GET", f"/api/theaters/{c['theater']}/incidents")[0] == 403


def test_people_involved_must_be_in_the_show(call: Client, mailer: FakeMailer) -> None:
    c = _company(call, mailer)
    assert call(JESS, "POST", c["base"], {**INJURY, "peopleIds": ["nobody"]})[0] == 400


def test_never_served_to_api_keys(call: Client, mailer: FakeMailer) -> None:
    c = _company(call, mailer)
    status, _ = call(None, "GET", f"/api/v1/shows/{c['show']}/incidents")
    assert status in (401, 403, 404)


@pytest.mark.feature_defaults
def test_off_until_a_company_switches_it_on(call: Client, mailer: FakeMailer) -> None:
    c = _company(call, mailer)
    assert call(JESS, "GET", c["base"])[0] == 403


@pytest.mark.parametrize(
    ("title", "department", "expected"),
    [
        ("Stage manager", None, True),
        ("ASM", None, True),
        ("Director", None, True),
        ("Music director", None, False),
        ("Board op", "Stage management", True),
        ("Lighting designer", "Lights", False),
    ],
)
def test_who_counts_as_running_safety(title: str, department: str | None, expected: bool) -> None:
    m = Membership(show_id="s", theater_id="t", user_id="u", role="staff", title=title, department=department)
    assert runs_safety(m) is expected
