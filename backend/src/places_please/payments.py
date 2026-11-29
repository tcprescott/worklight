"""Card payments for ticket sales, through Stripe Connect (Express accounts).

Each company links its own Stripe account and is the seller. A sale is a destination charge on the
platform's account, made `on_behalf_of` the company: the company's share is transferred to it, and the
platform keeps the application fee (the convenience fee, plus anything the company owes us), out of
which it pays Stripe's own card fee.

`Payments` is what the ticketing service needs; `StripePayments` talks to Stripe's REST API with the
standard library (no SDK), and tests use a fake.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Protocol

API = "https://api.stripe.com/v1"
# How far a webhook's signed timestamp may be from now before it's refused (replays).
WEBHOOK_TOLERANCE_SECONDS = 300


class PaymentError(Exception):
    """Stripe refused a request, or a webhook couldn't be verified. The message is safe to show staff."""


@dataclass(frozen=True)
class AccountStatus:
    charges_enabled: bool
    details_submitted: bool


@dataclass(frozen=True)
class LineItem:
    name: str
    unit_cents: int
    quantity: int


@dataclass(frozen=True)
class CheckoutRequest:
    account_id: str
    lines: list[LineItem]
    # What the platform keeps from the payment: the convenience fee and any amount being recovered.
    application_fee_cents: int
    email: str
    success_url: str
    cancel_url: str
    expires_at: int
    metadata: dict[str, str] = field(default_factory=dict)
    # Shown on the card statement after the company's own descriptor, e.g. "MIDSUMMER".
    statement_suffix: str | None = None


@dataclass(frozen=True)
class Checkout:
    session_id: str
    url: str


@dataclass(frozen=True)
class PaymentDetails:
    # The transfer of the company's share, which a refund can pull back.
    transfer_id: str | None
    # Stripe's own card fee on the charge, paid by the platform.
    stripe_fee_cents: int


class Payments(Protocol):
    def create_account(self, theater_id: str, name: str, email: str | None) -> str: ...

    def onboarding_link(self, account_id: str, refresh_url: str, return_url: str) -> str: ...

    def account_status(self, account_id: str) -> AccountStatus: ...

    def dashboard_link(self, account_id: str) -> str: ...

    def create_checkout(self, req: CheckoutRequest) -> Checkout: ...

    def expire_checkout(self, session_id: str) -> None: ...

    def payment_details(self, payment_intent_id: str) -> PaymentDetails: ...

    def refund(self, payment_intent_id: str, amount_cents: int, refund_fee: bool) -> str: ...

    def reverse_transfer(self, transfer_id: str, amount_cents: int) -> int: ...

    def parse_webhook(self, body: bytes, signature: str | None) -> dict[str, Any]: ...


def _flatten(data: dict[str, Any], prefix: str = "") -> list[tuple[str, str]]:
    """Stripe's form encoding: nested dicts as a[b][c], lists as a[0][b]."""
    out: list[tuple[str, str]] = []
    for k, v in data.items():
        key = f"{prefix}[{k}]" if prefix else str(k)
        if v is None:
            continue
        if isinstance(v, dict):
            out.extend(_flatten(v, key))
        elif isinstance(v, list):
            for i, item in enumerate(v):
                if isinstance(item, dict):
                    out.extend(_flatten(item, f"{key}[{i}]"))
                else:
                    out.append((f"{key}[{i}]", str(item)))
        elif isinstance(v, bool):
            out.append((key, "true" if v else "false"))
        else:
            out.append((key, str(v)))
    return out


def verify_signature(body: bytes, header: str | None, secret: str, now: float | None = None) -> None:
    """Checks a Stripe-Signature header (t=<time>,v1=<hmac>) against the raw request body."""
    if not header:
        raise PaymentError("Missing Stripe signature")
    parts: dict[str, list[str]] = {}
    for piece in header.split(","):
        k, _, v = piece.strip().partition("=")
        parts.setdefault(k, []).append(v)
    try:
        stamp = int(parts["t"][0])
    except (KeyError, ValueError):
        raise PaymentError("Bad Stripe signature") from None
    expected = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, sig) for sig in parts.get("v1", [])):
        raise PaymentError("Bad Stripe signature")
    if abs((now if now is not None else time.time()) - stamp) > WEBHOOK_TOLERANCE_SECONDS:
        raise PaymentError("Stripe signature is too old")


def sign(body: bytes, secret: str, stamp: int) -> str:
    """A Stripe-Signature header for body, as Stripe would send it (for tests and local runs)."""
    digest = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={stamp},v1={digest}"


class StripePayments:
    def __init__(self, secret_key: str, webhook_secret: str | None) -> None:
        self.secret_key = secret_key
        self.webhook_secret = webhook_secret

    def _call(self, method: str, path: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        body = urllib.parse.urlencode(_flatten(data or {})).encode() if method == "POST" else None
        url = f"{API}{path}"
        if method == "GET" and data:
            url += "?" + urllib.parse.urlencode(_flatten(data))
        req = urllib.request.Request(url, data=body, method=method)
        req.add_header("Authorization", f"Bearer {self.secret_key}")
        if body is not None:
            req.add_header("Content-Type", "application/x-www-form-urlencoded")
        try:
            with urllib.request.urlopen(req, timeout=15) as res:
                return dict(json.loads(res.read()))
        except urllib.error.HTTPError as err:
            try:
                message = json.loads(err.read())["error"]["message"]
            except Exception:
                message = f"Stripe answered {err.code}"
            raise PaymentError(str(message)) from None
        except urllib.error.URLError:
            raise PaymentError("Couldn't reach Stripe. Try again in a minute.") from None

    def create_account(self, theater_id: str, name: str, email: str | None) -> str:
        res = self._call(
            "POST",
            "/accounts",
            {
                "type": "express",
                "country": "US",
                "email": email,
                "business_profile": {"name": name, "product_description": "Theater tickets"},
                "capabilities": {"card_payments": {"requested": True}, "transfers": {"requested": True}},
                "metadata": {"theater_id": theater_id},
            },
        )
        return str(res["id"])

    def onboarding_link(self, account_id: str, refresh_url: str, return_url: str) -> str:
        res = self._call(
            "POST",
            "/account_links",
            {
                "account": account_id,
                "refresh_url": refresh_url,
                "return_url": return_url,
                "type": "account_onboarding",
            },
        )
        return str(res["url"])

    def account_status(self, account_id: str) -> AccountStatus:
        res = self._call("GET", f"/accounts/{urllib.parse.quote(account_id)}")
        return AccountStatus(bool(res.get("charges_enabled")), bool(res.get("details_submitted")))

    def dashboard_link(self, account_id: str) -> str:
        res = self._call("POST", f"/accounts/{urllib.parse.quote(account_id)}/login_links")
        return str(res["url"])

    def create_checkout(self, req: CheckoutRequest) -> Checkout:
        res = self._call(
            "POST",
            "/checkout/sessions",
            {
                "mode": "payment",
                "customer_email": req.email,
                "success_url": req.success_url,
                "cancel_url": req.cancel_url,
                "expires_at": req.expires_at,
                "metadata": req.metadata,
                "line_items": [
                    {
                        "quantity": li.quantity,
                        "price_data": {
                            "currency": "usd",
                            "unit_amount": li.unit_cents,
                            "product_data": {"name": li.name},
                        },
                    }
                    for li in req.lines
                ],
                "payment_intent_data": {
                    "application_fee_amount": req.application_fee_cents,
                    "on_behalf_of": req.account_id,
                    "transfer_data": {"destination": req.account_id},
                    "statement_descriptor_suffix": req.statement_suffix,
                    "metadata": req.metadata,
                },
            },
        )
        return Checkout(session_id=str(res["id"]), url=str(res["url"]))

    def expire_checkout(self, session_id: str) -> None:
        # Already paid or expired: the webhook says which.
        with contextlib.suppress(PaymentError):
            self._call("POST", f"/checkout/sessions/{urllib.parse.quote(session_id)}/expire")

    def payment_details(self, payment_intent_id: str) -> PaymentDetails:
        res = self._call(
            "GET",
            f"/payment_intents/{urllib.parse.quote(payment_intent_id)}",
            {"expand": ["latest_charge.balance_transaction"]},
        )
        charge = res.get("latest_charge") or {}
        txn = charge.get("balance_transaction") or {}
        transfer = charge.get("transfer")
        return PaymentDetails(
            transfer_id=str(transfer) if isinstance(transfer, str) else None,
            stripe_fee_cents=int(txn.get("fee") or 0) if isinstance(txn, dict) else 0,
        )

    def refund(self, payment_intent_id: str, amount_cents: int, refund_fee: bool) -> str:
        # The company's share is pulled back separately (reverse_transfer), so the amounts are exact.
        res = self._call(
            "POST",
            "/refunds",
            {
                "payment_intent": payment_intent_id,
                "amount": amount_cents,
                "refund_application_fee": refund_fee,
                "reverse_transfer": False,
            },
        )
        return str(res["id"])

    def reverse_transfer(self, transfer_id: str, amount_cents: int) -> int:
        transfer = self._call("GET", f"/transfers/{urllib.parse.quote(transfer_id)}")
        left = int(transfer.get("amount", 0)) - int(transfer.get("amount_reversed", 0))
        amount = min(amount_cents, left)
        if amount <= 0:
            return 0
        self._call("POST", f"/transfers/{urllib.parse.quote(transfer_id)}/reversals", {"amount": amount})
        return amount

    def parse_webhook(self, body: bytes, signature: str | None) -> dict[str, Any]:
        if not self.webhook_secret:
            raise PaymentError("Stripe webhooks aren't set up for this deployment")
        verify_signature(body, signature, self.webhook_secret)
        return dict(json.loads(body))
