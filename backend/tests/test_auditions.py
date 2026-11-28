from typing import Any

from tests.client import DIRECTOR, Client, set_up_show
from tests.fakes import FakeMailer

MUSIC_MAN = {
    "slots": [
        {"weekday": 0, "start": "19:00", "end": "22:00"},
        {"weekday": 2, "start": "19:00", "end": "22:00"},
    ],
    "techStart": "2027-01-10",
    "openingDate": "2027-01-15",
}


def _auditions(call: Client) -> dict[str, Any]:
    """A show with two parts and an ensemble, open for sign-ups with two 10:00 slots and one question."""
    _, show_id = set_up_show(call, **MUSIC_MAN)
    base = f"/api/shows/{show_id}"
    chars = {
        name: call.ok(DIRECTOR, "POST", f"{base}/characters", {"name": name, **extra})["charId"]
        for name, extra in (("Harold Hill", {}), ("Marian", {}), ("Ensemble", {"ensemble": True}))
    }
    board = call.ok(
        DIRECTOR,
        "PATCH",
        f"{base}/auditions",
        {
            "open": True,
            "location": "Community Hall",
            "questions": [
                {
                    "label": "Vocal range",
                    "kind": "one",
                    "required": True,
                    "options": ["Soprano", "Alto", "Tenor"],
                },
                {"label": "Anything else?", "kind": "paragraph"},
            ],
        },
    )
    board = call.ok(
        DIRECTOR,
        "POST",
        f"{base}/auditions/slots",
        {"date": "2026-11-14", "start": "10:00", "count": 2, "everyMinutes": 30, "capacity": 1},
    )
    token = board["link"].split("/audition/")[1]
    return {
        "show_id": show_id,
        "base": base,
        "chars": chars,
        "token": token,
        "slots": [s["slotId"] for s in board["slots"]],
        "range": board["questions"][0]["questionId"],
    }


def _form(a: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {
        "name": "Nora Hale",
        "email": "nora@example.org",
        "charIds": [a["chars"]["Marian"]],
        "conflictDates": ["2026-11-16", "2026-11-17", "2026-11-18"],
        "answers": {a["range"]: ["Soprano"]},
        "slotId": a["slots"][0],
        **extra,
    }


def test_public_form_shows_parts_days_slots_and_questions(call: Client, mailer: FakeMailer) -> None:
    a = _auditions(call)
    status, page = call(None, "GET", f"/api/public/auditions/{a['token']}")
    assert status == 200
    assert page["showName"] == "Our Town" and page["open"] is True
    assert [r["name"] for r in page["roles"]] == ["Harold Hill", "Marian", "Ensemble"]
    assert [s["start"] for s in page["slots"]] == ["10:00", "10:30"]
    assert page["days"][0]["date"] == "2026-11-02" and page["days"][0]["kind"] == "rehearsal"
    assert page["noConflictsFrom"] == "2027-01-10"
    assert [q["label"] for q in page["questions"]] == ["Vocal range", "Anything else?"]
    assert call(None, "GET", "/api/public/auditions/nope")[0] == 404


def test_sign_up_without_an_account_and_change_it_from_the_email(call: Client, mailer: FakeMailer) -> None:
    a = _auditions(call)
    status, done = call(None, "POST", f"/api/public/auditions/{a['token']}", _form(a))
    assert status == 201, done
    assert done["slot"]["taken"] == 1
    assert mailer.sent[-1].to == "nora@example.org"
    edit = mailer.last_link().split("/audition/edit/")[1]
    # Nobody else can take a full slot.
    status, err = call(
        None,
        "POST",
        f"/api/public/auditions/{a['token']}",
        _form(a, name="Lee Park", email="lee@example.org"),
    )
    assert status == 409 and "filled" in err["error"]
    # Nora moves to 10:30 and cancels.
    status, page = call(None, "PUT", f"/api/public/audition-signups/{edit}", _form(a, slotId=a["slots"][1]))
    assert status == 200 and page["signup"]["slotId"] == a["slots"][1]
    status, page = call(None, "DELETE", f"/api/public/audition-signups/{edit}")
    assert page["signup"]["status"] == "cancelled"
    assert all(s["taken"] == 0 for s in page["audition"]["slots"])


def test_the_form_checks_questions_minors_and_closed_sign_ups(call: Client, mailer: FakeMailer) -> None:
    a = _auditions(call)
    url = f"/api/public/auditions/{a['token']}"
    status, err = call(None, "POST", url, _form(a, answers={}))
    assert status == 400 and "Vocal range" in err["error"]
    status, err = call(None, "POST", url, _form(a, minor=True))
    assert status == 400 and "guardian" in err["error"]
    status, _ = call(
        None,
        "POST",
        url,
        _form(a, minor=True, age=14, guardianName="Jin Kim", guardianEmail="jin@example.org"),
    )
    assert status == 201
    # A minor's confirmation goes to the guardian too.
    assert {m.to for m in mailer.sent[-2:]} == {"nora@example.org", "jin@example.org"}
    # Bots that fill the hidden field get a thank-you and nothing is saved.
    status, _ = call(None, "POST", url, _form(a, email="bot@example.org", slotId=a["slots"][1], website="x"))
    assert status == 201
    board = call.ok(DIRECTOR, "GET", f"{a['base']}/auditions")
    assert [p["name"] for p in board["people"]] == ["Nora Hale"]
    call.ok(DIRECTOR, "PATCH", f"{a['base']}/auditions", {"open": False})
    status, err = call(None, "POST", url, _form(a, email="late@example.org", slotId=a["slots"][1]))
    assert status == 409


def test_only_staff_see_the_board(call: Client, mailer: FakeMailer) -> None:
    a = _auditions(call)
    assert call("someone@example.org", "GET", f"{a['base']}/auditions")[0] == 403


def test_audition_day_notes_callbacks_and_the_cast_list(call: Client, mailer: FakeMailer) -> None:
    a = _auditions(call)
    call.ok(None, "POST", f"/api/public/auditions/{a['token']}", _form(a))
    call(
        None,
        "POST",
        f"/api/public/auditions/{a['token']}",
        _form(
            a,
            name="Eli Brandt",
            email="eli@example.org",
            charIds=[a["chars"]["Harold Hill"]],
            slotId=a["slots"][1],
            conflictDates=[],
        ),
    )
    walk_in = call.ok(
        DIRECTOR,
        "POST",
        f"{a['base']}/auditions/people",
        {"name": "Paul Ruiz", "email": "paul@example.org", "anyRole": True},
    )
    assert walk_in["walkIn"] is True and walk_in["checkedInAt"]
    board = call.ok(DIRECTOR, "GET", f"{a['base']}/auditions")
    nora, eli, paul = board["people"]

    p = call.ok(
        DIRECTOR,
        "PATCH",
        f"{a['base']}/auditions/people/{nora['personId']}",
        {"checkedIn": True, "seen": True},
    )
    assert p["checkedInAt"] and p["seen"]
    p = call.ok(
        DIRECTOR,
        "PUT",
        f"{a['base']}/auditions/people/{nora['personId']}/note",
        {"text": "Lovely", "stars": 3},
    )
    assert p["stars"] == 3 and p["notes"][0]["mine"] and p["notes"][0]["text"] == "Lovely"

    call.ok(DIRECTOR, "PATCH", f"{a['base']}/auditions/people/{nora['personId']}", {"callback": True})
    status, err = call(DIRECTOR, "POST", f"{a['base']}/auditions/callbacks/send")
    assert status == 400
    call.ok(DIRECTOR, "PATCH", f"{a['base']}/auditions", {"callbackWhen": "Sun Nov 15, 2 PM, Community Hall"})
    sent = call.ok(DIRECTOR, "POST", f"{a['base']}/auditions/callbacks/send")
    assert sent["sent"] == 1 and "Marian" in mailer.sent[-1].text
    assert call.ok(DIRECTOR, "POST", f"{a['base']}/auditions/callbacks/send")["sent"] == 0

    c = a["chars"]
    call.ok(
        DIRECTOR, "PATCH", f"{a['base']}/auditions/people/{nora['personId']}", {"castCharIds": [c["Marian"]]}
    )
    call.ok(
        DIRECTOR,
        "PATCH",
        f"{a['base']}/auditions/people/{eli['personId']}",
        {"castCharIds": [c["Harold Hill"], c["Ensemble"]]},
    )
    before = len(mailer.sent)
    posted = call.ok(DIRECTOR, "POST", f"{a['base']}/auditions/cast", {"thankOthers": True})
    assert posted["sent"] == 2
    to = [m.to for m in mailer.sent[before:]]
    assert (
        to.count("nora@example.org") == 1
        and to.count("eli@example.org") == 1
        and to.count("paul@example.org") == 1
    )

    members = call.ok(DIRECTOR, "GET", f"{a['base']}/members")
    cast = {m["email"]: m for m in members if m["role"] == "cast"}
    assert set(cast) == {"nora@example.org", "eli@example.org"}
    breakdown = call.ok(DIRECTOR, "GET", f"{a['base']}/breakdown")
    by_name = {ch["name"]: ch["castUserIds"] for ch in breakdown["characters"]}
    assert by_name["Marian"] == [cast["nora@example.org"]["userId"]]
    assert by_name["Ensemble"] == [cast["eli@example.org"]["userId"]]

    # Nora's form conflicts are now her own.
    mine = call.ok("nora@example.org", "GET", "/api/me/conflicts")
    assert [d["date"] for d in mine["dates"]] == [
        "2026-11-16",
        "2026-11-18",
    ]  # Tuesday isn't a rehearsal night

    board = call.ok(DIRECTOR, "GET", f"{a['base']}/auditions")
    assert board["castPostedAt"] and board["open"] is False
    # Posting again does nothing new.
    again = call.ok(DIRECTOR, "POST", f"{a['base']}/auditions/cast", {"thankOthers": True})
    assert again["sent"] == 0
