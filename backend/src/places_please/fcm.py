"""Native push to the iOS and Android apps through Firebase Cloud Messaging (the HTTP v1 API).

Both apps hand the server an FCM token; Firebase passes iPhone notifications on to Apple's push service with
the APNs key uploaded to the Firebase project. The server signs in to Google as the project's service account
(its JSON key is a SecureString in SSM) and trades a short signed JWT for an hour-long access token.

Plain urllib, like web push: no Google SDK to bundle into the Lambda.
"""

from __future__ import annotations

import base64
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from places_please.models import PushDevice
from places_please.push import PushMessage
from places_please.webpush import SendResult

log = logging.getLogger(__name__)

SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
# Unread notifications are dropped after a day, like web push.
TTL_SECONDS = 24 * 3600
# APNs refuses collapse ids over 64 bytes.
MAX_COLLAPSE_ID = 64

# (url, body, headers) -> (status, body). urllib in production; a fake in tests.
Post = Callable[[str, bytes, dict[str, str]], tuple[int, bytes]]


def _urllib_post(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
    # Only ever Google's fixed https endpoints (GOOGLE_TOKEN_URL and fcm.googleapis.com).
    request = urllib.request.Request(url, data=body, method="POST", headers=headers)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=5) as res:  # noqa: S310
            return res.status, res.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@dataclass(frozen=True)
class ServiceAccount:
    project_id: str
    client_email: str
    private_key: rsa.RSAPrivateKey

    @classmethod
    def from_json(cls, raw: str) -> ServiceAccount:
        """The key file Firebase downloads: Project settings > Service accounts > Generate new private key."""
        data = json.loads(raw)
        key = serialization.load_pem_private_key(data["private_key"].encode(), password=None)
        if not isinstance(key, rsa.RSAPrivateKey):
            raise ValueError("The Firebase service account key must be an RSA private key")
        return cls(project_id=data["project_id"], client_email=data["client_email"], private_key=key)

    def assertion(self, now: int) -> str:
        header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
        claims = {
            "iss": self.client_email,
            "scope": SCOPE,
            "aud": GOOGLE_TOKEN_URL,
            "iat": now,
            "exp": now + 3600,
        }
        body = _b64url(json.dumps(claims).encode())
        signature = self.private_key.sign(f"{header}.{body}".encode(), padding.PKCS1v15(), hashes.SHA256())
        return f"{header}.{body}.{_b64url(signature)}"


def fcm_message(token: str, message: PushMessage) -> dict[str, object]:
    """The v1 message: a visible notification, the page to open in data.url, and per-platform delivery."""
    payload = json.loads(message.payload())
    android: dict[str, object] = {
        "priority": "high" if message.urgent else "normal",
        "ttl": f"{TTL_SECONDS}s",
    }
    apns_headers = {
        "apns-priority": "10" if message.urgent else "5",
        "apns-expiration": str(int(time.time()) + TTL_SECONDS),
    }
    if message.tag:
        android["notification"] = {"tag": message.tag}
        apns_headers["apns-collapse-id"] = message.tag.encode()[:MAX_COLLAPSE_ID].decode(errors="ignore")
    return {
        "message": {
            "token": token,
            "notification": {"title": payload["title"], "body": payload["body"]},
            "data": {"url": message.url},
            "android": android,
            "apns": {"headers": apns_headers, "payload": {"aps": {"sound": "default"}}},
        }
    }


def _is_dead_token(status: int, body: bytes) -> bool:
    """FCM says UNREGISTERED (404) once the app is uninstalled or the token is replaced. A 400 about the
    registration token means it was never valid. Anything else is our problem or Google's, not the
    device's."""
    if status == 404:
        return True
    if status != 400:
        return False
    try:
        error = json.loads(body).get("error", {})
    except ValueError:
        return False
    codes = {d.get("errorCode") for d in error.get("details", []) if isinstance(d, dict)}
    return "UNREGISTERED" in codes or "registration token" in str(error.get("message", "")).lower()


class FcmSender:
    """Sends to native devices. Keeps the access token for the life of the Lambda container."""

    kind = "native"

    def __init__(self, account: ServiceAccount, post: Post = _urllib_post) -> None:
        self.account = account
        self.post = post
        self._access_token: str | None = None
        self._expires_at = 0.0

    def _token(self) -> str | None:
        now = time.time()
        if self._access_token and now < self._expires_at - 60:
            return self._access_token
        form = urllib.parse.urlencode(
            {
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": self.account.assertion(int(now)),
            }
        ).encode()
        status, body = self.post(
            GOOGLE_TOKEN_URL, form, {"Content-Type": "application/x-www-form-urlencoded"}
        )
        if status != 200:
            log.warning("Google refused the Firebase service account (%s)", status)
            return None
        data = json.loads(body)
        self._access_token = str(data["access_token"])
        self._expires_at = now + float(data.get("expires_in", 3600))
        return self._access_token

    def deliver(self, device: PushDevice, message: PushMessage) -> SendResult:
        if not device.token:
            return "gone"
        try:
            access = self._token()
            if not access:
                return "failed"
            status, body = self.post(
                f"https://fcm.googleapis.com/v1/projects/{self.account.project_id}/messages:send",
                json.dumps(fcm_message(device.token, message)).encode(),
                {"Authorization": f"Bearer {access}", "Content-Type": "application/json"},
            )
        except (urllib.error.URLError, TimeoutError) as err:
            log.warning("Push to FCM failed: %s", err)
            return "failed"
        if 200 <= status < 300:
            return "sent"
        if status == 401:
            # Revoked or expired early: sign in again next time.
            self._access_token = None
        if _is_dead_token(status, body):
            return "gone"
        log.warning("FCM answered %s for a %s device", status, device.platform)
        return "failed"
