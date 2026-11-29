"""Per-company feature switches (services/features.py), with the real defaults rather than everything on."""

from typing import Any

import pytest

from places_please.services import features
from tests.client import DIRECTOR, Client, join, set_up_show
from tests.fakes import FakeMailer
from tests.test_auditions import _auditions

pytestmark = pytest.mark.feature_defaults


def _switches(call: Client, theater_id: str) -> dict[str, dict[str, Any]]:
    return {s["name"]: s for s in call.ok(DIRECTOR, "GET", f"/api/theaters/{theater_id}/features")}


def test_defaults_and_switching(call: Client, mailer: FakeMailer) -> None:
    theater_id, show_id = set_up_show(call)
    switches = _switches(call, theater_id)
    on = {n for n, s in switches.items() if s["on"]}
    assert on == {"auditions", "line_notes"}
    assert switches["integrations"]["group"] == "advanced"
    assert call.ok(DIRECTOR, "GET", f"/api/shows/{show_id}")["features"] == ["auditions", "line_notes"]
    assert call.ok(DIRECTOR, "GET", f"/api/theaters/{theater_id}")["features"] == ["auditions", "line_notes"]

    # An off feature's routes are refused, for the show and the company alike.
    status, err = call(DIRECTOR, "GET", f"/api/shows/{show_id}/strike")
    assert status == 403 and "Strike checklist is switched off" in err["error"]
    assert call(DIRECTOR, "GET", f"/api/theaters/{theater_id}/stock")[0] == 403
    assert call(DIRECTOR, "GET", f"/api/shows/{show_id}/notes")[0] == 200

    # Only company admins switch things; unknown names are refused.
    join(call, mailer, show_id, "maya@example.org")
    assert (
        call("maya@example.org", "PATCH", f"/api/theaters/{theater_id}/features", {"strike": True})[0] == 403
    )
    assert call(DIRECTOR, "PATCH", f"/api/theaters/{theater_id}/features", {"nope": True})[0] == 400

    after = call.ok(
        DIRECTOR, "PATCH", f"/api/theaters/{theater_id}/features", {"strike": True, "line_notes": False}
    )
    assert {s["name"] for s in after if s["on"]} == {"auditions", "strike"}
    assert call(DIRECTOR, "GET", f"/api/shows/{show_id}/strike")[0] == 200
    assert call(DIRECTOR, "GET", f"/api/shows/{show_id}/notes")[0] == 403
    assert call.ok("maya@example.org", "GET", f"/api/shows/{show_id}")["features"] == ["auditions", "strike"]


def test_switching_off_keeps_the_data(call: Client) -> None:
    theater_id, show_id = set_up_show(call)
    url = f"/api/theaters/{theater_id}/features"
    call.ok(DIRECTOR, "PATCH", url, {"strike": True})
    call.ok(DIRECTOR, "POST", f"/api/shows/{show_id}/strike/tasks", {"area": "Set", "text": "Flats down"})
    call.ok(DIRECTOR, "PATCH", url, {"strike": False})
    assert call(DIRECTOR, "GET", f"/api/shows/{show_id}/strike")[0] == 403
    call.ok(DIRECTOR, "PATCH", url, {"strike": True})
    tasks = call.ok(DIRECTOR, "GET", f"/api/shows/{show_id}/strike")["tasks"]
    assert [t["text"] for t in tasks] == ["Flats down"]


def test_audition_link_closes_with_the_switch(call: Client) -> None:
    a = _auditions(call)
    assert call(None, "GET", f"/api/public/auditions/{a['token']}")[0] == 200
    theater_id = call.ok(DIRECTOR, "GET", a["base"])["show"]["theaterId"]
    call.ok(DIRECTOR, "PATCH", f"/api/theaters/{theater_id}/features", {"auditions": False})
    assert call(None, "GET", f"/api/public/auditions/{a['token']}")[0] == 404


def test_integrations_switch(call: Client) -> None:
    theater_id, show_id = set_up_show(call)
    keys = f"/api/theaters/{theater_id}/api-keys"
    status, err = call(DIRECTOR, "POST", keys, {"name": "Board script", "scope": "read"})
    assert status == 403 and "Integrations" in err["error"]
    assert call.ok(DIRECTOR, "GET", "/api/me")["integrations"] is False

    call.ok(DIRECTOR, "PATCH", f"/api/theaters/{theater_id}/features", {"integrations": True})
    secret = call.ok(DIRECTOR, "POST", keys, {"name": "Board script", "scope": "read"})["secret"]
    auth = {"authorization": f"Bearer {secret}"}
    assert call.ok(DIRECTOR, "GET", "/api/me")["integrations"] is True
    assert call(None, "GET", f"/api/v1/shows/{show_id}/breakdown", headers=auth)[0] == 200

    # Turning it off again stops existing keys everywhere: /api/v1, GraphQL and MCP.
    call.ok(DIRECTOR, "PATCH", f"/api/theaters/{theater_id}/features", {"integrations": False})
    assert call(None, "GET", f"/api/v1/shows/{show_id}/breakdown", headers=auth)[0] == 403
    assert call(None, "POST", "/api/graphql", {"query": "{ theater { name } }"}, headers=auth)[0] == 403
    rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    assert call(None, "POST", "/mcp", rpc, headers=auth)[0] == 403


def test_feature_tools_follow_the_switch(call: Client) -> None:
    theater_id, show_id = set_up_show(call)
    url = f"/api/theaters/{theater_id}/features"
    call.ok(DIRECTOR, "PATCH", url, {"integrations": True})
    secret = call.ok(
        DIRECTOR, "POST", f"/api/theaters/{theater_id}/api-keys", {"name": "x", "scope": "read"}
    )["secret"]
    auth = {"authorization": f"Bearer {secret}"}

    def gql_strike() -> Any:
        query = "query($s: ID!) { strikeChecklist(showId: $s) { text } }"
        return call(
            None, "POST", "/api/graphql", {"query": query, "variables": {"s": show_id}}, headers=auth
        )[1]

    def mcp_strike() -> Any:
        params = {"name": "get_strike_checklist", "arguments": {"show_id": show_id}}
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}
        return call(None, "POST", "/mcp", body, headers=auth)[1]["result"]

    assert "switched off" in gql_strike()["errors"][0]["message"]
    assert mcp_strike()["isError"] and "switched off" in mcp_strike()["content"][0]["text"]
    call.ok(DIRECTOR, "PATCH", url, {"strike": True})
    assert gql_strike()["data"] == {"strikeChecklist": []}
    assert not mcp_strike().get("isError")


def test_a_switch_limited_to_a_plan(call: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    toggle = features.toggles()["strike"]
    monkeypatch.setitem(
        features._TOGGLES, "strike", features.Toggle(**{**toggle.__dict__, "plans": ("paid",)})
    )
    theater_id, show_id = set_up_show(call)
    switch = _switches(call, theater_id)["strike"]
    assert switch["available"] is False and switch["on"] is False
    status, err = call(DIRECTOR, "PATCH", f"/api/theaters/{theater_id}/features", {"strike": True})
    assert status == 403 and "plan" in err["error"]
    status, err = call(DIRECTOR, "GET", f"/api/shows/{show_id}/strike")
    assert status == 403 and "plan" in err["error"]
