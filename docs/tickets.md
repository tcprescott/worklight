# Ticket sales

Companies can sell tickets to their performances through Places, Please. It's optional twice over: a company
turns it on with the **Ticket sales** switch (off by default), and patrons can always reserve and pay at the
door, or buy at the box office, with no fee. Only patrons who choose to pay online pay the convenience fee.

## How the money moves

- Payments go through **Stripe Connect (Express)**. Each company connects its own Stripe account from
  **Company → Ticket settings**, and is the merchant of record (destination charges with `on_behalf_of`).
- Our convenience fee is the charge's **application fee**: $1.00 per paid ticket + 3% of the ticket price by
  default. Stripe's card fee comes out of our fee, so the company gets its full ticket price.
- A company can **include the fee in its prices** instead. Patrons see one price; the fee comes out of the
  company's share, and each show's ticket settings show what the company keeps per ticket.
- Each ticket type has an online price and an optional, different **door price**. Reservations are paid at
  the door price.
- **Refunds** by the company return the ticket price; we keep the fee. When the company **cancels a
  performance**, patrons get everything back, and the company covers the refunded fee and Stripe's kept card
  fee. **Lost chargebacks** cost the company the disputed amount plus Stripe's $15 dispute fee. Anything we
  can't reverse from the original transfer is taken from the company's next online sales (shown on its
  ticket settings page).

## Setting up Stripe for a deployment

Until these are in place, ticket sales still work for reservations, door sales and comps; companies just
can't connect Stripe.

1. In the Stripe dashboard for the Places, Please platform account, turn on **Connect** with **Express**
   accounts, and fill in the platform profile and branding (patrons see it on the checkout page).
2. Add a webhook endpoint at `https://<your site>/api/public/stripe/webhook`. Choose "Events on Connected
   accounts" **and** "Events on your account", with these events:
   `checkout.session.completed`, `checkout.session.async_payment_succeeded`,
   `checkout.session.async_payment_failed`, `checkout.session.expired`, `account.updated`,
   `charge.dispute.created`, `charge.dispute.closed`.
3. Put the keys in SSM as SecureStrings (the stack name is `PlacesPlease-<stage>`):

   ```sh
   aws ssm put-parameter --type SecureString --name /PlacesPlease-<stage>/stripe-secret-key --value sk_live_...
   aws ssm put-parameter --type SecureString --name /PlacesPlease-<stage>/stripe-webhook-secret --value whsec_...
   ```

   Use test-mode keys (`sk_test_...`) for a test stage. The API reads them once per Lambda container, so after
   adding or changing them, redeploy (or update the function's configuration) to pick them up at once.

## Changing one company's fee

Companies can't change our rate. To give one company a different rate, or put it back on the default:

```sh
cd backend
uv run python -m places_please.ticket_fees --table <table> <theater_id>                          # show it
uv run python -m places_please.ticket_fees --table <table> <theater_id> --per-ticket 0.75 --percent 2.5
uv run python -m places_please.ticket_fees --table <table> <theater_id> --default
```

The platform default can be changed with the `TICKET_FEE_PER_TICKET_CENTS` and `TICKET_FEE_PERCENT_BPS`
environment variables on the API function. A new rate applies to checkouts started after it's saved.

## The box office

Company admins and members with the **Box office** access tick can see each performance's orders, check
people in (by name or by scanning the QR code in their email, using the phone's camera), and record door
sales and comps. Only company admins can refund orders or cancel a performance. The iOS and Android apps ask
for camera permission the first time someone scans.

## Trying it locally

`uv run python dev/devserver.py` seeds Midsummer with tickets on sale and a few reservations on opening night.
The public ticket link is on the show's **Tickets** tab; patrons' order links land in the outbox. There's no
Stripe locally, so the page offers reservations only.
