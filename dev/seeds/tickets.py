"""Ticket sales for Midsummer: prices, a few reservations and a door sale on opening night.

There's no Stripe locally, so the ticket page offers reservations (pay at the door) only."""

from places_please.models import User
from places_please.services import tickets
from places_please.services.base import Ctx

ORDER = 30


def seed(ctx: Ctx, director: User, users: dict[str, User]) -> None:
    board = tickets.put_setup(
        ctx,
        director,
        "midsummer",
        tickets.TicketSetupBody(
            on_sale=True,
            capacity=120,
            types=[
                tickets.TypeBody(name="Adult", price_cents=1800, door_price_cents=2000),
                tickets.TypeBody(name="Student or senior", price_cents=1200),
                tickets.TypeBody(name="Child (under 12)", price_cents=800),
            ],
            note="Runs about 2 hours with one intermission. Free parking behind the hall.",
        ),
    )
    token = board.link.rsplit("/", 1)[1]
    adult, student, child = (t.type_id for t in board.types)
    opening = board.performances[0].call_id
    for name, email, lines in (
        ("Priya Shah", "priya@example.com", [(adult, 2)]),
        ("Dan Okafor", "dan@example.com", [(adult, 2), (child, 2)]),
        ("Lou Brennan", "lou@example.com", [(student, 1)]),
    ):
        tickets.place_order(
            ctx,
            token,
            tickets.OrderBody(
                call_id=opening,
                lines=[tickets.LineBody(type_id=t, qty=q) for t, q in lines],
                name=name,
                email=email,
                pay="reserve",
            ),
        )
    tickets.door_sale(
        ctx,
        director,
        "midsummer",
        opening,
        tickets.DoorSaleBody(lines=[tickets.LineBody(type_id=adult, qty=2)], paid_by="Cash", name="Walk-up"),
    )
