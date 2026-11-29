import { Browser } from "@capacitor/browser";
import { useEffect, useState } from "react";
import { api } from "../../api";
import { isNative } from "../../lib/native";
import { Link } from "../../router";
import { CompanyShell } from "../../shell";
import { ErrorView, FormError, Loading, useToast } from "../../ui";
import { useAsync } from "../../useAsync";
import { feeLabel, money, ticketsApi, type AccountView } from "./api";
import "./tickets.css";

/** Stripe's pages open in the system browser in the apps, and in this tab on the web. */
async function go(url: string) {
  if (isNative()) await Browser.open({ url });
  else window.location.assign(url);
}

/** /c/{theaterId}/tickets: the company's Stripe account and how the online fee works. Admins only. */
export function CompanyTickets(props: { theaterId: string }) {
  const theater = useAsync(() => api.theater(props.theaterId), [props.theaterId]);
  const [account, setAccount] = useState<AccountView>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string>();
  const [toast, showToast] = useToast();

  useEffect(() => {
    const back = new URLSearchParams(window.location.search).has("stripe");
    (back ? ticketsApi.refresh(props.theaterId) : ticketsApi.account(props.theaterId)).then(setAccount, (err: Error) =>
      setError(err.message),
    );
  }, [props.theaterId]);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setActionError(undefined);
    try {
      await fn();
    } catch (err) {
      setActionError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const name = theater.data?.theater.name;
  if (error) return <CompanyShell context={name}><ErrorView message={error} /></CompanyShell>;
  if (!account) return <CompanyShell context={name}><Loading /></CompanyShell>;

  const status = !account.connected
    ? "Not connected"
    : account.chargesEnabled
      ? "Ready to take card payments"
      : account.detailsSubmitted
        ? "Stripe is checking your details"
        : "Setup not finished";

  return (
    <CompanyShell context={name}>
      <main className="page page-narrow stack-lg tix-company">
        <div className="page-head">
          <Link to={`/c/${props.theaterId}`} className="small">
            ← Company home
          </Link>
          <span className="kicker">Ticket sales</span>
          <h1 className="title">Online payments</h1>
          <p className="lede">
            Ticket money goes straight to your company's own Stripe account. Selling through Places, Please is optional:
            keep using your box office or another ticket seller whenever you like.
          </p>
        </div>

        <section className="card stack-sm" aria-label="Stripe account">
          <h2 className="title-sm">Stripe account</h2>
          <p>
            <span className={`tag${account.chargesEnabled ? " tag-paid" : ""}`}>{status}</span>
          </p>
          {!account.paymentsAvailable ? (
            <p className="muted">Card payments aren't switched on for Places, Please yet. Reservations and door sales still work.</p>
          ) : (
            <div className="row">
              {!account.chargesEnabled && (
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={busy}
                  onClick={() => run(async () => go((await ticketsApi.connect(props.theaterId)).url))}
                >
                  {account.connected ? "Finish Stripe setup" : "Connect Stripe"}
                </button>
              )}
              {account.connected && (
                <button
                  type="button"
                  className="btn btn-outline"
                  disabled={busy}
                  onClick={() => run(async () => go((await ticketsApi.dashboard(props.theaterId)).url))}
                >
                  Payouts and refunds in Stripe
                </button>
              )}
              {account.connected && !account.chargesEnabled && (
                <button
                  type="button"
                  className="btn btn-outline"
                  disabled={busy}
                  onClick={() => run(async () => setAccount(await ticketsApi.refresh(props.theaterId)))}
                >
                  Check again
                </button>
              )}
            </div>
          )}
          <FormError error={actionError} />
        </section>

        <section className="card stack-sm" aria-label="Online convenience fee">
          <h2 className="title-sm">Online convenience fee</h2>
          <p>
            Places, Please charges {feeLabel(account.fee)} on tickets paid online, and covers Stripe's card fees out of
            it. Reservations paid at the door, door sales and comps have no fee.
          </p>
          <fieldset className="stack-sm tix-fieldset">
            <legend className="sr-only">Who pays the fee</legend>
            <label className="check-row">
              <input
                type="radio"
                name="fee"
                checked={!account.fee.included}
                disabled={busy}
                onChange={() =>
                  run(async () => {
                    setAccount(await ticketsApi.setFeeIncluded(props.theaterId, false));
                    showToast("Patrons who pay online will see the fee added");
                  })
                }
              />
              <span>
                <strong>Add it at checkout.</strong> Patrons who pay online see the fee added to your price. You keep your full
                price.
              </span>
            </label>
            <label className="check-row">
              <input
                type="radio"
                name="fee"
                checked={account.fee.included}
                disabled={busy}
                onChange={() =>
                  run(async () => {
                    setAccount(await ticketsApi.setFeeIncluded(props.theaterId, true));
                    showToast("Your prices now include the fee");
                  })
                }
              />
              <span>
                <strong>Include it in our prices.</strong> Patrons see one price, and the fee comes out of what you keep on
                each online sale. Each show's ticket settings show what you keep per ticket.
              </span>
            </label>
          </fieldset>
          {account.owedCents > 0 && (
            <p className="small text-soft">
              {money(account.owedCents)} in refund or dispute costs will come out of your next online sales.
            </p>
          )}
        </section>
        {toast}
      </main>
    </CompanyShell>
  );
}
