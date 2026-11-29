import re

from places_please.mailer import Email
from places_please.models import PushDevice
from places_please.push import PushMessage
from places_please.webpush import SendResult


class FakeMailer:
    def __init__(self) -> None:
        self.sent: list[Email] = []

    def send(self, email: Email) -> None:
        self.sent.append(email)

    def last_link(self) -> str:
        assert self.sent, "no email sent"
        match = re.search(r"https?://\S+", self.sent[-1].text)
        assert match, "no link in the last email"
        return match.group(0)


class FakePush:
    """A web push channel that records what it would send. Endpoints listed in gone answer like an ended
    subscription (410)."""

    kind = "webpush"
    public_key = "BFakePublicKey"

    def __init__(self) -> None:
        self.sent: list[tuple[PushDevice, PushMessage]] = []
        self.gone: set[str] = set()

    def deliver(self, device: PushDevice, message: PushMessage) -> SendResult:
        if device.endpoint in self.gone:
            return "gone"
        self.sent.append((device, message))
        return "sent"

    def titles_for(self, endpoint: str) -> list[str]:
        return [m.title for d, m in self.sent if d.endpoint == endpoint]


class FakeNative(FakePush):
    """The iOS and Android apps' channel (FCM), recording what it would send. Tokens in gone are dead."""

    kind = "native"

    def deliver(self, device: PushDevice, message: PushMessage) -> SendResult:
        if device.token in self.gone:
            return "gone"
        self.sent.append((device, message))
        return "sent"


class FakeSignIns:
    """Cognito's users, as far as deleting an account goes."""

    def __init__(self) -> None:
        self.deleted: list[str] = []

    def delete(self, email: str) -> None:
        self.deleted.append(email)
