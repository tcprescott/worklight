from datetime import UTC, datetime
from typing import Any

import pytest

from places_please import clock
from places_please.services.base import Ctx
from places_please.services.notify import send_reminders
from places_please.store import DynamoStore
from tests.client import DIRECTOR, Client
from tests.fakes import FakeMailer
from tests.test_schedule import _show

MAYA = "maya@example.org"


def _board(call: Client, show: dict[str, Any], who: str = DIRECTOR) -> Any:
    return call.ok(who, "GET", f"{show['base']}/readiness")


def _scene(board: Any, scene_id: str) -> Any:
    return next(s for s in board["scenes"] if s["sceneId"] == scene_id)


def test_board_starts_from_the_play_preset_and_staff_tick_scenes(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    board = _board(call, show)
    assert [i["itemId"] for i in board["items"]] == ["blocked", "offbook", "polished"]
    assert board["canEdit"] is True and len(board["scenes"]) == 2

    mark = f"{show['base']}/readiness/scenes/{show['s1']}"
    scene = call.ok(DIRECTOR, "PUT", f"{mark}/blocked", {"state": "done"})
    assert scene["done"] == ["blocked"]
    call.ok(DIRECTOR, "PUT", f"{mark}/polished", {"state": "not_needed"})
    scene = call.ok(DIRECTOR, "PUT", f"{mark}/blocked", {"state": "todo"})
    assert scene.get("done", []) == [] and scene["notNeeded"] == ["polished"]
    assert call(DIRECTOR, "PUT", f"{mark}/nonsense", {"state": "done"})[0] == 404

    # Cast see the whole board, with their own scenes marked, but can't change it.
    seen = _board(call, show, MAYA)
    assert seen["canEdit"] is False
    assert _scene(seen, show["s1"])["mine"] is True and _scene(seen, show["s2"])["mine"] is False
    assert call(MAYA, "PUT", f"{mark}/blocked", {"state": "done"})[0] == 403


def test_checklist_presets_and_custom_items(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    url = f"{show['base']}/readiness/checklist"
    board = call.ok(DIRECTOR, "PUT", url, {"preset": "musical"})
    assert [i["label"] for i in board["items"]] == ["Blocked", "Off-book", "Music", "Choreo", "Polished"]

    items = [
        {"itemId": "offbook", "label": "Lines", "short": "Lines"},
        {"label": "Fight call", "short": "Fight"},
    ]
    board = call.ok(DIRECTOR, "PUT", url, {"items": items})
    assert [i["label"] for i in board["items"]] == ["Lines", "Fight call"]
    assert board["items"][1]["itemId"]

    status, err = call(DIRECTOR, "PUT", url, {"items": items[1:]})
    assert status == 400 and "off-book" in err["error"]
    assert call(MAYA, "PUT", url, {"preset": "play"})[0] == 403


def test_off_book_milestones_set_scene_dates(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    base = show["base"]
    act = call.ok(DIRECTOR, "GET", f"{base}/breakdown")["acts"][0]["actId"]
    # The show-wide date from settings covers scenes no milestone does.
    call.ok(DIRECTOR, "PATCH", base, {"offBookDate": "2026-11-20"})
    assert _scene(_board(call, show), show["s2"])["offBookDate"] == "2026-11-20"

    made = call.ok(
        DIRECTOR,
        "POST",
        f"{base}/milestones",
        {"title": "Act 1 off-book", "date": "2026-11-06", "itemId": "offbook", "actIds": [act]},
    )
    call.ok(DIRECTOR, "POST", f"{base}/milestones", {"title": "Stumble-through", "date": "2026-11-14"})
    board = _board(call, show)
    s1 = _scene(board, show["s1"])
    assert s1["offBookDate"] == "2026-11-06" and s1["offBookState"] == "due"
    assert board["acts"][0]["offBookDate"] == "2026-11-06"
    act1 = board["milestones"][0]
    assert act1["coveredSceneIds"] == [show["s1"], show["s2"]] and act1["doneCount"] == 0
    assert act1["state"] == "due" and board["milestones"][1]["state"] == "later"

    # Maya (in 1.1 only) sees her own date.
    mine = _board(call, show, MAYA)["myOffBook"]
    assert mine == [
        {"date": "2026-11-06", "sceneIds": [show["s1"]], "labels": ["1.1 Theseus's palace"], "state": "due"}
    ]

    for s in ("s1", "s2"):
        call.ok(DIRECTOR, "PUT", f"{base}/readiness/scenes/{show[s]}/offbook", {"state": "done"})
    board = _board(call, show)
    assert board["milestones"][0]["state"] == "done" and board["milestones"][0]["doneCount"] == 2
    assert _board(call, show, MAYA)["myOffBook"] == []

    # Scenes need an item to track; unknown acts are refused; deleting works.
    bad = {"title": "x", "date": "2026-11-06", "actIds": [act]}
    assert call(DIRECTOR, "POST", f"{base}/milestones", bad)[0] == 400
    moved = call.ok(DIRECTOR, "PATCH", f"{base}/milestones/{made['milestoneId']}", {"date": "2026-11-09"})
    assert moved["date"] == "2026-11-09"
    assert call(DIRECTOR, "DELETE", f"{base}/milestones/{made['milestoneId']}")[0] == 204
    assert len(_board(call, show)["milestones"]) == 1


def test_call_goals_tick_the_board_and_carry_over(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    base = show["base"]
    monday = call.ok(DIRECTOR, "POST", f"{base}/schedule/2026-11-09/scenes", {"sceneId": show["s1"]})[
        "callId"
    ]
    tuesday = call.ok(DIRECTOR, "POST", f"{base}/schedule/2026-11-10/scenes", {"sceneId": show["s2"]})[
        "callId"
    ]
    goals = f"{base}/calls/{monday}/goals"

    block = call.ok(
        DIRECTOR, "POST", goals, {"text": "Block 1.1", "sceneId": show["s1"], "itemId": "blocked"}
    )
    assert block["ticksLabel"] == "1.1 Blocked"
    run = call.ok(DIRECTOR, "POST", goals, {"text": "Run 1.2"})
    assert call(DIRECTOR, "POST", goals, {"text": "Half", "sceneId": show["s1"]})[0] == 400

    done = call.ok(DIRECTOR, "PATCH", f"{goals}/{block['goalId']}", {"done": True})
    assert done["doneAt"] and done["doneBy"]
    assert _scene(_board(call, show), show["s1"])["done"] == ["blocked"]

    # Cast can't see goals on an unpublished call; once published they can read them.
    assert call(MAYA, "GET", goals)[0] == 404
    call.ok(DIRECTOR, "POST", f"{base}/schedule/publish", {"from": "2026-11-09", "to": "2026-11-15"})
    seen = call.ok(MAYA, "GET", goals)
    assert [g["text"] for g in seen["goals"]] == ["Block 1.1", "Run 1.2"] and seen["canEdit"] is False
    assert call(MAYA, "PATCH", f"{goals}/{run['goalId']}", {"done": True})[0] == 403

    # An unfinished goal carries over to the next call.
    call.ok(DIRECTOR, "PATCH", f"{goals}/{run['goalId']}", {"callId": tuesday})
    assert [g["text"] for g in call.ok(DIRECTOR, "GET", goals)["goals"]] == ["Block 1.1"]
    later = call.ok(DIRECTOR, "GET", f"{base}/calls/{tuesday}/goals")["goals"]
    assert [g["text"] for g in later] == ["Run 1.2"]
    assert call(DIRECTOR, "DELETE", f"{base}/calls/{tuesday}/goals/{run['goalId']}")[0] == 204


def test_call_reminder_mentions_an_off_book_date_within_a_week(
    call: Client, mailer: FakeMailer, store: DynamoStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    show = _show(call, mailer)
    base = show["base"]
    call.ok(
        DIRECTOR,
        "POST",
        f"{base}/milestones",
        {"title": "1.1 off-book", "date": "2026-11-13", "itemId": "offbook", "sceneIds": [show["s1"]]},
    )
    call.ok(DIRECTOR, "POST", f"{base}/schedule/2026-11-09/scenes", {"sceneId": show["s1"]})
    call.ok(DIRECTOR, "POST", f"{base}/schedule/publish", {"from": "2026-11-09", "to": "2026-11-15"})
    ctx = Ctx(store=store, mailer=mailer, app_url="https://places-please.test")
    mailer.sent.clear()
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 11, 9, 1, 30, tzinfo=UTC))
    assert send_reminders(ctx) == 2
    by_person = {e.to: e.text for e in mailer.sent}
    assert "Off-book for 1.1 by Friday, November 13." in by_person[MAYA]
    assert "Off-book" not in by_person.get("george@example.org", "")
