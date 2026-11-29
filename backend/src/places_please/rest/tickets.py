from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from places_please.models import User
from places_please.rest import UserDep
from places_please.services import tickets as service
from places_please.services.base import Ctx

# Refused while the company has this switched off (see services/features.py).
FEATURE = "tickets"
# Orders hold patrons' names and emails: not offered to API keys.
PUBLIC_API = False


def router(ctx: Ctx, current_user: UserDep, base: str = "/api") -> APIRouter:
    r = APIRouter(prefix=base)
    CurrentUser = Annotated[User, Depends(current_user)]

    # ---- the company's Stripe account ----

    @r.get("/theaters/{theater_id}/tickets/account", response_model=service.AccountView)
    def get_account(theater_id: str, user: CurrentUser) -> service.AccountView:
        return service.get_account(ctx, user, theater_id)

    @r.patch("/theaters/{theater_id}/tickets/account", response_model=service.AccountView)
    def update_account(theater_id: str, user: CurrentUser, body: service.AccountBody) -> service.AccountView:
        return service.update_account(ctx, user, theater_id, body)

    @r.post("/theaters/{theater_id}/tickets/account/connect", response_model=service.StripeLink)
    def connect_stripe(theater_id: str, user: CurrentUser) -> service.StripeLink:
        return service.connect_stripe(ctx, user, theater_id)

    @r.post("/theaters/{theater_id}/tickets/account/refresh", response_model=service.AccountView)
    def refresh_account(theater_id: str, user: CurrentUser) -> service.AccountView:
        return service.refresh_account(ctx, user, theater_id)

    @r.post("/theaters/{theater_id}/tickets/account/dashboard", response_model=service.StripeLink)
    def stripe_dashboard(theater_id: str, user: CurrentUser) -> service.StripeLink:
        return service.stripe_dashboard(ctx, user, theater_id)

    # ---- a show's tickets ----

    @r.get("/shows/{show_id}/tickets", response_model=service.TicketsBoard, response_model_exclude_none=True)
    def get_board(show_id: str, user: CurrentUser) -> service.TicketsBoard:
        return service.get_board(ctx, user, show_id)

    @r.put(
        "/shows/{show_id}/tickets/setup",
        response_model=service.TicketsBoard,
        response_model_exclude_none=True,
    )
    def put_setup(show_id: str, user: CurrentUser, body: service.TicketSetupBody) -> service.TicketsBoard:
        return service.put_setup(ctx, user, show_id, body)

    @r.post(
        "/shows/{show_id}/tickets/link", response_model=service.TicketsBoard, response_model_exclude_none=True
    )
    def new_link(show_id: str, user: CurrentUser) -> service.TicketsBoard:
        return service.new_link(ctx, user, show_id)

    @r.get(
        "/shows/{show_id}/tickets/performances/{call_id}/orders",
        response_model=service.OrderList,
        response_model_exclude_none=True,
    )
    def list_orders(show_id: str, call_id: str, user: CurrentUser) -> service.OrderList:
        return service.list_orders(ctx, user, show_id, call_id)

    @r.post(
        "/shows/{show_id}/tickets/performances/{call_id}/orders",
        status_code=201,
        response_model=service.OrderView,
        response_model_exclude_none=True,
    )
    def door_sale(
        show_id: str, call_id: str, user: CurrentUser, body: service.DoorSaleBody
    ) -> service.OrderView:
        return service.door_sale(ctx, user, show_id, call_id, body)

    @r.post(
        "/shows/{show_id}/tickets/performances/{call_id}/cancel",
        response_model=service.Canceled,
        response_model_exclude_none=True,
    )
    def cancel_performance(show_id: str, call_id: str, user: CurrentUser) -> service.Canceled:
        return service.cancel_performance(ctx, user, show_id, call_id)

    @r.post(
        "/shows/{show_id}/tickets/scan", response_model=service.OrderView, response_model_exclude_none=True
    )
    def scan(show_id: str, user: CurrentUser, body: service.ScanBody) -> service.OrderView:
        return service.scan(ctx, user, show_id, body)

    @r.post(
        "/shows/{show_id}/tickets/orders/{order_id}/admit",
        response_model=service.OrderView,
        response_model_exclude_none=True,
    )
    def check_in(
        show_id: str, order_id: str, user: CurrentUser, body: service.AdmitBody
    ) -> service.OrderView:
        return service.check_in(ctx, user, show_id, order_id, body)

    @r.post(
        "/shows/{show_id}/tickets/orders/{order_id}/refund",
        response_model=service.OrderView,
        response_model_exclude_none=True,
    )
    def refund(show_id: str, order_id: str, user: CurrentUser) -> service.OrderView:
        return service.refund_order(ctx, user, show_id, order_id)

    return r


def extra_routers(ctx: Ctx, current_user: UserDep) -> list[APIRouter]:
    """The public ticket page, a patron's order link, and Stripe's webhook: no account involved."""
    r = APIRouter(prefix="/api/public")

    @r.get("/tickets/{token}", response_model=service.PublicTickets, response_model_exclude_none=True)
    def public_tickets(token: str) -> service.PublicTickets:
        return service.public_tickets(ctx, token)

    @r.post(
        "/tickets/{token}/orders",
        status_code=201,
        response_model=service.Placed,
        response_model_exclude_none=True,
    )
    def place_order(token: str, body: service.OrderBody) -> service.Placed:
        return service.place_order(ctx, token, body)

    @r.get("/ticket-orders/{token}", response_model=service.PublicOrder, response_model_exclude_none=True)
    def public_order(token: str) -> service.PublicOrder:
        return service.public_order(ctx, token)

    @r.delete("/ticket-orders/{token}", response_model=service.PublicOrder, response_model_exclude_none=True)
    def cancel_order(token: str) -> service.PublicOrder:
        return service.cancel_public_order(ctx, token)

    @r.get("/ticket-orders/{token}/qr.png", response_class=Response)
    def order_qr(token: str) -> Response:
        return Response(
            service.qr_png(ctx, token),
            media_type="image/png",
            headers={"cache-control": "private, max-age=86400"},
        )

    @r.post("/stripe/webhook", status_code=204, include_in_schema=False)
    async def stripe_webhook(request: Request) -> Response:
        service.webhook(ctx, await request.body(), request.headers.get("stripe-signature"))
        return Response(status_code=204)

    return [r]
