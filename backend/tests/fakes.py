import re
from typing import Any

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


class FakePayments:
    """Stripe Connect as far as ticket sales go: records what was asked, and answers like Stripe would."""

    def __init__(self) -> None:
        from places_please.payments import AccountStatus

        self.accounts: dict[str, AccountStatus] = {}
        self.checkouts: list[Any] = []
        self.expired: list[str] = []
        self.refunds: list[tuple[str, int, bool]] = []
        # transfer id -> (amount, reversed so far)
        self.transfers: dict[str, list[int]] = {}
        self.stripe_fee = 0
        self.webhook_secret = "whsec_test"

    def create_account(self, theater_id: str, name: str, email: str | None) -> str:
        from places_please.payments import AccountStatus

        acct = f"acct_{len(self.accounts) + 1}"
        self.accounts[acct] = AccountStatus(charges_enabled=False, details_submitted=False)
        return acct

    def onboarding_link(self, account_id: str, refresh_url: str, return_url: str) -> str:
        return f"https://connect.stripe.test/setup/{account_id}"

    def account_status(self, account_id: str) -> Any:
        return self.accounts[account_id]

    def dashboard_link(self, account_id: str) -> str:
        return f"https://connect.stripe.test/express/{account_id}"

    def create_checkout(self, req: Any) -> Any:
        from places_please.payments import Checkout

        self.checkouts.append(req)
        n = len(self.checkouts)
        return Checkout(session_id=f"cs_{n}", url=f"https://checkout.stripe.test/cs_{n}")

    def expire_checkout(self, session_id: str) -> None:
        self.expired.append(session_id)

    def payment_details(self, payment_intent_id: str) -> Any:
        from places_please.payments import PaymentDetails

        req = self.checkouts[int(payment_intent_id.removeprefix("pi_")) - 1]
        total = sum(li.unit_cents * li.quantity for li in req.lines)
        tr = f"tr_{payment_intent_id.removeprefix('pi_')}"
        self.transfers.setdefault(tr, [total - req.application_fee_cents, 0])
        return PaymentDetails(transfer_id=tr, stripe_fee_cents=self.stripe_fee)

    def refund(self, payment_intent_id: str, amount_cents: int, refund_fee: bool) -> str:
        self.refunds.append((payment_intent_id, amount_cents, refund_fee))
        return f"re_{len(self.refunds)}"

    def reverse_transfer(self, transfer_id: str, amount_cents: int) -> int:
        t = self.transfers[transfer_id]
        take = min(amount_cents, t[0] - t[1])
        t[1] += take
        return take

    def parse_webhook(self, body: bytes, signature: str | None) -> dict[str, Any]:
        import json

        from places_please.payments import verify_signature

        verify_signature(body, signature, self.webhook_secret)
        return dict(json.loads(body))
