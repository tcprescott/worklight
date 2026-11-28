import json
from typing import Any

import pytest

from places_please import usage
from tests.client import DIRECTOR, Client, set_up_show


@pytest.fixture
def records(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    monkeypatch.setattr(usage, "write", lambda line: out.append(json.loads(line)))
    return out


def requests(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in records if r["usage"] == "request"]


def events(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in records if r["usage"] == "event"]


class TestRequestLog:
    def test_logs_route_template_status_and_caller(self, call: Client, records: list[dict[str, Any]]) -> None:
        theater_id, show_id = set_up_show(call)
        me = call.ok(DIRECTOR, "GET", "/api/me")
        records.clear()
        call.ok(DIRECTOR, "GET", f"/api/shows/{show_id}")
        [r] = requests(records)
        assert r["method"] == "GET"
        assert r["route"] == "/api/shows/{show_id}"
        assert r["status"] == 200
        assert r["via"] == "app"
        assert r["user"] == me["user"]["userId"]
        assert r["show"] == show_id
        assert isinstance(r["ms"], float)
        # The raw path (with its ids) is never logged; only the template.
        assert show_id not in r["route"]
        assert "theater" not in r or r["theater"] == theater_id

    def test_logs_failures_and_unknown_routes(self, call: Client, records: list[dict[str, Any]]) -> None:
        call(DIRECTOR, "GET", "/api/shows/nope")
        call(DIRECTOR, "GET", "/api/no-such-thing")
        first, second = requests(records)
        assert first["status"] == 404 and first["route"] == "/api/shows/{show_id}"
        assert second["status"] == 404 and second["route"] == "unmatched"

    def test_logs_signed_out_calls_without_a_user(self, call: Client, records: list[dict[str, Any]]) -> None:
        call(None, "GET", "/api/me")
        [r] = requests(records)
        assert r["status"] == 401
        assert "user" not in r

    def test_names_the_door_a_call_came_through(self) -> None:
        assert usage.via_for("/api/shows/x") == "app"
        assert usage.via_for("/api/v1/shows/x") == "api_key"
        assert usage.via_for("/api/graphql") == "graphql"
        assert usage.via_for("/mcp") == "mcp"


class TestEvents:
    def batch(self, **extra: Any) -> dict[str, Any]:
        return {
            "session": "tab1",
            "events": [
                {"name": "screen", "screen": "/shows/:show/schedule", "showId": "s1", "role": "staff"},
                {"name": "schedule_published", "showId": "s1", "role": "staff", "props": {"calls": 4}},
            ],
            **extra,
        }

    def test_records_screens_and_actions(self, call: Client, records: list[dict[str, Any]]) -> None:
        me = call.ok(DIRECTOR, "GET", "/api/me")
        records.clear()
        status, _ = call(DIRECTOR, "POST", "/api/events", self.batch())
        assert status == 204
        screen, action = events(records)
        assert screen["name"] == "screen" and screen["screen"] == "/shows/:show/schedule"
        assert screen["user"] == me["user"]["userId"] and screen["show"] == "s1" and screen["role"] == "staff"
        assert screen["session"] == "tab1"
        assert action["name"] == "schedule_published" and action["props"] == {"calls": 4}
        # Posting events isn't itself logged as a request.
        assert requests(records) == []

    def test_drops_events_for_people_who_turned_analytics_off(
        self, call: Client, records: list[dict[str, Any]]
    ) -> None:
        user = call.ok(DIRECTOR, "PATCH", "/api/me", {"analytics": False})
        assert user["analytics"] is False
        records.clear()
        assert call(DIRECTOR, "POST", "/api/events", self.batch())[0] == 204
        assert events(records) == []
        # Request logs still run.
        call.ok(DIRECTOR, "GET", "/api/me")
        assert len(requests(records)) == 1

    def test_turning_analytics_off_keeps_name_and_prefs(self, call: Client) -> None:
        call.ok(DIRECTOR, "PATCH", "/api/me", {"name": "Jordan"})
        call.ok(DIRECTOR, "PATCH", "/api/me", {"analytics": False})
        me = call.ok(DIRECTOR, "GET", "/api/me")
        assert me["user"]["name"] == "Jordan"
        assert me["user"]["analytics"] is False
        assert me["user"]["prefs"]["emailReminders"] is True
        call.ok(DIRECTOR, "PATCH", "/api/me", {"name": "Jo"})
        assert call.ok(DIRECTOR, "GET", "/api/me")["user"]["analytics"] is False

    @pytest.mark.parametrize(
        "event",
        [
            {"name": "Has Spaces"},
            {"name": "x" * 49},
            {"name": "ok", "screen": "x" * 121},
            {"name": "ok", "props": {f"k{i}": i for i in range(11)}},
            {"name": "ok", "props": {"note": "x" * 65}},
        ],
    )
    def test_rejects_malformed_events(
        self, call: Client, records: list[dict[str, Any]], event: dict[str, Any]
    ) -> None:
        assert call(DIRECTOR, "POST", "/api/events", {"events": [event]})[0] == 400
        assert events(records) == []

    def test_rejects_oversized_batches(self, call: Client) -> None:
        body = {"events": [{"name": "screen"}] * 51}
        assert call(DIRECTOR, "POST", "/api/events", body)[0] == 400

    def test_requires_sign_in(self, call: Client) -> None:
        assert call(None, "POST", "/api/events", self.batch())[0] == 401

    def test_not_open_to_api_keys(self, call: Client) -> None:
        assert call(None, "POST", "/api/v1/events", self.batch())[0] in (401, 403, 404)
