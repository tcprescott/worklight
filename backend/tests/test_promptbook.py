from typing import Any

from tests.client import DIRECTOR, Client
from tests.fakes import FakeMailer
from tests.test_schedule import _show

MAYA = "maya@example.org"
SAM = "sam@example.org"  # crew


def _book(call: Client, show: dict[str, Any], who: str = DIRECTOR, query: str = "") -> Any:
    return call.ok(who, "GET", f"{show['base']}/cues{query}")


def _add(call: Client, show: dict[str, Any], **body: Any) -> Any:
    return call.ok(DIRECTOR, "POST", f"{show['base']}/cues", body)


def _called(book: Any) -> list[str]:
    return [f"{c['dept']} {c['number']}" for c in book["cues"]]


def test_cues_slot_in_by_page_and_inherit_the_scene(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    _add(call, show, dept="lx", number="1", page="1", sceneId=show["s1"], line="House to half")
    _add(call, show, dept="lx", number="3", page="12")
    _add(call, show, dept="sq", number="A", page="12", line="Preshow out")
    two = _add(call, show, dept="lx", number="2", page="5a", action="Palace state")
    _add(call, show, dept="fly", number="1", page="3")
    _add(call, show, dept="lx", number="0.5", page="")

    book = _book(call, show)
    assert _called(book) == ["lx 1", "fly 1", "lx 2", "lx 3", "sq A", "lx 0.5"]
    assert two["sceneId"] == show["s1"]  # from the cue it lands after
    assert [s["sceneId"] for s in book["scenes"]] == [show["s1"], show["s2"]]
    assert book["canEdit"] is True

    # A cue before every paged cue goes first; after_cue_id puts it exactly there.
    _add(call, show, dept="sq", number="pre", page="0")
    _add(call, show, dept="sq", number="B", page="99", afterCueId=two["cueId"])
    assert _called(_book(call, show))[:5] == ["sq pre", "lx 1", "fly 1", "lx 2", "sq B"]
    assert _called(_book(call, show, query="?dept=sq")) == ["sq pre", "sq B", "sq A"]

    status, err = call(
        DIRECTOR, "POST", f"{show['base']}/cues", {"dept": "lx", "number": "9", "sceneId": "nope"}
    )
    assert status == 400 and "scene" in err["error"]


def test_edit_move_and_delete(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    a = _add(call, show, dept="lx", number="1", page="1", note="check focus")
    b = _add(call, show, dept="lx", number="2", page="2")
    base = f"{show['base']}/cues"

    edited = call.ok(
        DIRECTOR, "PATCH", f"{base}/{a['cueId']}", {"number": "1.5", "note": "", "sceneId": show["s2"]}
    )
    assert edited["number"] == "1.5" and "note" not in edited and edited["sceneId"] == show["s2"]

    call.ok(DIRECTOR, "POST", f"{base}/{b['cueId']}/move", {"direction": "up"})
    assert _called(_book(call, show)) == ["lx 2", "lx 1.5"]
    moved = call.ok(DIRECTOR, "POST", f"{base}/{b['cueId']}/move", {"direction": "up"})
    assert len(moved) == 1  # already first

    assert call(DIRECTOR, "DELETE", f"{base}/{a['cueId']}")[0] == 204
    assert _called(_book(call, show)) == ["lx 2"]
    assert call(DIRECTOR, "DELETE", f"{base}/{a['cueId']}")[0] == 404


def test_crew_read_and_cast_dont_see_it(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    cue = _add(call, show, dept="lx", number="1", page="1")
    book = _book(call, show, SAM)
    assert _called(book) == ["lx 1"] and book["canEdit"] is False
    assert call(SAM, "POST", f"{show['base']}/cues", {"dept": "lx", "number": "2"})[0] == 403
    assert call(SAM, "PATCH", f"{show['base']}/cues/{cue['cueId']}", {"number": "2"})[0] == 403
    assert call(MAYA, "GET", f"{show['base']}/cues")[0] == 403


def test_import_from_a_spreadsheet(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    _add(call, show, dept="lx", number="1", page="1")
    url = f"{show['base']}/cues/import"
    sheet = (
        "Cue,Dept,Page,Called on,What happens\n"
        "47,Lights,38,couched in flowers,Fade to night\n"
        "F,Sound,38,,Crickets\n"
        ",LX,40,,\n"
    )
    result = call.ok(DIRECTOR, "POST", url, {"csv": sheet})
    assert result["added"] == 2 and result["skipped"] == ["Row 3: needs a department and a cue number"]
    book = _book(call, show)
    assert _called(book) == ["lx 1", "lx 47", "sq F"]
    assert book["cues"][1]["line"] == "couched in flowers" and book["cues"][1]["action"] == "Fade to night"

    # No header: dept, number, page, line, action, note. Replace drops what was there.
    result = call.ok(
        DIRECTOR, "POST", url, {"csv": "rail,3,39,Ill met by moonlight,Moon in\n", "replace": True}
    )
    assert result["added"] == 1
    assert _called(_book(call, show)) == ["fly 3"]
