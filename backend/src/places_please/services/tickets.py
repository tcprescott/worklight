"""Ticket sales: a public ticket page per show, card payments through each company's own Stripe account,
reservations paid at the door, door sales and comps, and check-in at the door.

Money rules (Thomas, 2026-11-29):

- Ticketing is optional for a company, and paying online is optional for patrons: a patron can always
  reserve and pay at the door with no fee (unless the company turned reservations off and sells at its
  box office instead).
- Patrons who pay online pay a convenience fee (default $1.00 per paid ticket + 3% of the tickets), which
  Places, Please keeps, and out of which it pays Stripe's card fee. A company may instead include the fee
  in its own prices: patrons then see one price, and the fee comes out of the company's share.
- Door prices may differ from online prices.
- A normal refund returns the ticket price; the fee is kept. When a performance is canceled the patron
  gets everything back, and the company covers what that costs (the refunded fee and Stripe's kept card
  fee). Chargebacks are the company's too. What the company owes is pulled back from the sale's transfer
  where possible, and otherwise recovered from its next online sales.
"""

import io
import math
import os
import time
from typing import Annotated, Any, Literal

from pydantic import Field

from places_please import clock
from places_please.ids import new_id, new_token, now_iso, sha256
from places_please.mailer import Email, _layout, _pretty_date, _pretty_time
from places_please.models import Model, Show, Theater, User
from places_please.payments import CheckoutRequest, LineItem, PaymentError, Payments
from places_please.records import tickets as rec
from places_please.records.tickets import (
    OrderLine,
    OrderRef,
    StripeAccountRef,
    TicketAccount,
    TicketLink,
    TicketOrder,
    TicketSetup,
    TicketType,
)
from places_please.services import features, member_access
from places_please.services.base import (
    Conflict,
    Ctx,
    Forbidden,
    Invalid,
    NotFound,
    ShowAccess,
    optional_text,
    readable_show,
    text,
)
from places_please.services.base import (
    Email as EmailField,
)
from places_please.services.theaters import admin_theater

FEATURE = features.register(
    features.Toggle(
        name="tickets",
        label="Ticket sales",
        hint="Sell tickets online through your own Stripe account, take reservations, and check people in "
        "at the door.",
        default=False,
        order=70,
    )
)

BOX_OFFICE = member_access.register(
    member_access.AccessGrant(
        name="box_office",
        label="Can work the box office",
        hint="Sees ticket orders, checks people in and records door sales.",
        feature=FEATURE,
    )
)

# The platform-wide fee, unless Places, Please set a company its own (TicketAccount).
DEFAULT_FEE_PER_TICKET_CENTS = int(os.environ.get("TICKET_FEE_PER_TICKET_CENTS", "100"))
DEFAULT_FEE_PERCENT_BPS = int(os.environ.get("TICKET_FEE_PERCENT_BPS", "300"))
# Stripe's dispute fee, which the company covers on a lost chargeback.
DISPUTE_FEE_CENTS = 1500
# Stripe won't take a card payment under 50 cents.
MIN_CHARGE_CENTS = 50
MAX_TICKETS_PER_ORDER = 20
# How long seats are held while a patron is on Stripe's payment page (Stripe's minimum is 30 minutes).
CHECKOUT_MINUTES = 30


# ---- fees -----------------------------------------------------------------------------------------


class FeeTerms(Model):
    per_ticket_cents: int
    percent_bps: int
    # The company includes the fee in its prices.
    included: bool


def fee_terms(account: TicketAccount | None) -> FeeTerms:
    per = account.fee_per_ticket_cents if account and account.fee_per_ticket_cents is not None else None
    bps = account.fee_percent_bps if account and account.fee_percent_bps is not None else None
    return FeeTerms(
        per_ticket_cents=DEFAULT_FEE_PER_TICKET_CENTS if per is None else per,
        percent_bps=DEFAULT_FEE_PERCENT_BPS if bps is None else bps,
        included=bool(account and account.fee_included),
    )


def _percent(cents: int, bps: int) -> int:
    """bps hundredths of a percent of cents, rounded half up."""
    return math.floor(cents * bps / 10000 + 0.5)


def fee_for(lines: list[OrderLine], terms: FeeTerms) -> int:
    """The convenience fee on an online order: per paid ticket, plus a percentage of the tickets."""
    subtotal = sum(li.unit_cents * li.qty for li in lines)
    paid = sum(li.qty for li in lines if li.unit_cents > 0)
    return terms.per_ticket_cents * paid + _percent(subtotal, terms.percent_bps) if subtotal else 0


def net_per_ticket(price_cents: int, terms: FeeTerms) -> int:
    """What the company keeps from one online ticket at this price."""
    if price_cents <= 0:
        return 0
    if not terms.included:
        return price_cents
    return price_cents - terms.per_ticket_cents - _percent(price_cents, terms.percent_bps)


# ---- views and bodies -------------------------------------------------------------------------------


class AccountView(Model):
    connected: bool
    charges_enabled: bool
    details_submitted: bool
    fee: FeeTerms
    owed_cents: int = 0
    # This deployment can take card payments at all (a Stripe key is set up).
    payments_available: bool


class PerformanceView(Model):
    call_id: str
    date: str
    start: str
    title: str | None = None
    capacity: int
    taken: int
    left: int
    checked_in: int = 0
    on_sale: bool
    past: bool


class TicketTypeView(TicketType):
    # What the company keeps from one online sale at this price.
    net_online_cents: int


class TicketsBoard(Model):
    setup: TicketSetup
    types: list[TicketTypeView]
    performances: list[PerformanceView]
    account: AccountView
    link: str
    # Online payment works for this show now (Stripe connected and verified).
    online_ready: bool
    can_edit: bool
    can_refund: bool


class OrderView(Model):
    order_id: str
    call_id: str
    date: str
    start: str
    name: str | None = None
    email: str | None = None
    kind: rec.OrderKind
    status: rec.OrderStatus
    lines: list[OrderLine]
    tickets: int
    subtotal_cents: int
    fee_cents: int
    fee_included: bool
    total_cents: int
    refunded_cents: int
    checked_in: int
    checked_in_at: str | None = None
    paid_by: str | None = None
    disputed: bool = False
    created_at: str


class OrderList(Model):
    performance: PerformanceView
    orders: list[OrderView]


def order_view(o: TicketOrder) -> OrderView:
    return OrderView(**o.model_dump(), tickets=o.tickets)


class TypeBody(Model):
    type_id: str | None = None
    name: Annotated[str, text(40)]
    price_cents: Annotated[int, Field(ge=0, le=100000)]
    door_price_cents: Annotated[int | None, Field(ge=0, le=100000)] = None


class TicketSetupBody(Model):
    on_sale: bool
    types: Annotated[list[TypeBody], Field(max_length=12)]
    capacity: Annotated[int, Field(ge=1, le=10000)]
    capacities: dict[str, Annotated[int, Field(ge=0, le=10000)]] = {}
    closed: list[str] = []
    reserve_allowed: bool = True
    note: optional_text(500) = None  # type: ignore[valid-type]


class LineBody(Model):
    type_id: str
    qty: Annotated[int, Field(ge=0, le=MAX_TICKETS_PER_ORDER)]


class OrderBody(Model):
    call_id: str
    lines: Annotated[list[LineBody], Field(min_length=1, max_length=12)]
    name: Annotated[str, text(120)]
    email: EmailField
    pay: Literal["online", "reserve"]


class DoorSaleBody(Model):
    lines: Annotated[list[LineBody], Field(min_length=1, max_length=12)]
    kind: Literal["door", "comp"] = "door"
    name: optional_text(120) = None  # type: ignore[valid-type]
    email: EmailField | None = None
    paid_by: optional_text(40) = None  # type: ignore[valid-type]
    # Already let in (the usual case for a sale at the door).
    checked_in: bool = True


class AdmitBody(Model):
    # How many of the order's tickets are in now (0 undoes a check-in).
    count: Annotated[int, Field(ge=0, le=1000)]


class ScanBody(Model):
    code: Annotated[str, text(500)]


class AccountBody(Model):
    fee_included: bool


class Placed(Model):
    order_token: str
    # Where to send the patron to pay; unset for a reservation or a free order.
    checkout_url: str | None = None


class StripeLink(Model):
    url: str


class PublicPerformance(Model):
    call_id: str
    date: str
    start: str
    title: str | None = None
    left: int
    sold_out: bool


class PublicType(Model):
    type_id: str
    name: str
    price_cents: int
    door_cents: int


class PublicTickets(Model):
    show_name: str
    theater_name: str | None = None
    venue: str | None = None
    address: str | None = None
    note: str | None = None
    performances: list[PublicPerformance]
    types: list[PublicType]
    fee: FeeTerms
    # Card payment is available (the company finished Stripe setup).
    online: bool
    reserve: bool
    on_sale: bool
    max_per_order: int = MAX_TICKETS_PER_ORDER


class PublicOrder(Model):
    show_name: str
    theater_name: str | None = None
    venue: str | None = None
    address: str | None = None
    date: str
    start: str
    name: str | None = None
    email: str | None = None
    kind: rec.OrderKind
    status: rec.OrderStatus
    lines: list[OrderLine]
    tickets: int
    subtotal_cents: int
    fee_cents: int
    fee_included: bool
    total_cents: int
    refunded_cents: int
    # To pay at the door, for a reservation.
    due_at_door_cents: int = 0
    checked_in: int
    qr_url: str
    # Back to the ticket page (to try again after a canceled payment).
    tickets_url: str
    can_cancel: bool


# ---- loading ------------------------------------------------------------------------------------


def _account(ctx: Ctx, theater_id: str) -> TicketAccount | None:
    return ctx.store.get(TicketAccount, rec.account_key(theater_id))


def _setup(ctx: Ctx, show: Show) -> TicketSetup:
    found = ctx.store.get(TicketSetup, rec.setup_key(show.show_id))
    if found:
        return found
    setup = TicketSetup(
        show_id=show.show_id,
        theater_id=show.theater_id,
        types=[TicketType(type_id=new_id(), name="General admission", price_cents=1500)],
        link_token=new_token(),
        updated_at=now_iso(),
    )
    ctx.store.put(setup, TicketLink(token=setup.link_token, show_id=show.show_id))
    return setup


def _performances(ctx: Ctx, show: Show) -> list[tuple[str, str, str, str | None]]:
    """(callId, date, start, title) for each published, uncanceled performance, in date order."""
    out = []
    for c in ctx.store.list_calls(show.show_id):
        p = c.published
        if p and p.type == "performance" and not p.cancelled:
            out.append((c.call_id, p.date, p.start, p.title))
    return sorted(out, key=lambda x: (x[1], x[2]))


def _perf_views(
    ctx: Ctx, show: Show, setup: TicketSetup, checked: dict[str, int] | None = None
) -> list[PerformanceView]:
    taken = rec.seats_taken(ctx.store, show.show_id)
    today = clock.today().isoformat()
    views = []
    for call_id, day, start, title in _performances(ctx, show):
        cap = setup.capacity_for(call_id)
        used = taken.get(call_id, 0)
        views.append(
            PerformanceView(
                call_id=call_id,
                date=day,
                start=start,
                title=title,
                capacity=cap,
                taken=used,
                left=max(0, cap - used),
                checked_in=(checked or {}).get(call_id, 0),
                on_sale=setup.on_sale and call_id not in setup.closed and day >= today,
                past=day < today,
            )
        )
    return views


def _account_view(ctx: Ctx, account: TicketAccount | None) -> AccountView:
    return AccountView(
        connected=bool(account and account.stripe_account_id),
        charges_enabled=bool(account and account.charges_enabled),
        details_submitted=bool(account and account.details_submitted),
        fee=fee_terms(account),
        owed_cents=account.owed_cents if account else 0,
        payments_available=ctx.payments is not None,
    )


def _online_ready(ctx: Ctx, account: TicketAccount | None) -> bool:
    return bool(ctx.payments and account and account.stripe_account_id and account.charges_enabled)


def _is_admin(ctx: Ctx, show: Show, user: User) -> bool:
    return ctx.store.is_theater_admin(show.theater_id, user.user_id)


def _box_office(ctx: Ctx, user: User, show_id: str) -> ShowAccess:
    access = readable_show(ctx, show_id, user)
    if _is_admin(ctx, access.show, user) or (access.membership and access.membership.has(BOX_OFFICE.name)):
        return access
    raise Forbidden("Only company admins and people with box office access can see ticket sales")


def _admin_show(ctx: Ctx, user: User, show_id: str) -> Show:
    access = readable_show(ctx, show_id, user)
    if not _is_admin(ctx, access.show, user):
        raise Forbidden("Only company admins can change ticket sales")
    return access.show


def _payments(ctx: Ctx) -> Payments:
    if not ctx.payments:
        raise Conflict("Card payments aren't set up for Places, Please yet")
    return ctx.payments


# ---- the company's Stripe account -------------------------------------------------------------------


def get_account(ctx: Ctx, user: User, theater_id: str) -> AccountView:
    admin_theater(ctx, user, theater_id)
    return _account_view(ctx, _account(ctx, theater_id))


def connect_stripe(ctx: Ctx, user: User, theater_id: str) -> StripeLink:
    """A Stripe onboarding link for the company, making its Express account the first time."""
    theater = admin_theater(ctx, user, theater_id)
    payments = _payments(ctx)
    account = _account(ctx, theater_id) or TicketAccount(theater_id=theater_id, updated_at=now_iso())
    try:
        if not account.stripe_account_id:
            acct = payments.create_account(theater_id, theater.name, user.email)
            account = account.model_copy(update={"stripe_account_id": acct, "updated_at": now_iso()})
            ctx.store.put(account, StripeAccountRef(account_id=acct, theater_id=theater_id))
        assert account.stripe_account_id
        url = payments.onboarding_link(
            account.stripe_account_id,
            refresh_url=ctx.link(f"/c/{theater_id}/tickets?stripe=retry"),
            return_url=ctx.link(f"/c/{theater_id}/tickets?stripe=done"),
        )
    except PaymentError as err:
        raise Conflict(str(err)) from None
    return StripeLink(url=url)


def refresh_account(ctx: Ctx, user: User, theater_id: str) -> AccountView:
    admin_theater(ctx, user, theater_id)
    account = _account(ctx, theater_id)
    if account and account.stripe_account_id and ctx.payments:
        account = _sync_status(ctx, account)
    return _account_view(ctx, account)


def _sync_status(ctx: Ctx, account: TicketAccount) -> TicketAccount:
    assert ctx.payments and account.stripe_account_id
    try:
        status = ctx.payments.account_status(account.stripe_account_id)
    except PaymentError as err:
        raise Conflict(str(err)) from None
    updated = account.model_copy(
        update={
            "charges_enabled": status.charges_enabled,
            "details_submitted": status.details_submitted,
            "updated_at": now_iso(),
        }
    )
    ctx.store.put(updated)
    return updated


def stripe_dashboard(ctx: Ctx, user: User, theater_id: str) -> StripeLink:
    admin_theater(ctx, user, theater_id)
    account = _account(ctx, theater_id)
    if not account or not account.stripe_account_id:
        raise Conflict("Connect a Stripe account first")
    try:
        return StripeLink(url=_payments(ctx).dashboard_link(account.stripe_account_id))
    except PaymentError as err:
        raise Conflict(str(err)) from None


def update_account(ctx: Ctx, user: User, theater_id: str, body: AccountBody) -> AccountView:
    admin_theater(ctx, user, theater_id)
    account = _account(ctx, theater_id) or TicketAccount(theater_id=theater_id, updated_at=now_iso())
    updated = account.model_copy(update={"fee_included": body.fee_included, "updated_at": now_iso()})
    ctx.store.put(updated)
    return _account_view(ctx, updated)


def get_company_fee(ctx: Ctx, theater_id: str) -> TicketAccount:
    """A company's ticket account as stored, or a blank one (platform default fee) if it has none."""
    if not ctx.store.get_theater(theater_id):
        raise NotFound("Theater not found")
    return _account(ctx, theater_id) or TicketAccount(theater_id=theater_id, updated_at=now_iso())


def set_company_fee(
    ctx: Ctx, theater_id: str, per_ticket_cents: int | None, percent_bps: int | None
) -> TicketAccount:
    """Places, Please's own rate for one company (None: the platform default). Run by us, not companies:
    see places_please.ticket_fees."""
    account = get_company_fee(ctx, theater_id)
    updated = account.model_copy(
        update={
            "fee_per_ticket_cents": per_ticket_cents,
            "fee_percent_bps": percent_bps,
            "updated_at": now_iso(),
        }
    )
    ctx.store.put(updated)
    return updated


# ---- a show's ticket setup ------------------------------------------------------------------------


def _board(ctx: Ctx, user: User, show: Show, setup: TicketSetup) -> TicketsBoard:
    account = _account(ctx, show.theater_id)
    terms = fee_terms(account)
    admin = _is_admin(ctx, show, user)
    checked: dict[str, int] = {}
    for o in rec.orders_for(ctx.store, show.show_id):
        if o.holds:
            checked[o.call_id] = checked.get(o.call_id, 0) + o.checked_in
    return TicketsBoard(
        setup=setup,
        types=[
            TicketTypeView(**t.model_dump(), net_online_cents=net_per_ticket(t.price_cents, terms))
            for t in setup.types
        ],
        performances=_perf_views(ctx, show, setup, checked),
        account=_account_view(ctx, account),
        link=ctx.link(f"/tickets/{setup.link_token}"),
        online_ready=_online_ready(ctx, account),
        can_edit=admin and show.status != "archived",
        can_refund=admin,
    )


def get_board(ctx: Ctx, user: User, show_id: str) -> TicketsBoard:
    show = _box_office(ctx, user, show_id).show
    return _board(ctx, user, show, _setup(ctx, show))


def put_setup(ctx: Ctx, user: User, show_id: str, body: TicketSetupBody) -> TicketsBoard:
    show = _admin_show(ctx, user, show_id)
    if show.status == "archived":
        raise Conflict("This show is archived, so it can't be changed. Restore it first.")
    setup = _setup(ctx, show)
    terms = fee_terms(_account(ctx, show.theater_id))
    if body.on_sale and not body.types:
        raise Invalid("Add at least one kind of ticket before putting tickets on sale")
    names = [t.name.lower() for t in body.types]
    if len(set(names)) != len(names):
        raise Invalid("Two kinds of ticket have the same name")
    known = {t.type_id for t in setup.types}
    types = []
    for t in body.types:
        if terms.included and t.price_cents > 0 and net_per_ticket(t.price_cents, terms) <= 0:
            raise Invalid(f"{t.name}: the price has to be more than the online fee it includes")
        types.append(
            TicketType(
                type_id=t.type_id if t.type_id in known else new_id(),
                name=t.name,
                price_cents=t.price_cents,
                door_price_cents=t.door_price_cents if t.door_price_cents != t.price_cents else None,
            )
        )
    perf_ids = {p[0] for p in _performances(ctx, show)}
    updated = setup.model_copy(
        update={
            "on_sale": body.on_sale,
            "types": types,
            "capacity": body.capacity,
            "capacities": {k: v for k, v in body.capacities.items() if k in perf_ids},
            "closed": [c for c in body.closed if c in perf_ids],
            "reserve_allowed": body.reserve_allowed,
            "note": body.note,
            "updated_at": now_iso(),
        }
    )
    ctx.store.put(updated)
    return _board(ctx, user, show, updated)


def new_link(ctx: Ctx, user: User, show_id: str) -> TicketsBoard:
    """A fresh public link; the old one stops working."""
    show = _admin_show(ctx, user, show_id)
    setup = _setup(ctx, show)
    updated = setup.model_copy(update={"link_token": new_token(), "updated_at": now_iso()})
    ctx.store.put(updated, TicketLink(token=updated.link_token, show_id=show.show_id))
    ctx.store.delete(rec.link_key(setup.link_token))
    return _board(ctx, user, show, updated)


# ---- the box office ---------------------------------------------------------------------------------


def _perf(ctx: Ctx, show: Show, setup: TicketSetup, call_id: str) -> PerformanceView:
    found = next((p for p in _perf_views(ctx, show, setup) if p.call_id == call_id), None)
    if not found:
        raise NotFound("Performance not found")
    return found


def list_orders(ctx: Ctx, user: User, show_id: str, call_id: str) -> OrderList:
    show = _box_office(ctx, user, show_id).show
    setup = _setup(ctx, show)
    perf = _perf(ctx, show, setup, call_id)
    orders = [o for o in rec.orders_for(ctx.store, show_id, call_id) if o.status != "expired"]
    orders.sort(key=lambda o: ((o.name or "").lower(), o.created_at))
    perf = perf.model_copy(update={"checked_in": sum(o.checked_in for o in orders if o.holds)})
    return OrderList(performance=perf, orders=[order_view(o) for o in orders])


def _lines(
    setup: TicketSetup, body: list[LineBody], price: Literal["online", "door", "comp"]
) -> list[OrderLine]:
    by_id = {t.type_id: t for t in setup.types}
    lines = []
    for li in body:
        if li.qty == 0:
            continue
        t = by_id.get(li.type_id)
        if not t:
            raise Invalid("That kind of ticket isn't on sale")
        unit = 0 if price == "comp" else t.door_cents if price == "door" else t.price_cents
        lines.append(OrderLine(type_id=t.type_id, name=t.name, qty=li.qty, unit_cents=unit))
    if not lines:
        raise Invalid("Pick at least one ticket")
    if sum(li.qty for li in lines) > MAX_TICKETS_PER_ORDER:
        raise Invalid(f"You can get up to {MAX_TICKETS_PER_ORDER} tickets at a time")
    return lines


def _hold(ctx: Ctx, setup: TicketSetup, perf: PerformanceView, seats: int) -> None:
    if not rec.hold_seats(ctx.store, setup.show_id, perf.call_id, seats, perf.capacity):
        left = max(0, perf.capacity - rec.seats_taken(ctx.store, setup.show_id).get(perf.call_id, 0))
        raise Conflict("That performance is sold out" if left == 0 else f"Only {left} seats are left")


def _new_order(
    show: Show,
    perf: PerformanceView,
    lines: list[OrderLine],
    *,
    kind: rec.OrderKind,
    status: rec.OrderStatus,
    name: str | None,
    email: str | None,
    token: str,
    fee: int = 0,
    fee_included: bool = False,
    created_by: str | None = None,
    paid_by: str | None = None,
) -> TicketOrder:
    subtotal = sum(li.unit_cents * li.qty for li in lines)
    now = now_iso()
    return TicketOrder(
        order_id=new_id(),
        show_id=show.show_id,
        theater_id=show.theater_id,
        call_id=perf.call_id,
        date=perf.date,
        start=perf.start,
        name=name,
        email=email,
        kind=kind,
        status=status,
        lines=lines,
        subtotal_cents=subtotal,
        fee_cents=fee,
        fee_included=fee_included,
        total_cents=subtotal if fee_included else subtotal + fee,
        token_hash=sha256(token),
        created_by=created_by,
        paid_by=paid_by,
        created_at=now,
        updated_at=now,
    )


def _save_new(ctx: Ctx, order: TicketOrder) -> None:
    ctx.store.put(
        order,
        OrderRef(
            ref=order.token_hash,
            kind="token",
            show_id=order.show_id,
            call_id=order.call_id,
            order_id=order.order_id,
        ),
    )


def door_sale(ctx: Ctx, user: User, show_id: str, call_id: str, body: DoorSaleBody) -> OrderView:
    """A sale or comp at the box office: no card through us, no fee."""
    show = _box_office(ctx, user, show_id).show
    setup = _setup(ctx, show)
    perf = _perf(ctx, show, setup, call_id)
    lines = _lines(setup, body.lines, "comp" if body.kind == "comp" else "door")
    seats = sum(li.qty for li in lines)
    _hold(ctx, setup, perf, seats)
    token = new_token()
    order = _new_order(
        show,
        perf,
        lines,
        kind=body.kind,
        status="sold",
        name=body.name,
        email=body.email,
        token=token,
        created_by=user.user_id,
        paid_by=body.paid_by,
    )
    if body.checked_in:
        order = order.model_copy(update={"checked_in": seats, "checked_in_at": now_iso()})
    _save_new(ctx, order)
    if order.email:
        _send_confirmation(ctx, show, order, token)
    return order_view(order)


def _order(ctx: Ctx, show_id: str, order_id: str) -> TicketOrder:
    found = next((o for o in rec.orders_for(ctx.store, show_id) if o.order_id == order_id), None)
    if not found:
        raise NotFound("Order not found")
    return found


def check_in(ctx: Ctx, user: User, show_id: str, order_id: str, body: AdmitBody) -> OrderView:
    _box_office(ctx, user, show_id)
    order = _order(ctx, show_id, order_id)
    if not order.holds or order.status == "pending":
        raise Conflict("This order isn't paid or reserved, so it can't be checked in")
    count = min(body.count, order.tickets)
    updated = order.model_copy(
        update={
            "checked_in": count,
            "checked_in_at": (order.checked_in_at or now_iso()) if count else None,
            "updated_at": now_iso(),
        }
    )
    ctx.store.put(updated)
    return order_view(updated)


def _token_from(code: str) -> str:
    """A ticket QR code holds the order link (…/tickets/order/<token>); a bare token works too."""
    code = code.strip()
    if "/tickets/order/" in code:
        code = code.split("/tickets/order/", 1)[1]
    return code.split("?", 1)[0].split("#", 1)[0].strip("/")


def scan(ctx: Ctx, user: User, show_id: str, body: ScanBody) -> OrderView:
    _box_office(ctx, user, show_id)
    order = rec.order_by_ref(ctx.store, rec.order_token_key(sha256(_token_from(body.code))))
    if not order or order.show_id != show_id:
        raise NotFound("That isn't a ticket for this show")
    return order_view(order)


# ---- refunds and cancellations --------------------------------------------------------------------


def _charge_back(ctx: Ctx, order: TicketOrder, amount: int) -> None:
    """Pulls amount back from the company: from this sale's transfer while it lasts, the rest owed."""
    pulled = 0
    if order.transfer_id and ctx.payments and amount > 0:
        try:
            pulled = ctx.payments.reverse_transfer(order.transfer_id, amount)
        except PaymentError:
            pulled = 0
    rest = amount - pulled
    if rest > 0:
        account = _account(ctx, order.theater_id) or TicketAccount(
            theater_id=order.theater_id, updated_at=now_iso()
        )
        ctx.store.put(
            account.model_copy(update={"owed_cents": account.owed_cents + rest, "updated_at": now_iso()})
        )


def _end_order(ctx: Ctx, order: TicketOrder, *, performance_canceled: bool) -> TicketOrder:
    """Refunds or cancels one order and frees its seats."""
    if order.status == "paid" and order.total_cents > 0 and order.payment_intent_id:
        payments = _payments(ctx)
        # A canceled performance returns everything; otherwise the fee stays with us (when it was separate).
        amount = order.total_cents if performance_canceled or order.fee_included else order.subtotal_cents
        amount -= order.refunded_cents
        if amount > 0:
            try:
                payments.refund(order.payment_intent_id, amount, refund_fee=performance_canceled)
            except PaymentError as err:
                raise Conflict(f"Stripe couldn't refund {order.name or 'this order'}: {err}") from None
        # The company covers the refund; on a canceled performance also Stripe's kept card fee.
        _charge_back(ctx, order, amount + (order.stripe_fee_cents if performance_canceled else 0))
        updated = order.model_copy(
            update={"status": "refunded", "refunded_cents": order.refunded_cents + max(amount, 0)}
        )
    elif order.status == "pending":
        if order.stripe_session_id and ctx.payments:
            ctx.payments.expire_checkout(order.stripe_session_id)
        _release_recovery(ctx, order)
        updated = order.model_copy(update={"status": "canceled"})
    elif order.holds:
        updated = order.model_copy(update={"status": "canceled"})
    else:
        return order
    updated = updated.model_copy(update={"updated_at": now_iso()})
    ctx.store.put(updated)
    rec.release_seats(ctx.store, order.show_id, order.call_id, order.tickets)
    return updated


def refund_order(ctx: Ctx, user: User, show_id: str, order_id: str) -> OrderView:
    """Refunds an online order's ticket price (the fee is kept), or cancels a reservation, door sale or comp.
    Cash taken at the door is the box office's to hand back."""
    show = _admin_show(ctx, user, show_id)
    order = _order(ctx, show_id, order_id)
    if not order.holds:
        raise Conflict("This order is already refunded or canceled")
    ended = _end_order(ctx, order, performance_canceled=False)
    if ended.email:
        _send_ended(ctx, show, ended, canceled_show=False)
    return order_view(ended)


class Canceled(Model):
    refunded: int
    canceled: int
    board: TicketsBoard


def cancel_performance(ctx: Ctx, user: User, show_id: str, call_id: str) -> Canceled:
    """Takes a performance off sale and gives every buyer everything back, fee included."""
    show = _admin_show(ctx, user, show_id)
    setup = _setup(ctx, show)
    _perf(ctx, show, setup, call_id)
    if call_id not in setup.closed:
        setup = setup.model_copy(update={"closed": [*setup.closed, call_id], "updated_at": now_iso()})
        ctx.store.put(setup)
    refunded = canceled = 0
    for order in rec.orders_for(ctx.store, show_id, call_id):
        if not order.holds:
            continue
        was_paid = order.status == "paid"
        ended = _end_order(ctx, order, performance_canceled=True)
        refunded += was_paid
        canceled += not was_paid
        if ended.email and order.status != "pending":
            _send_ended(ctx, show, ended, canceled_show=True)
    return Canceled(refunded=refunded, canceled=canceled, board=_board(ctx, user, show, setup))


# ---- the public ticket page -----------------------------------------------------------------------


def _by_link(ctx: Ctx, token: str) -> tuple[Show, TicketSetup]:
    link = ctx.store.get(TicketLink, rec.link_key(token))
    show = ctx.store.get_show(link.show_id) if link else None
    setup = ctx.store.get(TicketSetup, rec.setup_key(show.show_id)) if show else None
    if not show or not setup or setup.link_token != token or not features.show_on(ctx, show, FEATURE):
        raise NotFound("This ticket page isn't available")
    return show, setup


def _theater(ctx: Ctx, show: Show) -> Theater | None:
    return ctx.store.get_theater(show.theater_id)


def public_tickets(ctx: Ctx, token: str) -> PublicTickets:
    show, setup = _by_link(ctx, token)
    account = _account(ctx, show.theater_id)
    theater = _theater(ctx, show)
    perfs = [p for p in _perf_views(ctx, show, setup) if not p.past and p.call_id not in setup.closed]
    return PublicTickets(
        show_name=show.name,
        theater_name=theater.name if theater else None,
        venue=show.venue,
        address=show.address,
        note=setup.note,
        performances=[
            PublicPerformance(
                call_id=p.call_id,
                date=p.date,
                start=p.start,
                title=p.title,
                left=p.left,
                sold_out=p.left == 0,
            )
            for p in perfs
        ],
        types=[
            PublicType(type_id=t.type_id, name=t.name, price_cents=t.price_cents, door_cents=t.door_cents)
            for t in setup.types
        ],
        fee=fee_terms(account),
        online=_online_ready(ctx, account),
        reserve=setup.reserve_allowed,
        on_sale=setup.on_sale and bool(perfs),
    )


def _recovery(ctx: Ctx, account: TicketAccount, company_share: int) -> int:
    """How much of what the company owes to add to this sale's application fee, set aside until it's paid."""
    take = max(0, min(account.owed_cents - account.held_cents, company_share))
    if take:
        ctx.store.put(
            account.model_copy(update={"held_cents": account.held_cents + take, "updated_at": now_iso()})
        )
    return take


def _release_recovery(ctx: Ctx, order: TicketOrder, paid: bool = False) -> None:
    if not order.recovered_cents:
        return
    account = _account(ctx, order.theater_id)
    if not account:
        return
    update: dict[str, Any] = {
        "held_cents": max(0, account.held_cents - order.recovered_cents),
        "updated_at": now_iso(),
    }
    if paid:
        update["owed_cents"] = max(0, account.owed_cents - order.recovered_cents)
    ctx.store.put(account.model_copy(update=update))


def place_order(ctx: Ctx, token: str, body: OrderBody) -> Placed:
    show, setup = _by_link(ctx, token)
    perf = next((p for p in _perf_views(ctx, show, setup) if p.call_id == body.call_id), None)
    if not perf or not perf.on_sale:
        raise Conflict("Tickets for that performance aren't on sale")
    account = _account(ctx, show.theater_id)
    if body.pay == "reserve":
        if not setup.reserve_allowed:
            raise Conflict("This show doesn't take reservations. Pay online, or buy at the box office.")
        lines = _lines(setup, body.lines, "door")
        _hold(ctx, setup, perf, sum(li.qty for li in lines))
        order_token = new_token()
        order = _new_order(
            show,
            perf,
            lines,
            kind="reserve",
            status="reserved",
            name=body.name,
            email=body.email,
            token=order_token,
        )
        _save_new(ctx, order)
        _send_confirmation(ctx, show, order, order_token)
        return Placed(order_token=order_token)

    lines = _lines(setup, body.lines, "online")
    terms = fee_terms(account)
    fee = fee_for(lines, terms)
    subtotal = sum(li.unit_cents * li.qty for li in lines)
    total = subtotal if terms.included else subtotal + fee
    if total and not _online_ready(ctx, account):
        raise Conflict(
            "This show isn't taking card payments online yet. Reserve and pay at the door instead."
        )
    if 0 < total < MIN_CHARGE_CENTS:
        raise Invalid(
            "Card payments have to be at least $0.50. Add a ticket, or reserve and pay at the door."
        )
    _hold(ctx, setup, perf, sum(li.qty for li in lines))
    order_token = new_token()
    order = _new_order(
        show,
        perf,
        lines,
        kind="online",
        status="pending" if total else "paid",
        name=body.name,
        email=body.email,
        token=order_token,
        fee=fee,
        fee_included=terms.included,
    )
    if not total:
        # Every ticket free: nothing to pay.
        _save_new(ctx, order)
        _send_confirmation(ctx, show, order, order_token)
        return Placed(order_token=order_token)

    assert account and account.stripe_account_id and ctx.payments
    recovered = _recovery(ctx, account, total - fee)
    order = order.model_copy(update={"recovered_cents": recovered})
    items = [
        LineItem(name=f"{show.name}: {li.name}", unit_cents=li.unit_cents, quantity=li.qty) for li in lines
    ]
    if not terms.included and fee:
        items.append(LineItem(name="Online convenience fee", unit_cents=fee, quantity=1))
    try:
        checkout = ctx.payments.create_checkout(
            CheckoutRequest(
                account_id=account.stripe_account_id,
                lines=items,
                application_fee_cents=fee + recovered,
                email=order.email or "",
                success_url=ctx.link(f"/tickets/order/{order_token}?paid=1"),
                cancel_url=ctx.link(f"/tickets/order/{order_token}?canceled=1"),
                expires_at=int(time.time()) + CHECKOUT_MINUTES * 60 + 30,
                metadata={"order_id": order.order_id, "show_id": show.show_id, "call_id": perf.call_id},
            )
        )
    except PaymentError as err:
        rec.release_seats(ctx.store, show.show_id, perf.call_id, order.tickets)
        _release_recovery(ctx, order)
        raise Conflict(f"Couldn't start the payment: {err}") from None
    order = order.model_copy(update={"stripe_session_id": checkout.session_id})
    _save_new(ctx, order)
    return Placed(order_token=order_token, checkout_url=checkout.url)


def _by_token(ctx: Ctx, token: str) -> tuple[Show, TicketOrder]:
    order = rec.order_by_ref(ctx.store, rec.order_token_key(sha256(token)))
    show = ctx.store.get_show(order.show_id) if order else None
    if not order or not show:
        raise NotFound("We couldn't find that order")
    return show, order


def _public_order(ctx: Ctx, show: Show, order: TicketOrder, token: str) -> PublicOrder:
    theater = _theater(ctx, show)
    setup = ctx.store.get(TicketSetup, rec.setup_key(show.show_id))
    return PublicOrder(
        show_name=show.name,
        theater_name=theater.name if theater else None,
        venue=show.venue,
        address=show.address,
        date=order.date,
        start=order.start,
        name=order.name,
        email=order.email,
        kind=order.kind,
        status=order.status,
        lines=order.lines,
        tickets=order.tickets,
        subtotal_cents=order.subtotal_cents,
        fee_cents=order.fee_cents,
        fee_included=order.fee_included,
        total_cents=order.total_cents,
        refunded_cents=order.refunded_cents,
        due_at_door_cents=order.total_cents if order.status == "reserved" else 0,
        checked_in=order.checked_in,
        qr_url=ctx.link(f"/api/public/ticket-orders/{token}/qr.png"),
        tickets_url=ctx.link(f"/tickets/{setup.link_token}") if setup else ctx.link("/"),
        can_cancel=order.status in ("reserved", "pending") and order.checked_in == 0,
    )


def public_order(ctx: Ctx, token: str) -> PublicOrder:
    show, order = _by_token(ctx, token)
    return _public_order(ctx, show, order, token)


def cancel_public_order(ctx: Ctx, token: str) -> PublicOrder:
    """A patron gives back a reservation, or abandons a payment they didn't finish."""
    show, order = _by_token(ctx, token)
    if order.status not in ("reserved", "pending") or order.checked_in:
        raise Conflict("This order can't be canceled here. Contact the box office.")
    ended = _end_order(ctx, order, performance_canceled=False)
    return _public_order(ctx, show, ended, token)


def qr_png(ctx: Ctx, token: str) -> bytes:
    _by_token(ctx, token)
    import segno

    out = io.BytesIO()
    segno.make(ctx.link(f"/tickets/order/{token}"), error="m").save(out, kind="png", scale=8, border=2)
    return out.getvalue()


# ---- Stripe webhooks ------------------------------------------------------------------------------


def webhook(ctx: Ctx, body: bytes, signature: str | None) -> None:
    payments = _payments(ctx)
    try:
        event = payments.parse_webhook(body, signature)
    except PaymentError as err:
        raise Invalid(str(err)) from None
    kind = str(event.get("type", ""))
    obj: dict[str, Any] = (event.get("data") or {}).get("object") or {}
    if kind in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        if obj.get("payment_status") == "paid":
            _paid(ctx, obj)
    elif kind in ("checkout.session.expired", "checkout.session.async_payment_failed"):
        _expired(ctx, obj)
    elif kind == "account.updated":
        ref = ctx.store.get(StripeAccountRef, rec.stripe_account_key(str(obj.get("id", ""))))
        account = _account(ctx, ref.theater_id) if ref else None
        if account:
            ctx.store.put(
                account.model_copy(
                    update={
                        "charges_enabled": bool(obj.get("charges_enabled")),
                        "details_submitted": bool(obj.get("details_submitted")),
                        "updated_at": now_iso(),
                    }
                )
            )
    elif kind == "charge.dispute.created":
        _disputed(ctx, obj, lost=False)
    elif kind == "charge.dispute.closed" and obj.get("status") == "lost":
        _disputed(ctx, obj, lost=True)


def _session_order(ctx: Ctx, obj: dict[str, Any]) -> TicketOrder | None:
    meta = obj.get("metadata") or {}
    show_id, call_id, order_id = meta.get("show_id"), meta.get("call_id"), meta.get("order_id")
    if not (show_id and call_id and order_id):
        return None
    order = ctx.store.get(TicketOrder, rec.order_key(show_id, call_id, order_id))
    if order and order.stripe_session_id and order.stripe_session_id != obj.get("id"):
        return None
    return order


def _paid(ctx: Ctx, obj: dict[str, Any]) -> None:
    order = _session_order(ctx, obj)
    if not order or order.status not in ("pending", "expired", "canceled"):
        return  # Unknown, or already handled (Stripe can send an event twice).
    pi = str(obj.get("payment_intent") or "")
    details = None
    if pi and ctx.payments:
        try:
            details = ctx.payments.payment_details(pi)
        except PaymentError:
            details = None
    if order.status != "pending":
        # Paid after the hold ran out: count the seats again; the box office sorts out any overbooking.
        rec.hold_seats(ctx.store, order.show_id, order.call_id, order.tickets, 10**6)
    updated = order.model_copy(
        update={
            "status": "paid",
            "payment_intent_id": pi or None,
            "transfer_id": details.transfer_id if details else None,
            "stripe_fee_cents": details.stripe_fee_cents if details else 0,
            "updated_at": now_iso(),
        }
    )
    refs: list[Model] = [updated]
    if pi:
        refs.append(
            OrderRef(
                ref=pi, kind="payment", show_id=order.show_id, call_id=order.call_id, order_id=order.order_id
            )
        )
    ctx.store.put(*refs)
    _release_recovery(ctx, order, paid=True)
    show = ctx.store.get_show(order.show_id)
    if show:
        _send_confirmation(ctx, show, updated, None)


def _expired(ctx: Ctx, obj: dict[str, Any]) -> None:
    order = _session_order(ctx, obj)
    if not order or order.status != "pending":
        return
    ctx.store.put(order.model_copy(update={"status": "expired", "updated_at": now_iso()}))
    rec.release_seats(ctx.store, order.show_id, order.call_id, order.tickets)
    _release_recovery(ctx, order)


def _disputed(ctx: Ctx, obj: dict[str, Any], *, lost: bool) -> None:
    pi = str(obj.get("payment_intent") or "")
    order = rec.order_by_ref(ctx.store, rec.payment_key(pi)) if pi else None
    if not order:
        return
    if not lost:
        ctx.store.put(order.model_copy(update={"disputed": True, "updated_at": now_iso()}))
        return
    if order.status == "refunded" and order.refunded_cents >= order.total_cents:
        return
    # Lost: Stripe took the payment back from us, plus its dispute fee. The company covers both.
    _charge_back(ctx, order, order.total_cents - order.refunded_cents + DISPUTE_FEE_CENTS)
    ctx.store.put(
        order.model_copy(
            update={
                "status": "refunded",
                "disputed": True,
                "refunded_cents": order.total_cents,
                "updated_at": now_iso(),
            }
        )
    )
    rec.release_seats(ctx.store, order.show_id, order.call_id, order.tickets)


# ---- emails -------------------------------------------------------------------------------------


def _tickets_url(ctx: Ctx, show: Show) -> str:
    setup = ctx.store.get(TicketSetup, rec.setup_key(show.show_id))
    return ctx.link(f"/tickets/{setup.link_token}") if setup else ctx.link("/")


def _money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def _summary(order: TicketOrder) -> list[str]:
    lines = [
        f"{li.qty} × {li.name}" + (f" ({_money(li.unit_cents)} each)" if li.unit_cents else " (free)")
        for li in order.lines
    ]
    if order.fee_cents and not order.fee_included:
        lines.append(f"Online convenience fee: {_money(order.fee_cents)}")
    return lines


def _send_confirmation(ctx: Ctx, show: Show, order: TicketOrder, token: str | None) -> None:
    """The order email: what they have, when, and the QR code to show at the door."""
    if not order.email:
        return
    if token is None:
        # From a webhook: make a fresh link (the old one keeps working too) since only its hash is stored.
        token = new_token()
        ctx.store.put(
            OrderRef(
                ref=sha256(token),
                kind="token",
                show_id=order.show_id,
                call_id=order.call_id,
                order_id=order.order_id,
            )
        )
    url = ctx.link(f"/tickets/order/{token}")
    qr = ctx.link(f"/api/public/ticket-orders/{token}/qr.png")
    when = f"{_pretty_date(order.date)} at {_pretty_time(order.start)}"
    where = show.venue or ""
    if order.status == "reserved":
        heading = "Your seats are reserved"
        money = f"Pay {_money(order.total_cents)} at the door."
    elif order.kind == "online":
        heading = "You're going to the show"
        money = f"Paid {_money(order.total_cents)}." if order.total_cents else "No charge."
    else:
        heading = "Your tickets"
        money = ""
    detail = _summary(order)
    text_body = "\n".join(
        [
            f"{show.name}",
            when,
            *([where] if where else []),
            "",
            *detail,
            money,
            "",
            "Show this at the door:",
            url,
        ]
    )
    from html import escape

    html_body = (
        f"<strong>{escape(show.name)}</strong><br>{escape(when)}"
        + (f"<br>{escape(where)}" if where else "")
        + "<br><br>"
        + "<br>".join(escape(d) for d in detail)
        + (f"<br>{escape(money)}" if money else "")
        + f'<br><br><img src="{escape(qr)}" width="200" height="200" alt="Ticket QR code" '
        'style="display:block;border:0">' + "<br>Show this code (or your name) at the door."
    )
    ctx.mailer.send(
        Email(
            to=order.email,
            subject=f"{show.name}: {heading.lower()}",
            text=text_body,
            html=_layout(heading, html_body, "View your tickets", url),
        )
    )


def _send_ended(ctx: Ctx, show: Show, order: TicketOrder, *, canceled_show: bool) -> None:
    if not order.email:
        return
    when = f"{_pretty_date(order.date)} at {_pretty_time(order.start)}"
    if canceled_show:
        heading = "This performance is canceled"
        line = f"{show.name} on {when} is canceled. We're sorry."
    else:
        heading = "Your order is canceled"
        line = f"Your order for {show.name} on {when} is canceled."
    if order.refunded_cents:
        line += f" {_money(order.refunded_cents)} is on its way back to your card (it can take 5 to 10 days)."
    ctx.mailer.send(
        Email(
            to=order.email,
            subject=f"{show.name}: {heading.lower()}",
            text=line,
            html=_layout(heading, line, "See the ticket page", _tickets_url(ctx, show)),
        )
    )
