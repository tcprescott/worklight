from typing import Any

from tests.client import DIRECTOR, Client
from tests.fakes import FakeMailer
from tests.test_linenotes import _chars
from tests.test_schedule import _show

MAYA = "maya@example.org"
SAM = "sam@example.org"
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64


def _beat(call: Client, show: dict[str, Any], text: str, **extra: Any) -> dict[str, Any]:
    return call.ok(
        DIRECTOR, "POST", f"{show['base']}/blocking/scenes/{show['s1']}/beats", {"text": text, **extra}
    )


def test_staff_write_blocking_and_the_whole_company_reads_it(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    base = show["base"]
    chars = _chars(call, show)
    first = _beat(
        call,
        show,
        "LYS & HER ENT USR, X DSC",
        page="31",
        cue="Fair love, you faint with wandering",
        marks=[
            {"charId": chars["Hermia"], "x": 56, "y": 64},
            {"charId": chars["Lysander"], "x": 46, "y": 62},
        ],
    )
    third = _beat(call, show, "HER X SL to bank, sits", page="31")
    # Put one between them.
    second = _beat(call, show, "LYS looks around", afterBeatId=first["beatId"])

    # Cast and crew can read it, but not change it.
    for who in (MAYA, SAM):
        scene = call.ok(who, "GET", f"{base}/blocking/scenes/{show['s1']}")
        assert [b["beatId"] for b in scene["beats"]] == [first["beatId"], second["beatId"], third["beatId"]]
        assert scene["canEdit"] is False and scene["canNote"] is True
    assert call(MAYA, "POST", f"{base}/blocking/scenes/{show['s1']}/beats", {"text": "x"})[0] == 403
    assert call(MAYA, "PATCH", f"{base}/blocking/beats/{first['beatId']}", {"text": "x"})[0] == 403

    scene = call.ok(MAYA, "GET", f"{base}/blocking/scenes/{show['s1']}")
    hermia = next(c for c in scene["characters"] if c["name"] == "Hermia")
    assert hermia["mine"] is True and hermia["inScene"] is True
    bottom = next(c for c in scene["characters"] if c["name"] == "Bottom")
    assert bottom["inScene"] is False
    home = call.ok(MAYA, "GET", f"{base}/blocking")
    s1 = next(s for s in home["scenes"] if s["sceneId"] == show["s1"])
    assert (s1["beatCount"], s1["inScene"], s1["firstPage"], s1["changedCount"]) == (3, True, "31", 0)

    # A mark for a character not in the show is refused.
    assert (
        call(
            DIRECTOR,
            "PATCH",
            f"{base}/blocking/beats/{first['beatId']}",
            {"marks": [{"charId": "nope", "x": 1, "y": 1}]},
        )[0]
        == 400
    )

    # Moving beats.
    moved = call.ok(DIRECTOR, "POST", f"{base}/blocking/beats/{third['beatId']}/move", {"direction": "up"})
    assert [b["beatId"] for b in moved] == [first["beatId"], third["beatId"], second["beatId"]]


def test_changes_are_flagged_until_the_person_looks_again(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    base = show["base"]
    beat = _beat(call, show, "HER X SR to bank", page="31")
    scene_path = f"{base}/blocking/scenes/{show['s1']}"
    # First look: nothing is flagged (it's all new to her anyway).
    assert not any(b.get("isChanged") or b.get("isNew") for b in call.ok(MAYA, "GET", scene_path)["beats"])
    call.ok(MAYA, "POST", f"{scene_path}/seen")

    call.ok(DIRECTOR, "PATCH", f"{base}/blocking/beats/{beat['beatId']}", {"text": "HER X SL to bank, sits"})
    added = _beat(call, show, "LYS X SR, lies")
    home = call.ok(MAYA, "GET", f"{base}/blocking")
    assert next(s for s in home["scenes"] if s["sceneId"] == show["s1"])["changedCount"] == 2

    beats = {b["beatId"]: b for b in call.ok(MAYA, "GET", scene_path)["beats"]}
    assert beats[beat["beatId"]]["isChanged"] is True
    assert beats[beat["beatId"]]["prevText"] == "HER X SR to bank"
    assert beats[added["beatId"]]["isNew"] is True
    # Opening it again before marking it seen still shows the flags.
    assert any(b.get("isChanged") for b in call.ok(MAYA, "GET", scene_path)["beats"])
    # The director doesn't get flagged for their own edits.
    call.ok(DIRECTOR, "POST", f"{scene_path}/seen")
    call.ok(DIRECTOR, "PATCH", f"{base}/blocking/beats/{beat['beatId']}", {"cue": "Lie further off"})
    assert not any(b.get("isChanged") for b in call.ok(DIRECTOR, "GET", scene_path)["beats"])

    # Seen now: no flags next time.
    call.ok(MAYA, "POST", f"{scene_path}/seen")
    assert not any(b.get("isChanged") or b.get("isNew") for b in call.ok(MAYA, "GET", scene_path)["beats"])


def test_private_notes_and_suggestions_to_stage_management(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    base = show["base"]
    beat = _beat(call, show, "HER X SL to bank")
    note = call.ok(
        MAYA,
        "POST",
        f"{base}/blocking/my-notes",
        {"sceneId": show["s1"], "beatId": beat["beatId"], "text": "Sit on the second count"},
    )
    loose = call.ok(
        MAYA,
        "POST",
        f"{base}/blocking/my-notes",
        {"sceneId": show["s1"], "page": "32", "text": "Exit DSL after the kiss"},
    )

    # Private: nobody else sees them, staff included.
    assert [n["noteId"] for n in call.ok(MAYA, "GET", f"{base}/blocking/scenes/{show['s1']}")["myNotes"]] == [
        note["noteId"],
        loose["noteId"],
    ]
    staff_view = call.ok(DIRECTOR, "GET", f"{base}/blocking/scenes/{show['s1']}")
    assert staff_view["myNotes"] == [] and staff_view["suggestions"] == []
    assert call("jay@example.org", "DELETE", f"{base}/blocking/my-notes/{note['noteId']}")[0] == 404

    # Sending one to stage management.
    call.ok(MAYA, "POST", f"{base}/blocking/my-notes/{loose['noteId']}/send")
    assert call(MAYA, "POST", f"{base}/blocking/my-notes/{loose['noteId']}/send")[0] == 409
    assert call(MAYA, "PATCH", f"{base}/blocking/my-notes/{loose['noteId']}", {"text": "x"})[0] == 409
    home = call.ok(DIRECTOR, "GET", f"{base}/blocking")
    assert home["suggestionCount"] == 1
    suggestion = call.ok(DIRECTOR, "GET", f"{base}/blocking/scenes/{show['s1']}")["suggestions"][0]
    assert suggestion["fromName"] == "Maya Chen" and suggestion["text"] == "Exit DSL after the kiss"
    assert call(MAYA, "POST", f"{base}/blocking/suggestions/{loose['noteId']}", {"action": "add"})[0] == 403

    done = call.ok(DIRECTOR, "POST", f"{base}/blocking/suggestions/{loose['noteId']}", {"action": "add"})
    assert done["beat"]["text"] == "Exit DSL after the kiss" and done["beat"]["page"] == "32"
    assert done["note"]["handledAs"] == "added"
    assert (
        call(DIRECTOR, "POST", f"{base}/blocking/suggestions/{loose['noteId']}", {"action": "dismiss"})[0]
        == 409
    )
    assert call.ok(DIRECTOR, "GET", f"{base}/blocking")["suggestionCount"] == 0
    mine = {n["noteId"]: n for n in call.ok(MAYA, "GET", f"{base}/blocking/scenes/{show['s1']}")["myNotes"]}
    assert mine[loose["noteId"]]["handledAs"] == "added"

    # Taking one back before staff get to it.
    call.ok(MAYA, "POST", f"{base}/blocking/my-notes/{note['noteId']}/send")
    back = call.ok(MAYA, "POST", f"{base}/blocking/my-notes/{note['noteId']}/unsend")
    assert "sentAt" not in back
    assert call.ok(DIRECTOR, "GET", f"{base}/blocking")["suggestionCount"] == 0

    # Deleting the beat keeps the note, on the scene.
    call.ok(DIRECTOR, "DELETE", f"{base}/blocking/beats/{beat['beatId']}")
    mine = {n["noteId"]: n for n in call.ok(MAYA, "GET", f"{base}/blocking/scenes/{show['s1']}")["myNotes"]}
    assert "beatId" not in mine[note["noteId"]]


def test_beat_photos(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    base = show["base"]
    status, photo = call.upload(DIRECTOR, f"{base}/photos", JPEG)
    assert status == 201
    beat = _beat(call, show, "Tableau", photoIds=[photo["photoId"]])
    scene = call.ok(MAYA, "GET", f"{base}/blocking/scenes/{show['s1']}")
    assert [p["photoId"] for p in scene["beats"][0]["photos"]] == [photo["photoId"]]
    call.ok(DIRECTOR, "PATCH", f"{base}/blocking/beats/{beat['beatId']}", {"photoIds": []})
    assert call.ok(MAYA, "GET", f"{base}/blocking/scenes/{show['s1']}")["beats"][0].get("photos", []) == []


def test_notebook_mixes_released_notes_with_your_own(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    base = show["base"]
    made = call.ok(DIRECTOR, "POST", f"{base}/notes", {"date": "2026-11-25", "title": "Run of Act I"})
    call.ok(
        DIRECTOR,
        "POST",
        f"{base}/notes/{made['setId']}/notes",
        {"notes": [{"actorId": show["maya"], "kind": "dropped", "page": "3", "scriptText": "O hell!"}]},
    )
    # Her own notes, whether or not stage management takes any.
    mine = call.ok(
        MAYA,
        "POST",
        f"{base}/notebook",
        {
            "date": "2026-11-25",
            "kind": "line",
            "page": "4",
            "scriptText": "Do not say so",
            "saidText": "Don't say so",
        },
    )
    call.ok(
        MAYA,
        "POST",
        f"{base}/notebook",
        {"date": "2026-11-24", "kind": "rehearsal", "comment": "Bring knee pads"},
    )
    assert call(MAYA, "POST", f"{base}/notebook", {"date": "2026-11-24", "kind": "rehearsal"})[0] == 400

    # Drafts don't show up.
    book = call.ok(MAYA, "GET", f"{base}/notebook")
    assert [d["date"] for d in book["days"]] == ["2026-11-25", "2026-11-24"]
    assert [e["source"] for e in book["days"][0]["entries"]] == ["mine"]

    call.ok(DIRECTOR, "POST", f"{base}/notes/{made['setId']}/release")
    book = call.ok(MAYA, "GET", f"{base}/notebook")
    first = book["days"][0]
    assert first["titles"] == ["Run of Act I"]
    assert [(e["source"], e.get("isNew", False)) for e in first["entries"]] == [
        ("staff", True),
        ("mine", False),
    ]
    assert book["newCount"] == 1
    # Showing it counts as opened, for stage management.
    actors = call.ok(DIRECTOR, "GET", f"{base}/notes/{made['setId']}")["actors"]
    assert actors[0]["openedAt"]
    assert call.ok(MAYA, "GET", f"{base}/notebook")["newCount"] == 0

    # Private to her.
    assert call.ok("jay@example.org", "GET", f"{base}/notebook")["days"] == []
    assert call.ok(DIRECTOR, "GET", f"{base}/notebook")["days"] == []
    assert call("jay@example.org", "PATCH", f"{base}/notebook/{mine['noteId']}", {"comment": "x"})[0] == 404
    edited = call.ok(MAYA, "PATCH", f"{base}/notebook/{mine['noteId']}", {"comment": "Twice in a row"})
    assert edited["comment"] == "Twice in a row" and edited["scriptText"] == "Do not say so"
    call.ok(MAYA, "DELETE", f"{base}/notebook/{mine['noteId']}")
    assert len(call.ok(MAYA, "GET", f"{base}/notebook")["days"][0]["entries"]) == 1
