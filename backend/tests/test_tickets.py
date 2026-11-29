import json
import time
from typing import Any

import pytest

from places_please.payments import sign
from places_please.services import tickets
from tests.client import DIRECTOR, Client, join
from tests.fakes import FakeMailer
from tests.test_schedule import _show

ADULT, STUDENT = 1500, 1000


def _theater(call: Client, show: dict[str, Any]) -> str:
    return str(call.ok(DIRECTOR, "GET", f"/api/shows/{show['id']}")["show"]["theaterId"])


def _hook(call: Client, kind: str, obj: dict[str, Any]) -> tuple[int, Any]:
    body = json.dumps({"type": kind, "data": {"object": obj}})
    sig = sign(body.encode(), call.payments.webhook_secret, int(time.time()))
    return call(None, "POST", "/api/public/stripe/webhook", raw_body=body, headers={"stripe-signature": sig})


def _on_sale(call: Client, mailer: FakeMailer, **setup: Any) -> dict[str, Any]:
    """Midsummer with its three performances (Dec 4-6) published and tickets on sale."""
    show = _show(call, mailer)
    call.ok(DIRECTOR, "POST", f"{show['base']}/tech-calls", {"start": "18:00", "end": "22:00"})
    call.ok(DIRECTOR, "POST", f"{show['base']}/schedule/publish", {"from": "2026-11-29", "to": "2026-12-06"})
    board = call.ok(DIRECTOR, "GET", f"{show['base']}/tickets")
    assert [p["date"] for p in board["performances"]] == ["2026-12-04", "2026-12-05", "2026-12-06"]
    body = {
        "onSale": True,
        "capacity": 10,
        "types": [
            {"name": "Adult", "priceCents": ADULT, "doorPriceCents": 1800},
            {"name": "Student", "priceCents": STUDENT},
        ],
        **setup,
    }
    board = call.ok(DIRECTOR, "PUT", f"{show['base']}/tickets/setup", body)
    token = board["link"].split("/tickets/")[1]
    types = {t["name"]: t["typeId"] for t in board["types"]}
    return {
        **show,
        "board": board,
        "token": token,
        "types": types,
        "perf": board["performances"][0]["callId"],
    }


def _connect(call: Client, show: dict[str, Any]) -> str:
    theater = _theater(call, show)
    link = call.ok(DIRECTOR, "POST", f"/api/theaters/{theater}/tickets/account/connect")["url"]
    acct = link.rsplit("/", 1)[1]
    assert (
        _hook(call, "account.updated", {"id": acct, "charges_enabled": True, "details_submitted": True})[0]
        == 204
    )
    return theater


def _order(
    call: Client, show: dict[str, Any], pay: str, adults: int = 2, students: int = 1, **extra: Any
) -> Any:
    body = {
        "callId": show["perf"],
        "lines": [
            {"typeId": show["types"]["Adult"], "qty": adults},
            {"typeId": show["types"]["Student"], "qty": students},
        ],
        "name": "Sam Rivera",
        "email": "patron@example.org",
        "pay": pay,
        **extra,
    }
    return call(None, "POST", f"/api/public/tickets/{show['token']}/orders", body)


def _pay(call: Client, n: int) -> None:
    """Stripe says checkout session cs_<n> was paid."""
    req = call.payments.checkouts[n - 1]
    obj = {"id": f"cs_{n}", "payment_status": "paid", "payment_intent": f"pi_{n}", "metadata": req.metadata}
    assert _hook(call, "checkout.session.completed", obj)[0] == 204


def test_reserve_and_pay_at_the_door_with_no_fee(call: Client, mailer: FakeMailer) -> None:
    show = _on_sale(call, mailer)
    page = call.ok(None, "GET", f"/api/public/tickets/{show['token']}")
    assert page["onSale"] and page["reserve"] and not page["online"]
    assert page["performances"][0]["left"] == 10
    assert {t["name"]: (t["priceCents"], t["doorCents"]) for t in page["types"]} == {
        "Adult": (1500, 1800),
        "Student": (1000, 1000),
    }

    # Card payment waits for Stripe; a reservation works now, at the door price, with no fee.
    status, err = _order(call, show, "online")
    assert status == 409 and "Reserve" in err["error"]
    placed = call.ok(
        None,
        "POST",
        f"/api/public/tickets/{show['token']}/orders",
        {
            "callId": show["perf"],
            "lines": [{"typeId": show["types"]["Adult"], "qty": 2}],
            "name": "Sam Rivera",
            "email": "patron@example.org",
            "pay": "reserve",
        },
    )
    assert "checkoutUrl" not in placed
    order = call.ok(None, "GET", f"/api/public/ticket-orders/{placed['orderToken']}")
    assert (order["status"], order["totalCents"], order["feeCents"], order["dueAtDoorCents"]) == (
        "reserved",
        3600,
        0,
        3600,
    )
    email = mailer.sent[-1]
    assert email.to == "patron@example.org" and "reserved" in email.subject
    assert f"/api/public/ticket-orders/{placed['orderToken']}/qr.png" in email.html

    qr = call(None, "GET", f"/api/public/ticket-orders/{placed['orderToken']}/qr.png")
    assert qr[0] == 200

    # Seats are counted; asking for more than are left is refused.
    assert call.ok(None, "GET", f"/api/public/tickets/{show['token']}")["performances"][0]["left"] == 8
    status, err = _order(call, show, "reserve", adults=9, students=0)
    assert status == 409 and err["error"] == "Only 8 seats are left"

    # The patron gives the seats back.
    canceled = call.ok(None, "DELETE", f"/api/public/ticket-orders/{placed['orderToken']}")
    assert canceled["status"] == "canceled"
    assert call.ok(None, "GET", f"/api/public/tickets/{show['token']}")["performances"][0]["left"] == 10


def test_paying_online_adds_the_fee_and_splits_the_money(call: Client, mailer: FakeMailer) -> None:
    show = _on_sale(call, mailer)
    _connect(call, show)
    placed = _order(call, show, "online")[1]
    assert placed["checkoutUrl"] == "https://checkout.stripe.test/cs_1"

    # 2 adults + 1 student = $40; fee $1 x 3 + 3% of $40 = $4.20, kept by us as the application fee.
    req = call.payments.checkouts[0]
    assert [(li.name, li.unit_cents, li.quantity) for li in req.lines][-1] == (
        "Online convenience fee",
        420,
        1,
    )
    assert sum(li.unit_cents * li.quantity for li in req.lines) == 4420
    assert req.application_fee_cents == 420 and req.account_id == "acct_1"
    pending = call.ok(None, "GET", f"/api/public/ticket-orders/{placed['orderToken']}")
    assert pending["status"] == "pending" and pending["totalCents"] == 4420

    _pay(call, 1)
    _pay(call, 1)  # Stripe may send it twice.
    paid = call.ok(None, "GET", f"/api/public/ticket-orders/{placed['orderToken']}")
    assert paid["status"] == "paid"
    assert [e.subject for e in mailer.sent].count("Our Town: you're going to the show") == 1

    # At the door: scan the QR (the order link) and let them in.
    link = f"https://places-please.test/tickets/order/{placed['orderToken']}"
    found = call.ok(DIRECTOR, "POST", f"{show['base']}/tickets/scan", {"code": link})
    assert found["name"] == "Sam Rivera" and found["tickets"] == 3
    admitted = call.ok(
        DIRECTOR, "POST", f"{show['base']}/tickets/orders/{found['orderId']}/admit", {"count": 3}
    )
    assert admitted["checkedIn"] == 3
    listing = call.ok(DIRECTOR, "GET", f"{show['base']}/tickets/performances/{show['perf']}/orders")
    assert listing["performance"]["checkedIn"] == 3 and listing["performance"]["left"] == 7

    # A normal refund returns the ticket price; the fee stays. The company's share is pulled back.
    refunded = call.ok(DIRECTOR, "POST", f"{show['base']}/tickets/orders/{found['orderId']}/refund")
    assert refunded["status"] == "refunded" and refunded["refundedCents"] == 4000
    assert call.payments.refunds == [("pi_1", 4000, False)]
    assert call.payments.transfers["tr_1"] == [4000, 4000]
    assert mailer.sent[-1].subject == "Our Town: your order is canceled"


def test_an_unfinished_payment_frees_its_seats(call: Client, mailer: FakeMailer) -> None:
    show = _on_sale(call, mailer)
    _connect(call, show)
    _order(call, show, "online")
    assert call.ok(None, "GET", f"/api/public/tickets/{show['token']}")["performances"][0]["left"] == 7
    req = call.payments.checkouts[0]
    assert _hook(call, "checkout.session.expired", {"id": "cs_1", "metadata": req.metadata})[0] == 204
    assert call.ok(None, "GET", f"/api/public/tickets/{show['token']}")["performances"][0]["left"] == 10


def test_a_canceled_performance_refunds_everything_and_the_company_covers_it(
    call: Client, mailer: FakeMailer
) -> None:
    show = _on_sale(call, mailer)
    theater = _connect(call, show)
    call.payments.stripe_fee = 158  # 2.9% + 30c of $44.20
    _order(call, show, "online")
    _pay(call, 1)
    _order(call, show, "reserve", adults=1, students=0)

    result = call.ok(DIRECTOR, "POST", f"{show['base']}/tickets/performances/{show['perf']}/cancel")
    assert (result["refunded"], result["canceled"]) == (1, 1)
    assert call.payments.refunds == [("pi_1", 4420, True)]
    # The $40 transfer comes back; the refunded $4.20 fee and Stripe's kept $1.58 are owed.
    assert call.payments.transfers["tr_1"] == [4000, 4000]
    account = call.ok(DIRECTOR, "GET", f"/api/theaters/{theater}/tickets/account")
    assert account["owedCents"] == 420 + 158
    assert all(
        p["callId"] != show["perf"]
        for p in call.ok(None, "GET", f"/api/public/tickets/{show['token']}")["performances"]
    )

    # The next online sale pays it back out of the company's share.
    show["perf"] = result["board"]["performances"][1]["callId"]
    _order(call, show, "online", adults=1, students=0)
    req = call.payments.checkouts[1]
    fee = 100 + 45
    assert req.application_fee_cents == fee + 578
    _pay(call, 2)
    assert call.ok(DIRECTOR, "GET", f"/api/theaters/{theater}/tickets/account")["owedCents"] == 0


def test_fee_included_in_the_price(call: Client, mailer: FakeMailer) -> None:
    show = _on_sale(call, mailer)
    theater = _connect(call, show)
    call.ok(DIRECTOR, "PATCH", f"/api/theaters/{theater}/tickets/account", {"feeIncluded": True})
    board = call.ok(DIRECTOR, "GET", f"{show['base']}/tickets")
    # The company sees what it keeps from each online ticket: $15 - ($1 + 45c).
    assert {t["name"]: t["netOnlineCents"] for t in board["types"]}["Adult"] == 1355

    placed = _order(call, show, "online", adults=1, students=0)[1]
    req = call.payments.checkouts[0]
    assert [(li.unit_cents, li.quantity) for li in req.lines] == [(1500, 1)]
    assert req.application_fee_cents == 145
    order = call.ok(None, "GET", f"/api/public/ticket-orders/{placed['orderToken']}")
    assert (order["totalCents"], order["feeIncluded"]) == (1500, True)

    # A price can't be lower than the fee it includes.
    status, err = call(
        DIRECTOR,
        "PUT",
        f"{show['base']}/tickets/setup",
        {
            "onSale": True,
            "capacity": 10,
            "types": [{"name": "Kid", "priceCents": 100}],
        },
    )
    assert status == 400 and "more than the online fee" in err["error"]


def test_box_office_access_and_door_sales(call: Client, mailer: FakeMailer) -> None:
    show = _on_sale(call, mailer)
    board_path = f"{show['base']}/tickets"
    assert call("maya@example.org", "GET", board_path)[0] == 403
    # Only company admins change prices; a box office tick lets someone work the door.
    usher = join(call, mailer, show["id"], "usher@example.org", role="crew")
    call.ok(DIRECTOR, "PATCH", f"/api/shows/{show['id']}/members/{usher}", {"access": {"box_office": True}})
    board = call.ok("usher@example.org", "GET", board_path)
    assert board["canEdit"] is False and board["canRefund"] is False
    assert (
        call(
            "usher@example.org", "PUT", f"{board_path}/setup", {"onSale": False, "capacity": 5, "types": []}
        )[0]
        == 403
    )

    sale = call.ok(
        "usher@example.org",
        "POST",
        f"{board_path}/performances/{show['perf']}/orders",
        {"lines": [{"typeId": show["types"]["Adult"], "qty": 2}], "paidBy": "cash"},
    )
    # Door price, no fee, already in.
    assert (sale["totalCents"], sale["feeCents"], sale["checkedIn"], sale["status"]) == (3600, 0, 2, "sold")
    comp = call.ok(
        "usher@example.org",
        "POST",
        f"{board_path}/performances/{show['perf']}/orders",
        {"lines": [{"typeId": show["types"]["Adult"], "qty": 1}], "kind": "comp", "name": "Critic"},
    )
    assert comp["totalCents"] == 0
    listing = call.ok("usher@example.org", "GET", f"{board_path}/performances/{show['perf']}/orders")
    assert listing["performance"]["left"] == 7 and listing["performance"]["checkedIn"] == 3
    assert call("usher@example.org", "POST", f"{board_path}/orders/{sale['orderId']}/refund")[0] == 403


def test_webhooks_must_be_signed(call: Client) -> None:
    status, err = call(
        None, "POST", "/api/public/stripe/webhook", raw_body="{}", headers={"stripe-signature": "t=1,v1=nope"}
    )
    assert status == 400


def test_fee_math() -> None:
    terms = tickets.FeeTerms(per_ticket_cents=100, percent_bps=300, included=False)
    lines = [
        tickets.OrderLine(type_id="a", name="Adult", qty=2, unit_cents=1500),
        tickets.OrderLine(type_id="f", name="Free", qty=1, unit_cents=0),
    ]
    # Free tickets carry no per-ticket fee.
    assert tickets.fee_for(lines, terms) == 200 + 90
    assert tickets.net_per_ticket(1500, terms) == 1500
    assert tickets.net_per_ticket(1500, terms.model_copy(update={"included": True})) == 1355


@pytest.mark.feature_defaults
def test_ticket_sales_start_switched_off(call: Client, mailer: FakeMailer) -> None:
    show = _show(call, mailer)
    status, err = call(DIRECTOR, "GET", f"{show['base']}/tickets")
    assert status == 403 and "Ticket sales" in err["error"]


def test_ticket_fees_cli(call: Client, mailer: FakeMailer, capsys: pytest.CaptureFixture[str]) -> None:
    from unittest.mock import patch

    from places_please import ticket_fees

    theater_id = _theater(call, _show(call, mailer))
    with patch.object(ticket_fees, "DynamoStore", lambda _table: call.ctx.store):
        ticket_fees.main(["--table", "t", theater_id, "--per-ticket", "0.75", "--percent", "2.5"])
        assert capsys.readouterr().out.strip().endswith("$0.75 per ticket + 2.5% (override)")
        ticket_fees.main(["--table", "t", theater_id, "--percent", "2"])
        assert capsys.readouterr().out.strip().endswith("$0.75 per ticket + 2% (override)")
        ticket_fees.main(["--table", "t", theater_id, "--default"])
        assert capsys.readouterr().out.strip().endswith("$1.00 per ticket + 3% (platform default)")
