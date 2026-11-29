import { useEffect, useMemo, useState } from "react";
import { longDate, shortDate, time12 } from "../../lib/dates";
import { Loading } from "../../ui";
import { feeFor, money, ticketsApi, type PublicOrder, type PublicTickets } from "./api";
import "./tickets.css";

function Shell(props: { children: React.ReactNode }) {
  return (
    <div className="tix-public">
      <main className="tix-public-main">{props.children}</main>
      <footer className="tix-public-foot">Tickets by Places, Please</footer>
    </div>
  );
}

function Head(props: { t: { showName: string; theaterName?: string | null; venue?: string | null; address?: string | null } }) {
  const { t } = props;
  return (
    <header className="tix-head">
      {t.theaterName && <span className="tix-presents">{t.theaterName} presents</span>}
      <h1>{t.showName}</h1>
      {(t.venue || t.address) && <span className="tix-where">{[t.venue, t.address].filter(Boolean).join(" · ")}</span>}
    </header>
  );
}

const weekday = (iso: string) => shortDate(iso).slice(0, 3).toUpperCase();
const monthDay = (iso: string) => shortDate(iso).slice(5);

/** /tickets/{token}: pick a performance and tickets, then pay online or reserve and pay at the door. */
export function PublicTicketPage(props: { token: string }) {
  const [page, setPage] = useState<PublicTickets>();
  const [error, setError] = useState<string>();
  const [callId, setCallId] = useState<string>();
  const [qty, setQty] = useState<Record<string, number>>({});
  const [pay, setPay] = useState<"online" | "reserve">("online");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string>();

  useEffect(() => {
    ticketsApi.publicPage(props.token).then(
      (p) => {
        setPage(p);
        setCallId(p.performances.find((x) => !x.soldOut)?.callId);
        setPay(p.online ? "online" : "reserve");
      },
      (err: Error) => setError(err.message),
    );
  }, [props.token]);

  const perf = page?.performances.find((p) => p.callId === callId);
  const online = useMemo(
    () => (page?.types ?? []).map((t) => ({ unitCents: t.priceCents, qty: qty[t.typeId] ?? 0 })),
    [page, qty],
  );
  const door = useMemo(
    () => (page?.types ?? []).map((t) => ({ unitCents: t.doorCents, qty: qty[t.typeId] ?? 0 })),
    [page, qty],
  );
  const count = online.reduce((s, l) => s + l.qty, 0);

  if (error) return <Shell><p className="form-error">{error}</p></Shell>;
  if (!page) return <Shell><Loading /></Shell>;

  const subtotal = online.reduce((s, l) => s + l.unitCents * l.qty, 0);
  const fee = page.fee.included ? 0 : feeFor(online, page.fee);
  const onlineTotal = subtotal + fee;
  const doorTotal = door.reduce((s, l) => s + l.unitCents * l.qty, 0);
  const max = Math.min(page.maxPerOrder, perf?.left ?? 0);
  const canOnline = page.online;
  const canReserve = page.reserve;

  const submit = async (ev: React.FormEvent) => {
    ev.preventDefault();
    if (!callId || count === 0) return setFormError("Pick a performance and at least one ticket.");
    setBusy(true);
    setFormError(undefined);
    try {
      const placed = await ticketsApi.placeOrder(props.token, {
        callId,
        lines: page.types.map((t) => ({ typeId: t.typeId, qty: qty[t.typeId] ?? 0 })).filter((l) => l.qty > 0),
        name,
        email,
        pay,
      });
      window.location.assign(placed.checkoutUrl ?? `/tickets/order/${encodeURIComponent(placed.orderToken)}`);
    } catch (err) {
      setFormError((err as Error).message);
      setBusy(false);
    }
  };

  if (!page.onSale || (!canOnline && !canReserve))
    return (
      <Shell>
        <Head t={page} />
        <p className="tix-closed">Tickets aren't on sale online right now. Check with the box office.</p>
      </Shell>
    );

  return (
    <Shell>
      <Head t={page} />
      {page.note && <p className="tix-note">{page.note}</p>}
      <form className="tix-form" onSubmit={submit}>
        <fieldset className="tix-section">
          <legend>When</legend>
          <div className="tix-dates">
            {page.performances.map((p) => (
              <button
                type="button"
                key={p.callId}
                className={`tix-date${p.callId === callId ? " is-on" : ""}`}
                disabled={p.soldOut}
                aria-pressed={p.callId === callId}
                onClick={() => setCallId(p.callId)}
              >
                <span className="tix-date-wd">{weekday(p.date)}</span>
                <span className="tix-date-md">{monthDay(p.date)}</span>
                <span className="tix-date-time">{p.soldOut ? "Sold out" : time12(p.start)}</span>
              </button>
            ))}
          </div>
          {perf && (
            <p className="tix-left">
              {longDate(perf.date)} at {time12(perf.start)}
              {perf.title ? ` · ${perf.title}` : ""} · {perf.left} seats left
            </p>
          )}
        </fieldset>

        <fieldset className="tix-section">
          <legend>Tickets</legend>
          {page.types.map((t) => (
            <div className="tix-type" key={t.typeId}>
              <span className="tix-type-name">
                <span>{t.name}</span>
                <span className="muted small">
                  {t.priceCents ? money(t.priceCents) : "Free"}
                  {t.doorCents !== t.priceCents ? ` online · ${money(t.doorCents)} at the door` : ""}
                </span>
              </span>
              <label className="tix-qty">
                <span className="sr-only">How many {t.name}</span>
                <select
                  className="input"
                  value={qty[t.typeId] ?? 0}
                  onChange={(ev) => setQty({ ...qty, [t.typeId]: Number(ev.target.value) })}
                >
                  {Array.from({ length: Math.max(max, qty[t.typeId] ?? 0) + 1 }, (_, i) => (
                    <option key={i} value={i}>
                      {i}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          ))}
        </fieldset>

        <fieldset className="tix-section">
          <legend>How would you like to pay?</legend>
          {canOnline && (
            <label className={`tix-pay${pay === "online" ? " is-on" : ""}`}>
              <input type="radio" name="pay" checked={pay === "online"} onChange={() => setPay("online")} />
              <span className="tix-pay-body">
                <span className="tix-pay-top">
                  <span>Pay online now</span>
                  <span>{money(onlineTotal)}</span>
                </span>
                <span className="tix-pay-hint">
                  Card, Apple Pay or Google Pay.
                  {fee > 0 ? ` Includes a ${money(fee)} online convenience fee.` : ""}
                </span>
              </span>
            </label>
          )}
          {canReserve && (
            <label className={`tix-pay${pay === "reserve" ? " is-on" : ""}`}>
              <input type="radio" name="pay" checked={pay === "reserve"} onChange={() => setPay("reserve")} />
              <span className="tix-pay-body">
                <span className="tix-pay-top">
                  <span>Reserve, pay at the door</span>
                  <span>{money(doorTotal)}</span>
                </span>
                <span className="tix-pay-hint">No fee. Your seats are held under your name.</span>
              </span>
            </label>
          )}
        </fieldset>

        <fieldset className="tix-section tix-who">
          <label className="field">
            <span>Name</span>
            <input className="input" required maxLength={120} autoComplete="name" value={name} onChange={(ev) => setName(ev.target.value)} />
          </label>
          <label className="field">
            <span>Email (your tickets go here)</span>
            <input className="input" type="email" required autoComplete="email" value={email} onChange={(ev) => setEmail(ev.target.value)} />
          </label>
        </fieldset>

        {formError && <p className="form-error">{formError}</p>}
        <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={busy || count === 0 || !perf}>
          {pay === "online"
            ? onlineTotal
              ? `Continue to payment · ${money(onlineTotal)}`
              : "Get tickets"
            : `Reserve ${count || ""} ${count === 1 ? "seat" : "seats"}`}
        </button>
        <p className="tix-fine">
          Paying online is optional. {canReserve ? "You can reserve and pay at the door with no fee, or" : "You can also"} buy
          at the box office.
        </p>
      </form>
    </Shell>
  );
}

/** /tickets/order/{token}: a patron's order, with the QR code to show at the door. */
export function OrderPage(props: { token: string }) {
  const [order, setOrder] = useState<PublicOrder>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const params = new URLSearchParams(window.location.search);
  const justPaid = params.has("paid");
  const backedOut = params.has("canceled");

  useEffect(() => {
    let tries = 0;
    let timer = 0;
    const load = () =>
      ticketsApi.order(props.token).then(
        (o) => {
          setOrder(o);
          // Back from Stripe: the payment confirmation can land a few seconds after the patron does.
          if (justPaid && o.status === "pending" && tries++ < 10) timer = window.setTimeout(load, 2000);
        },
        (err: Error) => setError(err.message),
      );
    void load();
    return () => window.clearTimeout(timer);
  }, [props.token, justPaid]);

  if (error) return <Shell><p className="form-error">{error}</p></Shell>;
  if (!order) return <Shell><Loading /></Shell>;

  const cancel = async () => {
    setBusy(true);
    try {
      setOrder(await ticketsApi.cancelOrder(props.token));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const live = order.status === "paid" || order.status === "reserved" || order.status === "sold";
  const heading =
    order.status === "reserved"
      ? "Your seats are reserved"
      : order.status === "pending"
        ? backedOut
          ? "Your payment wasn't finished"
          : "Waiting for your payment…"
        : order.status === "refunded"
          ? "This order was refunded"
          : order.status === "canceled" || order.status === "expired"
            ? "This order is canceled"
            : "You're going to the show";

  return (
    <Shell>
      <Head t={order} />
      <section className="tix-order">
        <h2>{heading}</h2>
        <p className="tix-when">
          {longDate(order.date)} at {time12(order.start)}
        </p>
        {live && (
          <figure className="tix-qr">
            <img src={order.qrUrl} width={220} height={220} alt="Your ticket QR code" />
            <figcaption>Show this at the door, or just give your name{order.name ? ` (${order.name})` : ""}.</figcaption>
          </figure>
        )}
        <ul className="tix-lines">
          {order.lines.map((l) => (
            <li key={l.typeId}>
              <span>
                {l.qty} × {l.name}
              </span>
              <span>{l.unitCents ? money(l.unitCents * l.qty) : "Free"}</span>
            </li>
          ))}
          {order.feeCents > 0 && !order.feeIncluded && (
            <li className="muted">
              <span>Online convenience fee</span>
              <span>{money(order.feeCents)}</span>
            </li>
          )}
          <li className="tix-total">
            <span>{order.status === "reserved" ? "Pay at the door" : "Total"}</span>
            <span>{money(order.totalCents)}</span>
          </li>
          {order.refundedCents > 0 && (
            <li className="muted">
              <span>Refunded</span>
              <span>{money(order.refundedCents)}</span>
            </li>
          )}
        </ul>
        {order.status === "pending" && backedOut && (
          <a className="btn btn-primary btn-block" href={order.ticketsUrl}>
            Start over
          </a>
        )}
        {order.canCancel && (
          <button type="button" className="btn btn-outline btn-block" disabled={busy} onClick={cancel}>
            {order.status === "reserved" ? "Give back these seats" : "Cancel this order"}
          </button>
        )}
        {!live && order.status !== "pending" && (
          <a className="btn btn-outline btn-block" href={order.ticketsUrl}>
            See performances
          </a>
        )}
      </section>
    </Shell>
  );
}
