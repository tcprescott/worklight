"""Ticket sales records.

Orders live in their own partition per show, not under SHOW#<showId>, so loading a show for scheduling
never reads its ticket orders.

THEATER#<id>       TICKETACCT                  the company's Stripe account, fee choice and what it owes us
STRIPEACCT#<acct>  META                        Stripe account id -> theaterId (account webhooks)
TICKETS#<showId>   SETUP                       ticket types, prices, capacity and the public link
TICKETS#<showId>   COUNT#<callId>              seats taken for one performance (conditional counter)
TICKETS#<showId>   ORDER#<callId>#<orderId>    one order for one performance
TICKETLINK#<token> META                        public ticket page link -> showId
TICKETORDER#<hash> META                        order link/QR token hash -> showId, callId, orderId
TICKETPI#<id>      META                        Stripe payment intent -> showId, callId, orderId (disputes)
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from places_please.keys import Key
from places_please.models import Model

if TYPE_CHECKING:
    from places_please.store import DynamoStore

OrderKind = Literal["online", "reserve", "door", "comp"]
# pending: sent to Stripe checkout, seats held until it expires. paid: paid online. reserved: held, to be paid
# at the door. sold: a door sale or comp. refunded / canceled / expired: no longer holds seats.
OrderStatus = Literal["pending", "paid", "reserved", "sold", "refunded", "canceled", "expired"]
HOLDING: tuple[OrderStatus, ...] = ("pending", "paid", "reserved", "sold")


def account_key(theater_id: str) -> Key:
    return {"PK": f"THEATER#{theater_id}", "SK": "TICKETACCT"}


def stripe_account_key(account_id: str) -> Key:
    return {"PK": f"STRIPEACCT#{account_id}", "SK": "META"}


def _pk(show_id: str) -> str:
    return f"TICKETS#{show_id}"


def setup_key(show_id: str) -> Key:
    return {"PK": _pk(show_id), "SK": "SETUP"}


def count_key(show_id: str, call_id: str) -> Key:
    return {"PK": _pk(show_id), "SK": f"COUNT#{call_id}"}


def order_key(show_id: str, call_id: str, order_id: str) -> Key:
    return {"PK": _pk(show_id), "SK": f"ORDER#{call_id}#{order_id}"}


def link_key(token: str) -> Key:
    return {"PK": f"TICKETLINK#{token}", "SK": "META"}


def order_token_key(token_hash: str) -> Key:
    return {"PK": f"TICKETORDER#{token_hash}", "SK": "META"}


def payment_key(payment_intent_id: str) -> Key:
    return {"PK": f"TICKETPI#{payment_intent_id}", "SK": "META"}


class TicketAccount(Model):
    """A company's ticketing account: its Stripe Express account, and how the convenience fee works."""

    ENTITY = "ticketAccount"

    theater_id: str
    stripe_account_id: str | None = None
    charges_enabled: bool = False
    details_submitted: bool = False
    # The company includes our fee in its own prices (one price, fee taken from its share online).
    fee_included: bool = False
    # Set by Places, Please for this company only; None uses the platform default.
    fee_per_ticket_cents: int | None = None
    fee_percent_bps: int | None = None
    # Refund and dispute costs the company owes us, recovered from its next online sales.
    owed_cents: int = 0
    # Part of owed_cents already added to checkouts that haven't finished yet.
    held_cents: int = 0
    updated_at: str

    def db_key(self) -> Key:
        return account_key(self.theater_id)


class StripeAccountRef(Model):
    ENTITY = "stripeAccountRef"

    account_id: str
    theater_id: str

    def db_key(self) -> Key:
        return stripe_account_key(self.account_id)


class TicketType(Model):
    type_id: str
    name: str
    # What it costs online (before any separate convenience fee). 0 for a free ticket.
    price_cents: int
    # What it costs at the door, if different.
    door_price_cents: int | None = None

    @property
    def door_cents(self) -> int:
        return self.price_cents if self.door_price_cents is None else self.door_price_cents


class TicketSetup(Model):
    ENTITY = "ticketSetup"

    show_id: str
    theater_id: str
    on_sale: bool = False
    types: list[TicketType] = []
    # Seats for each performance, unless a performance has its own number.
    capacity: int = 100
    capacities: dict[str, int] = {}
    # Patrons may reserve online and pay at the door (no fee).
    reserve_allowed: bool = True
    # Shown on the public ticket page, e.g. run time or parking.
    note: str | None = None
    # Performances taken off sale (canceled, or sold elsewhere).
    closed: list[str] = []
    link_token: str
    updated_at: str

    def db_key(self) -> Key:
        return setup_key(self.show_id)

    def capacity_for(self, call_id: str) -> int:
        return self.capacities.get(call_id, self.capacity)


class TicketLink(Model):
    ENTITY = "ticketLink"

    token: str
    show_id: str

    def db_key(self) -> Key:
        return link_key(self.token)


class OrderLine(Model):
    type_id: str
    name: str
    qty: int
    unit_cents: int


class TicketOrder(Model):
    ENTITY = "ticketOrder"

    order_id: str
    show_id: str
    theater_id: str
    call_id: str
    # The performance, copied so emails and the order page don't need the call.
    date: str
    start: str
    name: str | None = None
    email: str | None = None
    kind: OrderKind
    status: OrderStatus
    lines: list[OrderLine]
    subtotal_cents: int
    # Convenience fee: added to the total, or (fee_included) taken from the company's share.
    fee_cents: int = 0
    fee_included: bool = False
    total_cents: int
    # Owed refund or dispute costs added to this sale's application fee.
    recovered_cents: int = 0
    token_hash: str
    checked_in: int = 0
    checked_in_at: str | None = None
    # How a door sale was paid ("cash", "card", "check", ...), as staff typed it.
    paid_by: str | None = None
    stripe_session_id: str | None = None
    payment_intent_id: str | None = None
    transfer_id: str | None = None
    stripe_fee_cents: int = 0
    refunded_cents: int = 0
    disputed: bool = False
    created_by: str | None = None
    created_at: str
    updated_at: str

    def db_key(self) -> Key:
        return order_key(self.show_id, self.call_id, self.order_id)

    @property
    def tickets(self) -> int:
        return sum(line.qty for line in self.lines)

    @property
    def holds(self) -> bool:
        return self.status in HOLDING


class OrderRef(Model):
    """Finds an order from its emailed token (by hash) or its Stripe payment intent."""

    ENTITY = "ticketOrderRef"

    ref: str
    kind: Literal["token", "payment"]
    show_id: str
    call_id: str
    order_id: str

    def db_key(self) -> Key:
        return order_token_key(self.ref) if self.kind == "token" else payment_key(self.ref)


# ---- reads and writes -------------------------------------------------------------------------------


def orders_for(store: DynamoStore, show_id: str, call_id: str | None = None) -> list[TicketOrder]:
    prefix = f"ORDER#{call_id}#" if call_id else "ORDER#"
    return store.query(TicketOrder, _pk(show_id), prefix)


def order_by_ref(store: DynamoStore, key: Key) -> TicketOrder | None:
    ref = store.get(OrderRef, key)
    return store.get(TicketOrder, order_key(ref.show_id, ref.call_id, ref.order_id)) if ref else None


def seats_taken(store: DynamoStore, show_id: str) -> dict[str, int]:
    """Seats held per performance, from the counters."""
    out: dict[str, int] = {}
    for item in store._query_all(_pk(show_id), "COUNT#"):
        out[str(item["callId"])] = int(item.get("held", 0))
    return out


def hold_seats(store: DynamoStore, show_id: str, call_id: str, seats: int, capacity: int) -> bool:
    """Takes seats for one performance if they're there. False when it would go over capacity."""
    from botocore.exceptions import ClientError

    if seats > capacity:
        return False
    key = count_key(show_id, call_id)
    try:
        store.db.update_item(
            TableName=store.table,
            Key={"PK": {"S": key["PK"]}, "SK": {"S": key["SK"]}},
            UpdateExpression="ADD held :n SET callId = :c, entity = :e",
            ConditionExpression="attribute_not_exists(held) OR held <= :room",
            ExpressionAttributeValues={
                ":n": {"N": str(seats)},
                ":room": {"N": str(capacity - seats)},
                ":c": {"S": call_id},
                ":e": {"S": "ticketCount"},
            },
        )
    except ClientError as err:
        if err.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return False
        raise
    return True


def release_seats(store: DynamoStore, show_id: str, call_id: str, seats: int) -> None:
    if seats <= 0:
        return
    key = count_key(show_id, call_id)
    store.db.update_item(
        TableName=store.table,
        Key={"PK": {"S": key["PK"]}, "SK": {"S": key["SK"]}},
        UpdateExpression="ADD held :n",
        ExpressionAttributeValues={":n": {"N": str(-seats)}},
    )
