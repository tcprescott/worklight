"""Runs the API on your machine with no AWS account: moto's in-memory DynamoDB, an outbox instead of SES,
and a stand-in for Cognito sign-in. Data resets when it stops.

    uv run python dev/devserver.py            # API on http://localhost:8787, seeded with the sample show
    cd web && npm run dev:local               # web app on http://localhost:5173 using it

Sign in as anyone in the sample data (jordan@example.org directs, maya@example.org plays Hermia). Sign-in
links and every other email land in the outbox at http://localhost:8787/api/dev/outbox.

Push notifications are real: turn them on under Account in Chrome, Edge or Firefox and they arrive on this
computer. Each push also shows in the outbox. The VAPID key is kept in dev/.vapid.pem across restarts.
"""

import argparse
import base64
import json
import os
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import boto3
import uvicorn
from fastapi import FastAPI, HTTPException, Response
from moto import mock_aws
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parent))

from seed import seed  # noqa: E402

from places_please import clock  # noqa: E402
from places_please.app import create_app  # noqa: E402
from places_please.keys import normalize_email  # noqa: E402
from places_please.localdb import create_table  # noqa: E402
from places_please.mailer import Email  # noqa: E402
from places_please.models import PushDevice  # noqa: E402
from places_please.photos import MemoryPhotos  # noqa: E402
from places_please.push import Pusher, PushMessage, WebPushChannel  # noqa: E402
from places_please.safety_store import SafetyStore, create_safety_table  # noqa: E402
from places_please.services.base import Ctx  # noqa: E402
from places_please.services.shows import invite_sign_in_ok  # noqa: E402
from places_please.store import DynamoStore  # noqa: E402
from places_please.webpush import SendResult, VapidKey, WebPushSender  # noqa: E402

VAPID_FILE = Path(__file__).resolve().parent / ".vapid.pem"


class Outbox:
    def __init__(self) -> None:
        self.sent: list[Email] = []

    def send(self, email: Email) -> None:
        self.sent.append(email)
        print(f"\n[email to {email.to}] {email.subject}\n{email.text}\n", flush=True)


class DevPush(WebPushChannel):
    """Sends real web pushes, and copies each one into the outbox so it's visible without a browser."""

    def __init__(self, outbox: Outbox) -> None:
        if not VAPID_FILE.exists():
            VAPID_FILE.write_text(VapidKey.generate().to_pem())
        super().__init__(WebPushSender(VapidKey.from_pem(VAPID_FILE.read_text()), "mailto:dev@example.org"))
        self.outbox = outbox

    def deliver(self, device: PushDevice, message: PushMessage) -> SendResult:
        result = super().deliver(device, message)
        self.outbox.send(
            Email(
                to=f"push: {device.label or device.device_id} ({result})",
                subject=message.title,
                text=f"{message.body}\n\n{message.url}",
                html="",
            )
        )
        return result


class DevAuth:
    """ASGI middleware: turns "Authorization: Bearer dev.<base64 email>" into the JWT claims API Gateway
    would pass, so the app's real sign-in check runs unchanged."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            headers = dict(scope.get("headers") or [])
            auth = headers.get(b"authorization", b"").decode()
            claims: dict[str, str] = {}
            if auth.startswith("Bearer dev."):
                email = base64.urlsafe_b64decode(auth.removeprefix("Bearer dev.") + "==").decode()
                claims = {"email": normalize_email(email), "email_verified": "true"}
            scope["aws.event"] = {"requestContext": {"authorizer": {"jwt": {"claims": claims}}}}
        await self.app(scope, receive, send)


class EmailBody(BaseModel):
    email: str
    next: str = "/"


class TokenBody(BaseModel):
    token: str


def build(seeded: bool, app_url: str) -> Any:
    client = boto3.client("dynamodb", region_name="us-east-1")
    create_table(client)
    create_safety_table(client)
    outbox = Outbox()
    photos = MemoryPhotos()
    ctx = Ctx(
        store=DynamoStore("places-please", client),
        mailer=outbox,
        app_url=app_url,
        photos=photos,
        push=Pusher([DevPush(outbox)]),
        safety=SafetyStore("places-please-safety", client),
    )
    if seeded:
        seed(ctx)
    app: FastAPI = create_app(ctx)

    @app.get("/api/dev/photos/{key:path}")
    def get_photo(key: str) -> Response:
        """Stands in for the photo bucket's presigned links."""
        if key not in photos.files:
            raise HTTPException(404, "No such photo")
        data, content_type = photos.files[key]
        return Response(data, media_type=content_type)

    @app.get("/api/dev/outbox")
    def get_outbox() -> list[dict[str, str]]:
        return [asdict(e) for e in reversed(outbox.sent)]

    @app.post("/api/dev/magic-link")
    def magic_link(body: EmailBody) -> dict[str, str]:
        """Stands in for Cognito's custom auth: "emails" a link that signs in as this address."""
        email = normalize_email(body.email)
        url = f"{app_url}/auth/magic?{urlencode({'email': email, 'code': 'dev', 'next': body.next})}"
        outbox.send(
            Email(to=email, subject="Your Places, Please sign-in link", text=f"Sign in:\n\n{url}", html=url)
        )
        return {"step": "email-sent"}

    @app.post("/api/dev/invite-sign-in")
    def invite_sign_in(body: TokenBody) -> dict[str, str]:
        invite = ctx.store.get_invite(body.token)
        if not invite or not invite_sign_in_ok(ctx.store, invite.email, body.token):
            raise HTTPException(404, "This invite has expired or was already used")
        return {"email": invite.email}

    return DevAuth(app)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--empty", action="store_true", help="start with no sample data")
    parser.add_argument("--today", help="pretend it's this date (YYYY-MM-DD), e.g. to see a rehearsal week")
    parser.add_argument(
        "--now", help="pretend it's this time on that date in the show's zone (HH:MM, Chicago)"
    )
    parser.add_argument(
        "--app-url", default="http://localhost:5173", help="the web app's URL, for emailed links"
    )
    args = parser.parse_args()
    if args.today:
        pinned = date.fromisoformat(args.today)
        clock.today = lambda: pinned  # type: ignore[assignment]
        if args.now:
            from datetime import datetime
            from zoneinfo import ZoneInfo

            moment = datetime.fromisoformat(f"{args.today}T{args.now}").replace(
                tzinfo=ZoneInfo("America/Chicago")
            )
            clock.now = lambda: moment  # type: ignore[assignment]
    for key, value in {
        "AWS_DEFAULT_REGION": "us-east-1",
        "AWS_ACCESS_KEY_ID": "dev",
        "AWS_SECRET_ACCESS_KEY": "dev",
    }.items():
        os.environ.setdefault(key, value)
    with mock_aws():
        app = build(not args.empty, args.app_url.rstrip("/"))
        print(
            json.dumps(
                {
                    "api": f"http://localhost:{args.port}",
                    "outbox": f"http://localhost:{args.port}/api/dev/outbox",
                }
            )
        )
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
