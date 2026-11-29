import json
from typing import Any

from mangum import Mangum

from places_please.app import create_app
from places_please.photos import MemoryPhotos
from places_please.push import Pusher
from places_please.safety_store import SafetyStore
from places_please.services.base import Ctx
from places_please.store import DynamoStore
from tests.fakes import FakeMailer, FakePayments, FakePush, FakeSignIns


class Client:
    """Calls the app the way API Gateway does: an HTTP API v2 event with the verified JWT claims."""

    def __init__(self, store: DynamoStore, mailer: FakeMailer, push: FakePush | None = None) -> None:
        self.photos = MemoryPhotos()
        self.sign_ins = FakeSignIns()
        self.payments = FakePayments()
        self.ctx = Ctx(
            store=store,
            mailer=mailer,
            app_url="https://places-please.test",
            photos=self.photos,
            push=Pusher([push] if push else []),
            safety=SafetyStore("places-please-safety", store.db),
            sign_ins=self.sign_ins,
            payments=self.payments,
        )
        self.handler = Mangum(create_app(self.ctx), lifespan="off")

    def __call__(
        self,
        email: str | None,
        method: str,
        path: str,
        body: Any = None,
        *,
        verified: bool = True,
        raw_body: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, Any]:
        path, _, query = path.partition("?")
        claims = {"email": email, "email_verified": "true" if verified else "false"} if email else {}
        event = {
            "version": "2.0",
            "routeKey": "$default",
            "rawPath": path,
            "rawQueryString": query,
            "headers": {
                "content-type": "application/json",
                "accept": "application/json, text/event-stream",
                "host": "places-please.test",
                **(headers or {}),
            },
            "requestContext": {
                "http": {
                    "method": method,
                    "path": path,
                    "protocol": "HTTP/1.1",
                    "sourceIp": "203.0.113.1",
                    "userAgent": "pytest",
                },
                "authorizer": {"jwt": {"claims": claims, "scopes": []}},
                "domainName": "places-please.test",
                "stage": "$default",
            },
            "body": raw_body if raw_body is not None else (None if body is None else json.dumps(body)),
            "isBase64Encoded": getattr(self, "_binary", None) is not None,
        }
        res = self.handler(event, None)
        if not res.get("body"):
            return res["statusCode"], None
        if "json" not in res["headers"].get("content-type", ""):
            return res["statusCode"], res["body"]
        return res["statusCode"], json.loads(res["body"])

    def upload(self, email: str, path: str, data: bytes, content_type: str = "image/jpeg") -> tuple[int, Any]:
        """POSTs raw bytes the way API Gateway passes a binary body: base64 with isBase64Encoded."""
        import base64

        event_body = base64.b64encode(data).decode()
        self._binary = (event_body, content_type)
        try:
            return self(email, "POST", path, raw_body=event_body, headers={"content-type": content_type})
        finally:
            self._binary = None

    def ok(self, email: str, method: str, path: str, body: Any = None) -> Any:
        status, data = self(email, method, path, body)
        assert 200 <= status < 300, (status, data)
        return data


DIRECTOR = "director@example.org"


def set_up_show(call: Client, director: str = DIRECTOR, **settings: Any) -> tuple[str, str]:
    theater = call.ok(director, "POST", "/api/theaters", {"name": "Riverside Players"})
    show = call.ok(
        director,
        "POST",
        f"/api/theaters/{theater['theaterId']}/shows",
        {
            "name": "Our Town",
            "timezone": "America/Chicago",
            "startDate": "2026-11-02",
            "endDate": "2027-01-17",
            **settings,
        },
    )
    return theater["theaterId"], show["showId"]


def invite(
    call: Client,
    mailer: FakeMailer,
    show_id: str,
    email: str,
    role: str = "cast",
    sender: str = DIRECTOR,
    **extra: Any,
) -> tuple[str, str]:
    """Invites someone and returns (userId, invite token)."""
    sent = call.ok(sender, "POST", f"/api/shows/{show_id}/invites", {"email": email, "role": role, **extra})
    return sent["userId"], mailer.last_link().split("/join/")[1]


def join(call: Client, mailer: FakeMailer, show_id: str, email: str, role: str = "cast", **extra: Any) -> str:
    user_id, token = invite(call, mailer, show_id, email, role, **extra)
    call.ok(email, "POST", f"/api/invites/{token}/accept")
    return user_id
