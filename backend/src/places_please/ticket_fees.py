"""Set Places, Please's online convenience fee for one company (companies can't change their own rate).

    uv run python -m places_please.ticket_fees --table <table> <theater_id>                  # show it
    uv run python -m places_please.ticket_fees --table <table> <theater_id> --per-ticket 0.75 --percent 2.5
    uv run python -m places_please.ticket_fees --table <table> <theater_id> --default        # back to ours

The platform default comes from TICKET_FEE_PER_TICKET_CENTS and TICKET_FEE_PERCENT_BPS ($1.00 + 3% unless
set). A new rate applies to checkouts started after it's saved.
"""

from __future__ import annotations

import argparse
from decimal import Decimal

from places_please.mailer import Email
from places_please.services import tickets
from places_please.services.base import Ctx
from places_please.store import DynamoStore


class _NoMail:
    def send(self, email: Email) -> None:
        raise RuntimeError("ticket_fees doesn't send email")


def _cents(dollars: str) -> int:
    return int(Decimal(dollars.lstrip("$")) * 100)


def _bps(percent: str) -> int:
    return int(Decimal(percent.rstrip("%")) * 100)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--table", required=True, help="the stack's DynamoDB table name")
    parser.add_argument("theater_id")
    parser.add_argument("--per-ticket", type=_cents, help="dollars per paid ticket, e.g. 0.75")
    parser.add_argument("--percent", type=_bps, help="percent of the ticket price, e.g. 2.5")
    parser.add_argument(
        "--default", action="store_true", help="drop the override and use the platform default"
    )
    args = parser.parse_args(argv)

    ctx = Ctx(store=DynamoStore(args.table), mailer=_NoMail(), app_url="")
    current = tickets.get_company_fee(ctx, args.theater_id)
    if args.default:
        current = tickets.set_company_fee(ctx, args.theater_id, None, None)
    elif args.per_ticket is not None or args.percent is not None:
        current = tickets.set_company_fee(
            ctx,
            args.theater_id,
            args.per_ticket if args.per_ticket is not None else current.fee_per_ticket_cents,
            args.percent if args.percent is not None else current.fee_percent_bps,
        )
    terms = tickets.fee_terms(current)
    override = current.fee_per_ticket_cents is not None or current.fee_percent_bps is not None
    print(
        f"{args.theater_id}: ${terms.per_ticket_cents / 100:.2f} per ticket + {terms.percent_bps / 100:g}%"
        f" ({'override' if override else 'platform default'})"
    )


if __name__ == "__main__":
    main()
