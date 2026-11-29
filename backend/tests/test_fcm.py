import base64
import json
import urllib.parse

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from places_please.fcm import GOOGLE_TOKEN_URL, FcmSender, ServiceAccount, fcm_message
from places_please.models import PushDevice
from places_please.push import PushMessage
from tests.client import Client
from tests.fakes import FakeNative, FakePush

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ACCOUNT_JSON = json.dumps(
    {
        "type": "service_account",
        "project_id": "demo-project",
        "client_email": "push@demo-project.iam.gserviceaccount.com",
        "private_key": KEY.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        ).decode(),
    }
)
TOKEN = "fcm-token-" + "x" * 140
MESSAGE = PushMessage(
    title="Our Town", body="Tomorrow 7:00 PM", url="https://pp.test/shows/s1/calls", tag="call-1"
)


def device(token: str | None = TOKEN) -> PushDevice:
    return PushDevice(
        device_id="d1",
        user_id="u1",
        kind="native",
        token=token,
        platform="ios",
        created_at="2026-11-29T00:00:00Z",
    )


def _b64(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


class FakeGoogle:
    """Google's token endpoint and FCM, recording what was posted."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, bytes, dict[str, str]]] = []
        self.fcm_answer: tuple[int, dict[str, object]] = (200, {"name": "projects/demo-project/messages/1"})
        self.token_status = 200

    def __call__(self, url: str, body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
        self.calls.append((url, body, headers))
        if url == GOOGLE_TOKEN_URL:
            return self.token_status, json.dumps({"access_token": "ya29.access", "expires_in": 3599}).encode()
        status, answer = self.fcm_answer
        return status, json.dumps(answer).encode()

    def sends(self) -> list[dict[str, object]]:
        return [json.loads(b) for u, b, _ in self.calls if u != GOOGLE_TOKEN_URL]


@pytest.fixture
def google() -> FakeGoogle:
    return FakeGoogle()


@pytest.fixture
def sender(google: FakeGoogle) -> FcmSender:
    return FcmSender(ServiceAccount.from_json(ACCOUNT_JSON), post=google)


def test_signs_in_as_the_service_account_once_and_sends(sender: FcmSender, google: FakeGoogle) -> None:
    assert sender.deliver(device(), MESSAGE) == "sent"
    assert sender.deliver(device(), MESSAGE) == "sent"

    token_calls = [c for c in google.calls if c[0] == GOOGLE_TOKEN_URL]
    assert len(token_calls) == 1
    form = urllib.parse.parse_qs(token_calls[0][1].decode())
    assert form["grant_type"] == ["urn:ietf:params:oauth:grant-type:jwt-bearer"]
    header, claims, signature = form["assertion"][0].split(".")
    KEY.public_key().verify(
        _b64(signature), f"{header}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256()
    )
    assert json.loads(_b64(claims)) | {"iat": 0, "exp": 0} == {
        "iss": "push@demo-project.iam.gserviceaccount.com",
        "scope": "https://www.googleapis.com/auth/firebase.messaging",
        "aud": GOOGLE_TOKEN_URL,
        "iat": 0,
        "exp": 0,
    }

    url, _, headers = google.calls[1]
    assert url == "https://fcm.googleapis.com/v1/projects/demo-project/messages:send"
    assert headers["Authorization"] == "Bearer ya29.access"


def test_message_opens_the_page_and_collapses_by_tag() -> None:
    sent = fcm_message(TOKEN, MESSAGE)["message"]
    assert isinstance(sent, dict)
    assert sent["token"] == TOKEN
    assert sent["notification"] == {"title": "Our Town", "body": "Tomorrow 7:00 PM"}
    assert sent["data"] == {"url": "https://pp.test/shows/s1/calls"}
    assert sent["android"]["notification"] == {"tag": "call-1"}
    assert sent["android"]["priority"] == "normal"
    assert sent["apns"]["headers"]["apns-collapse-id"] == "call-1"
    assert sent["apns"]["headers"]["apns-priority"] == "5"

    urgent = fcm_message(TOKEN, PushMessage(title="t", body="b", url="u", urgent=True))["message"]
    assert isinstance(urgent, dict)
    assert urgent["android"]["priority"] == "high" and urgent["apns"]["headers"]["apns-priority"] == "10"
    assert "notification" not in urgent["android"] and "apns-collapse-id" not in urgent["apns"]["headers"]


@pytest.mark.parametrize(
    ("status", "answer", "result"),
    [
        (404, {"error": {"status": "NOT_FOUND", "details": [{"errorCode": "UNREGISTERED"}]}}, "gone"),
        (400, {"error": {"message": "The registration token is not a valid FCM registration token"}}, "gone"),
        (400, {"error": {"message": "Invalid JSON payload"}}, "failed"),
        (503, {"error": {"status": "UNAVAILABLE"}}, "failed"),
    ],
)
def test_tells_dead_tokens_from_other_failures(
    sender: FcmSender, google: FakeGoogle, status: int, answer: dict[str, object], result: str
) -> None:
    google.fcm_answer = (status, answer)
    assert sender.deliver(device(), MESSAGE) == result


def test_fails_without_dropping_the_device_when_google_refuses_the_key(
    sender: FcmSender, google: FakeGoogle
) -> None:
    google.token_status = 400
    assert sender.deliver(device(), MESSAGE) == "failed"
    assert google.sends() == []


def test_signs_in_again_after_a_401(sender: FcmSender, google: FakeGoogle) -> None:
    google.fcm_answer = (401, {"error": {"status": "UNAUTHENTICATED"}})
    assert sender.deliver(device(), MESSAGE) == "failed"
    google.fcm_answer = (200, {})
    assert sender.deliver(device(), MESSAGE) == "sent"
    assert len([c for c in google.calls if c[0] == GOOGLE_TOKEN_URL]) == 2


@pytest.fixture
def native_call(call: Client) -> tuple[Client, FakeNative]:
    """The API with a native sender next to web push."""
    native = FakeNative()
    call.ctx.push.senders[native.kind] = native
    return call, native


def test_apps_register_their_token_and_get_pushes(native_call: tuple[Client, FakeNative]) -> None:
    call, native = native_call
    me = "pat@example.org"
    assert call.ok(me, "GET", "/api/me/push")["native"] is True

    bad = {"kind": "native", "platform": "ios", "token": "not a token!"}
    assert call(me, "PUT", "/api/me/push/devices", bad)[0] == 400

    body = {"kind": "native", "platform": "ios", "token": TOKEN, "label": "Places, Please on iPhone"}
    added = call.ok(me, "PUT", "/api/me/push/devices", body)
    assert added["kind"] == "native" and added["platform"] == "ios"
    # Registering the same token again updates the same row.
    assert call.ok(me, "PUT", "/api/me/push/devices", body)["deviceId"] == added["deviceId"]
    assert len(call.ok(me, "GET", "/api/me/push")["devices"]) == 1

    assert call.ok(me, "POST", "/api/me/push/test", {}) == {"sent": 1}
    assert native.sent[0][0].token == TOKEN

    native.gone.add(TOKEN)
    assert call.ok(me, "POST", "/api/me/push/test", {}) == {"sent": 0}
    assert call.ok(me, "GET", "/api/me/push")["devices"] == []


def test_apps_cant_register_when_the_server_has_no_native_sender(call: Client, pusher: FakePush) -> None:
    me = "pat@example.org"
    assert call.ok(me, "GET", "/api/me/push")["native"] is False
    body = {"kind": "native", "platform": "android", "token": TOKEN}
    status, err = call(me, "PUT", "/api/me/push/devices", body)
    assert status == 400 and "set up" in err["error"]
