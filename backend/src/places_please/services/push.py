"""Who gets told what, and how: one notice goes out by email and to each of the person's push devices.

The callers (reminders, schedule changes, callboard notices) build the email and the push once and hand both
to deliver(); the person's preferences and devices decide what actually goes out.
"""

import hashlib
import logging
from typing import Annotated, Literal

from pydantic import Discriminator, Field, Tag

from places_please.ids import now_iso
from places_please.mailer import Email
from places_please.models import Model, NativePlatform, PushDevice, PushDeviceView, User
from places_please.push import PushMessage
from places_please.services.base import Ctx, Invalid, NotFound, optional_text
from places_please.webpush import is_push_endpoint

log = logging.getLogger(__name__)

Topic = Literal["reminders", "changes", "notices", "reports"]

_EMAIL_PREF: dict[Topic, str] = {
    "reminders": "email_reminders",
    "changes": "change_emails",
    "notices": "notice_emails",
    "reports": "report_emails",
}
_PUSH_PREF: dict[Topic, str] = {
    "reminders": "push_reminders",
    "changes": "push_changes",
    "notices": "push_notices",
    "reports": "push_reports",
}

# Plenty for a person's phone, laptop and tablet; stops a script filling the table.
MAX_DEVICES = 10


def deliver(ctx: Ctx, person: User, topic: Topic, email: Email, push: PushMessage) -> bool:
    """Sends by each channel the person has on for this topic. True when anything went out."""
    reached = False
    if getattr(person.prefs, _EMAIL_PREF[topic]):
        ctx.mailer.send(email)
        reached = True
    if getattr(person.prefs, _PUSH_PREF[topic]) and ctx.push.enabled:
        reached = push_to(ctx, person.user_id, push) > 0 or reached
    return reached


def push_to(ctx: Ctx, user_id: str, message: PushMessage, device_id: str | None = None) -> int:
    """Pushes to the person's devices (or just one). Drops devices whose subscription has ended."""
    sent = 0
    for device in ctx.store.list_push_devices(user_id):
        if device_id and device.device_id != device_id:
            continue
        result = ctx.push.deliver(device, message)
        if result == "sent":
            sent += 1
            ctx.store.touch_push_device(user_id, device.device_id, now_iso())
        elif result == "gone":
            log.info("Dropping push device %s: the subscription has ended", device.device_id)
            ctx.store.delete_push_device(user_id, device.device_id)
    return sent


# ---- Settings: the person's devices -----------------------------------------------------------------


class PushStatus(Model):
    # The key browsers subscribe with. None when web push isn't set up for this deployment.
    public_key: str | None = None
    # Whether the iOS and Android apps can turn push on (the server has a sender for them).
    native: bool = False
    devices: list[PushDeviceView]


class WebPushKeys(Model):
    p256dh: str = Field(alias="p256dh", min_length=80, max_length=100)
    auth: str = Field(min_length=16, max_length=32)


class WebPushDeviceBody(Model):
    """A browser's PushSubscription.toJSON(), plus a label for the settings list."""

    kind: Literal["webpush"] = "webpush"
    endpoint: str = Field(max_length=1000)
    keys: WebPushKeys
    label: optional_text(80) = None  # type: ignore[valid-type]


class NativeDeviceBody(Model):
    """The iOS or Android app's push token, plus a label for the settings list."""

    kind: Literal["native"]
    platform: NativePlatform
    # FCM tokens are about 160 characters; leave room for the format to grow.
    token: str = Field(min_length=20, max_length=4096, pattern=r"^[A-Za-z0-9_:\-.]+$")
    label: optional_text(80) = None  # type: ignore[valid-type]


def _device_kind(body: object) -> str:
    # Browsers built before the apps existed don't always send a kind.
    kind = body.get("kind", "webpush") if isinstance(body, dict) else getattr(body, "kind", "webpush")
    return str(kind)


AddDeviceBody = Annotated[
    Annotated[WebPushDeviceBody, Tag("webpush")] | Annotated[NativeDeviceBody, Tag("native")],
    Discriminator(_device_kind),
]


class TestPushBody(Model):
    device_id: str | None = None


class TestPushResult(Model):
    sent: int


def _view(device: PushDevice) -> PushDeviceView:
    return PushDeviceView.model_validate(device.model_dump())


def device_id_for(endpoint_or_token: str) -> str:
    """Stable per subscription (or app token), so subscribing the same device again updates its row."""
    return hashlib.sha256(endpoint_or_token.encode()).hexdigest()[:20]


def status(ctx: Ctx, user: User) -> PushStatus:
    return PushStatus(
        public_key=ctx.push.web_public_key,
        native=ctx.push.can_send("native"),
        devices=[_view(d) for d in ctx.store.list_push_devices(user.user_id)],
    )


def add_device(ctx: Ctx, user: User, body: WebPushDeviceBody | NativeDeviceBody) -> PushDeviceView:
    if not ctx.push.can_send(body.kind):
        raise Invalid("Push notifications aren't set up on this server yet")
    if isinstance(body, WebPushDeviceBody) and not is_push_endpoint(body.endpoint):
        raise Invalid("That isn't a push service this app can send to")
    device_id = device_id_for(body.endpoint if isinstance(body, WebPushDeviceBody) else body.token)
    existing = ctx.store.list_push_devices(user.user_id)
    same = next((d for d in existing if d.device_id == device_id), None)
    if not same and len(existing) >= MAX_DEVICES:
        # Make room by forgetting the device that has gone longest without a notification.
        stalest = min(existing, key=lambda d: d.last_sent_at or d.created_at)
        ctx.store.delete_push_device(user.user_id, stalest.device_id)
    web = body if isinstance(body, WebPushDeviceBody) else None
    native = body if isinstance(body, NativeDeviceBody) else None
    device = PushDevice(
        device_id=device_id,
        user_id=user.user_id,
        kind=body.kind,
        endpoint=web.endpoint if web else "",
        p256dh=web.keys.p256dh if web else "",
        auth=web.keys.auth if web else "",
        token=native.token if native else None,
        platform=native.platform if native else None,
        label=body.label,
        created_at=same.created_at if same else now_iso(),
        last_sent_at=same.last_sent_at if same else None,
    )
    ctx.store.put_push_device(device)
    return _view(device)


def remove_device(ctx: Ctx, user: User, device_id: str) -> None:
    if not any(d.device_id == device_id for d in ctx.store.list_push_devices(user.user_id)):
        raise NotFound("That device isn't set up for notifications")
    ctx.store.delete_push_device(user.user_id, device_id)


def send_test(ctx: Ctx, user: User, body: TestPushBody) -> TestPushResult:
    message = PushMessage(
        title="Places, Please test",
        body="Push notifications are working on this device.",
        url=ctx.link("/account"),
        tag="test",
    )
    return TestPushResult(sent=push_to(ctx, user.user_id, message, body.device_id))
