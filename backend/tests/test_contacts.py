from datetime import UTC, datetime

import pytest

from places_please import clock
from tests.client import DIRECTOR, Client, join, set_up_show
from tests.fakes import FakeMailer

MAYA = "maya@example.org"  # a minor
ROSA = "rosa@example.org"  # shares with the show
SAM = "sam@example.org"  # crew, staff only
JESS = "jess@example.org"  # stage manager


def _company(call: Client, mailer: FakeMailer) -> dict[str, str]:
    _, show_id = set_up_show(call)
    c = {
        "show": show_id,
        "base": f"/api/shows/{show_id}",
        "maya": join(call, mailer, show_id, MAYA, name="Maya Okafor"),
        "rosa": join(call, mailer, show_id, ROSA, name="Rosa Diaz"),
        "sam": join(call, mailer, show_id, SAM, role="crew", name="Sam Lee", department="Lights"),
        "jess": join(call, mailer, show_id, JESS, role="staff", title="Stage manager"),
    }
    call.ok(
        MAYA,
        "PUT",
        "/api/me/safety",
        {
            "minor": True,
            "contacts": [
                {"name": "Ada Okafor", "relationship": "Mother", "phone": "555-0142", "guardian": True}
            ],
        },
    )
    call.ok(MAYA, "PUT", "/api/me/contact", {"phone": "555-0100", "share": "show"})
    call.ok(ROSA, "PUT", "/api/me/contact", {"phone": "555-0200", "share": "show"})
    call.ok(SAM, "PUT", "/api/me/contact", {"phone": "555-0300"})
    return c


def _row(sheet: dict, user_id: str) -> dict:
    return next(r for r in sheet["rows"] if r["userId"] == user_id)


def test_people_keep_their_own_details(call: Client) -> None:
    assert call.ok(ROSA, "GET", "/api/me/contact") == {"share": "staff", "minor": False}
    saved = call.ok(ROSA, "PUT", "/api/me/contact", {"phone": " 555-0200 ", "share": "show"})
    assert saved == {"phone": "555-0200", "share": "show", "minor": False}
    # Editing the name elsewhere keeps the phone.
    call.ok(ROSA, "PATCH", "/api/me", {"name": "Rosa D."})
    assert call.ok(ROSA, "GET", "/api/me/contact")["phone"] == "555-0200"


def test_cast_see_only_what_adults_shared_and_never_a_minors(call: Client, mailer: FakeMailer) -> None:
    c = _company(call, mailer)
    sheet = call.ok(ROSA, "GET", f"{c['base']}/contacts")
    assert sheet["staff"] is False
    # Maya chose "show" but is a minor, so stays staff only.
    maya = _row(sheet, c["maya"])
    assert "phone" not in maya and "email" not in maya and "minor" not in maya and "guardians" not in maya
    # Sam kept the default.
    assert "phone" not in _row(sheet, c["sam"])
    # Rosa sees her own, and the director's email isn't shared.
    assert _row(sheet, c["rosa"])["phone"] == "555-0200"
    # Cast first, then crew, then staff.
    assert [r["role"] for r in sheet["rows"]] == ["cast", "cast", "crew", "staff", "staff"]

    call.ok(ROSA, "PUT", "/api/me/contact", {"phone": "555-0200", "share": "staff"})
    sheet = call.ok(SAM, "GET", f"{c['base']}/contacts")
    assert "phone" not in _row(sheet, c["rosa"])
    assert call("stranger@example.org", "GET", f"{c['base']}/contacts")[0] == 403


def test_staff_see_everything_and_minors_guardians_which_is_logged(call: Client, mailer: FakeMailer) -> None:
    c = _company(call, mailer)
    sheet = call.ok(JESS, "GET", f"{c['base']}/contacts")
    assert sheet["staff"] is True
    sam = _row(sheet, c["sam"])
    assert sam["phone"] == "555-0300" and sam["email"] == SAM and sam["department"] == "Lights"
    maya = _row(sheet, c["maya"])
    assert maya["minor"] is True
    assert maya["guardians"] == [{"name": "Ada Okafor", "phone": "555-0142", "relationship": "Mother"}]
    views = call.ok(MAYA, "GET", "/api/me/safety/views")
    assert [v["view"] for v in views] == ["contacts"]


def test_contact_sheet_stays_off_the_public_api(call: Client, mailer: FakeMailer) -> None:
    c = _company(call, mailer)
    status, _ = call(None, "GET", f"/api/v1/shows/{c['show']}/contacts")
    assert status in (401, 403, 404)


def test_notice_to_people_called_for_a_call_skips_the_board(
    call: Client, mailer: FakeMailer, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = _company(call, mailer)
    call.ok(
        DIRECTOR,
        "POST",
        f"{c['base']}/calls",
        {"date": "2026-11-09", "start": "19:00", "end": "21:30", "groups": ["cast"]},
    )
    call.ok(DIRECTOR, "POST", f"{c['base']}/schedule/publish", {"from": "2026-11-09", "to": "2026-11-09"})
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 11, 8, 18, 0, tzinfo=UTC))

    groups = call.ok(JESS, "GET", f"{c['base']}/notices/audiences")["groups"]
    tonight = next(g for g in groups if g["kind"] == "call")
    assert tonight["label"] == "Called Mon Nov 9, 7:00 PM (Rehearsal)"
    assert sorted(tonight["userIds"]) == sorted([c["maya"], c["rosa"]])
    assert {"kind": "department", "label": "Lights", "userIds": [c["sam"]]} in groups
    assert call(ROSA, "GET", f"{c['base']}/notices/audiences")[0] == 403

    mailer.sent.clear()
    notice = call.ok(
        JESS,
        "POST",
        f"{c['base']}/notices",
        {
            "title": "Running late",
            "body": "Start with Act 2.",
            "audience": "custom",
            "recipients": tonight["userIds"] + ["not-in-show"],
            "audienceLabel": tonight["label"],
            "onBoard": False,
            "pinned": True,
        },
    )
    assert notice["pinned"] is False and sorted(notice["recipients"]) == sorted(tonight["userIds"])
    assert sorted(e.to for e in mailer.sent) == sorted([MAYA, ROSA])
    assert "sent a message" in mailer.sent[0].text and "/account" in mailer.sent[0].text

    # Off the board for them, but staff keep it, with read counts.
    assert call.ok(ROSA, "GET", f"{c['base']}/notices")["notices"] == []
    assert call.ok(SAM, "GET", f"{c['base']}/notices")["notices"] == []
    staff = call.ok(DIRECTOR, "GET", f"{c['base']}/notices")["notices"][0]
    assert staff["onBoard"] is False and staff["audienceCount"] == 2


def test_picked_people_see_it_on_the_board_and_bad_picks_are_refused(
    call: Client, mailer: FakeMailer
) -> None:
    c = _company(call, mailer)
    base = f"{c['base']}/notices"
    call.ok(
        DIRECTOR,
        "POST",
        base,
        {
            "title": "Fitting",
            "body": "Sat 10 AM",
            "audience": "custom",
            "recipients": [c["sam"]],
            "email": False,
        },
    )
    assert [n["title"] for n in call.ok(SAM, "GET", base)["notices"]] == ["Fitting"]
    assert call.ok(ROSA, "GET", base)["notices"] == []
    # Jess is staff but wasn't picked: she still sees it, as staff see the whole board.
    assert [n["title"] for n in call.ok(JESS, "GET", base)["notices"]] == ["Fitting"]

    assert call(DIRECTOR, "POST", base, {"title": "x", "body": "y", "audience": "custom"})[0] == 400
    off_board_silent = {"title": "x", "body": "y", "onBoard": False, "email": False}
    assert call(DIRECTOR, "POST", base, off_board_silent)[0] == 400
