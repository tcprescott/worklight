import { useCallback, useEffect, useMemo, useState } from "react";
import type { ShowPageProps } from "../../App";
import { longDate, shortDate, time12 } from "../../lib/dates";
import { Link, navigate } from "../../router";
import { StaffShell } from "../../shell";
import { Dialog, ErrorView, FormError, Loading, useToast } from "../../ui";
import { Scanner } from "./Scanner";
import {
  money,
  ticketsApi,
  toCents,
  type OrderList,
  type OrderView,
  type PerformanceView,
  type TicketsBoard,
} from "./api";
import "./tickets.css";

const POLL_MS = 15_000;

const KIND_LABEL: Record<OrderView["kind"], string> = {
  online: "Paid online",
  reserve: "Pay at door",
  door: "Door sale",
  comp: "Comp",
};

/** /shows/{id}/tickets[/{callId}]: ticket sales for a show, and the door list for one performance. */
export function BoxOffice(props: ShowPageProps) {
  const showId = props.view.show.showId;
  const [board, setBoard] = useState<TicketsBoard>();
  const [error, setError] = useState<string>();
  const [editing, setEditing] = useState(false);
  const [toast, showToast] = useToast();

  const load = useCallback(
    () => ticketsApi.board(showId).then(setBoard, (err: Error) => setError(err.message)),
    [showId],
  );
  useEffect(() => void load(), [load]);

  const callId = props.sub;
  const body = error ? (
    <ErrorView message={error} />
  ) : !board ? (
    <Loading />
  ) : callId ? (
    <DoorList board={board} showId={showId} callId={callId} onToast={showToast} onChanged={load} />
  ) : (
    <Overview board={board} view={props} onEdit={() => setEditing(true)} onToast={showToast} onChanged={setBoard} />
  );

  return (
    <StaffShell view={props.view} current="tickets">
      <main className="page tix-page">
        {body}
        {editing && board && (
          <SetupDialog
            board={board}
            showId={showId}
            onClose={() => setEditing(false)}
            onSaved={(b) => {
              setBoard(b);
              setEditing(false);
              showToast("Ticket settings saved");
            }}
          />
        )}
        {toast}
      </main>
    </StaffShell>
  );
}

function Overview(props: {
  board: TicketsBoard;
  view: ShowPageProps;
  onEdit: () => void;
  onToast: (m: string) => void;
  onChanged: (b: TicketsBoard) => void;
}) {
  const { board } = props;
  const show = props.view.view.show;
  const theaterId = show.theaterId;
  const [canceling, setCanceling] = useState<PerformanceView>();
  const copy = async () => {
    await navigator.clipboard?.writeText(board.link).catch(() => undefined);
    props.onToast("Ticket page link copied");
  };

  return (
    <div className="stack-lg">
      <div className="page-head spread">
        <div>
          <span className="kicker">Tickets</span>
          <h1 className="title">{board.setup.onSale ? "On sale" : "Not on sale yet"}</h1>
        </div>
        {board.canEdit && (
          <button type="button" className="btn btn-outline" onClick={props.onEdit}>
            Prices and seats
          </button>
        )}
      </div>

      {board.canEdit && !board.onlineReady && (
        <div className="banner">
          {board.account.connected
            ? "Stripe is still checking your company's details, so patrons can reserve but not pay online yet."
            : "Connect your company's Stripe account to take card payments. Until then patrons can reserve and pay at the door."}{" "}
          <Link to={`/c/${theaterId}/tickets`}>Company ticket settings</Link>
        </div>
      )}

      <section className="card tix-link-card">
        <span className="small muted">Public ticket page</span>
        <code className="tix-link">{board.link}</code>
        <div className="row">
          <button type="button" className="btn btn-sm btn-outline" onClick={copy}>
            Copy link
          </button>
          <a className="btn btn-sm btn-outline" href={board.link} target="_blank" rel="noreferrer">
            Open
          </a>
        </div>
      </section>

      <section className="stack-sm" aria-label="Performances">
        <h2 className="title-sm">Performances</h2>
        {board.performances.length === 0 && (
          <p className="muted">
            No performances yet. Add performance calls on the schedule and publish them; they show up here.
          </p>
        )}
        <ul className="list tix-perfs">
          {board.performances.map((p) => (
            <li key={p.callId} className="tix-perf">
              <button type="button" className="tix-perf-main" onClick={() => navigate(`/shows/${show.showId}/tickets/${p.callId}`)}>
                <span className="tix-perf-when">
                  <strong>{shortDate(p.date)}</strong> {time12(p.start)}
                  {p.title ? <span className="muted"> · {p.title}</span> : null}
                </span>
                <span className="tix-perf-counts">
                  {p.taken} of {p.capacity} taken · {p.checkedIn} in
                  {!p.onSale && !p.past ? <span className="tag">Off sale</span> : null}
                </span>
              </button>
              {board.canRefund && !p.past && p.taken > 0 && (
                <button type="button" className="link-btn text-hard small" onClick={() => setCanceling(p)}>
                  Cancel performance
                </button>
              )}
            </li>
          ))}
        </ul>
      </section>

      {canceling && (
        <CancelDialog
          showId={show.showId}
          perf={canceling}
          onClose={() => setCanceling(undefined)}
          onDone={(b, msg) => {
            props.onChanged(b);
            setCanceling(undefined);
            props.onToast(msg);
          }}
        />
      )}
    </div>
  );
}

function CancelDialog(props: {
  showId: string;
  perf: PerformanceView;
  onClose: () => void;
  onDone: (b: TicketsBoard, message: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const go = async () => {
    setBusy(true);
    try {
      const r = await ticketsApi.cancelPerformance(props.showId, props.perf.callId);
      props.onDone(r.board, `Refunded ${r.refunded} and canceled ${r.canceled} orders`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };
  return (
    <Dialog title={`Cancel ${longDate(props.perf.date)}?`} onClose={props.onClose}>
      <p>
        Every online order is refunded in full, convenience fee included, and reservations are canceled. Each buyer
        gets an email. Your company covers the refunded fees and card processing costs, taken from your next payouts.
      </p>
      <p className="small muted">This can't be undone. It doesn't cancel the call on the schedule.</p>
      <FormError error={error} />
      <div className="dialog-actions">
        <button type="button" className="btn btn-outline" onClick={props.onClose}>
          Keep it
        </button>
        <button type="button" className="btn btn-danger" disabled={busy} onClick={go}>
          Cancel and refund everyone
        </button>
      </div>
    </Dialog>
  );
}

function DoorList(props: {
  board: TicketsBoard;
  showId: string;
  callId: string;
  onToast: (m: string) => void;
  onChanged: () => void;
}) {
  const { showId, callId, board } = props;
  const [list, setList] = useState<OrderList>();
  const [error, setError] = useState<string>();
  const [query, setQuery] = useState("");
  const [scanning, setScanning] = useState(false);
  const [scanned, setScanned] = useState<OrderView>();
  const [scanError, setScanError] = useState<string>();
  const [selling, setSelling] = useState(false);
  const [refunding, setRefunding] = useState<OrderView>();

  const load = useCallback(
    () => ticketsApi.orders(showId, callId).then(setList, (err: Error) => setError(err.message)),
    [showId, callId],
  );
  useEffect(() => {
    void load();
    const t = window.setInterval(() => document.visibilityState === "visible" && void load(), POLL_MS);
    return () => window.clearInterval(t);
  }, [load]);

  const replace = (o: OrderView) =>
    setList((l) => (l ? { ...l, orders: l.orders.map((x) => (x.orderId === o.orderId ? o : x)) } : l));

  const admit = async (o: OrderView, count: number) => {
    try {
      const updated = await ticketsApi.admit(showId, o.orderId, count);
      replace(updated);
      if (scanned?.orderId === o.orderId) setScanned(updated);
      void load();
    } catch (err) {
      props.onToast((err as Error).message);
    }
  };

  const onCode = async (code: string) => {
    setScanError(undefined);
    try {
      setScanned(await ticketsApi.scan(showId, code));
    } catch (err) {
      setScanned(undefined);
      setScanError((err as Error).message);
    }
  };

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    const orders = list?.orders ?? [];
    return q ? orders.filter((o) => `${o.name ?? ""} ${o.email ?? ""}`.toLowerCase().includes(q)) : orders;
  }, [list, query]);

  if (error) return <ErrorView message={error} />;
  if (!list) return <Loading />;
  const p = list.performance;
  const live = (o: OrderView) => o.status === "paid" || o.status === "reserved" || o.status === "sold";

  return (
    <div className="stack">
      <div className="page-head">
        <Link to={`/shows/${showId}/tickets`} className="small">
          ← All performances
        </Link>
        <h1 className="title">
          {longDate(p.date)} · {time12(p.start)}
        </h1>
        <p className="muted">
          {p.taken} of {p.capacity} seats taken · {p.checkedIn} checked in · {p.left} left
        </p>
      </div>

      <div className="row tix-door-actions">
        <button type="button" className="btn btn-primary" onClick={() => setScanning(true)}>
          Scan tickets
        </button>
        <button type="button" className="btn btn-outline" onClick={() => setSelling(true)}>
          Door sale or comp
        </button>
      </div>

      <label className="field">
        <span className="sr-only">Search by name</span>
        <input className="input" type="search" placeholder="Search by name or email" value={query} onChange={(e) => setQuery(e.target.value)} />
      </label>

      {shown.length === 0 && <p className="muted">{query ? "No one by that name." : "No orders for this performance yet."}</p>}
      <ul className="list tix-orders">
        {shown.map((o) => (
          <li key={o.orderId} className={`tix-order-row${live(o) ? "" : " is-dead"}`}>
            <span className="tix-order-who">
              <strong>{o.name || (o.kind === "door" ? "Door sale" : "No name")}</strong>
              <span className="small muted">
                {o.lines.map((l) => `${l.qty} ${l.name}`).join(", ")} · {KIND_LABEL[o.kind]}
                {o.status === "reserved" ? ` · ${money(o.totalCents)} due` : ""}
                {o.status === "refunded" ? " · Refunded" : o.status === "canceled" ? " · Canceled" : ""}
                {o.status === "pending" ? " · Paying now" : ""}
                {o.disputed ? " · Disputed" : ""}
              </span>
            </span>
            {live(o) && (
              <span className="tix-order-act">
                {o.checkedIn >= o.tickets ? (
                  <button type="button" className="btn btn-sm btn-outline" onClick={() => admit(o, 0)} aria-label={`Undo check-in for ${o.name ?? "order"}`}>
                    In ✓
                  </button>
                ) : (
                  <button type="button" className="btn btn-sm btn-primary" onClick={() => admit(o, o.tickets)}>
                    Check in {o.tickets}
                  </button>
                )}
                {board.canRefund && (
                  <button type="button" className="link-btn small" onClick={() => setRefunding(o)}>
                    {o.kind === "online" && o.totalCents > 0 ? "Refund" : "Cancel"}
                  </button>
                )}
              </span>
            )}
          </li>
        ))}
      </ul>

      {scanning && (
        <Dialog title="Scan tickets" onClose={() => { setScanning(false); setScanned(undefined); setScanError(undefined); }}>
          <Scanner onCode={onCode} paused={!!scanned} />
          {scanError && <p className="form-error">{scanError}</p>}
          {scanned && (
            <div className="card tix-scanned">
              <strong>{scanned.name || "No name"}</strong>
              <span>
                {scanned.lines.map((l) => `${l.qty} ${l.name}`).join(", ")} · {shortDate(scanned.date)} {time12(scanned.start)}
              </span>
              {scanned.callId !== callId && <span className="text-hard">This ticket is for a different performance.</span>}
              {!live(scanned) ? (
                <span className="text-hard">This order is {scanned.status}.</span>
              ) : scanned.status === "reserved" ? (
                <span className="text-soft">Collect {money(scanned.totalCents)} before letting them in.</span>
              ) : null}
              <div className="row">
                {live(scanned) && scanned.checkedIn < scanned.tickets && (
                  <button type="button" className="btn btn-primary" onClick={() => admit(scanned, scanned.tickets)}>
                    Check in {scanned.tickets}
                  </button>
                )}
                {live(scanned) && scanned.checkedIn >= scanned.tickets && <span className="tag tag-paid">Checked in</span>}
                <button type="button" className="btn btn-outline" onClick={() => setScanned(undefined)}>
                  Next ticket
                </button>
              </div>
            </div>
          )}
        </Dialog>
      )}

      {selling && (
        <DoorSaleDialog
          board={board}
          showId={showId}
          callId={callId}
          onClose={() => setSelling(false)}
          onDone={(o) => {
            setSelling(false);
            props.onToast(o.kind === "comp" ? "Comp added" : `Sold ${o.tickets} for ${money(o.totalCents)}`);
            void load();
            props.onChanged();
          }}
        />
      )}

      {refunding && (
        <RefundDialog
          showId={showId}
          order={refunding}
          onClose={() => setRefunding(undefined)}
          onDone={(o) => {
            replace(o);
            setRefunding(undefined);
            props.onToast(o.status === "refunded" ? `Refunded ${money(o.refundedCents)}` : "Order canceled");
            void load();
          }}
        />
      )}
    </div>
  );
}

function DoorSaleDialog(props: {
  board: TicketsBoard;
  showId: string;
  callId: string;
  onClose: () => void;
  onDone: (o: OrderView) => void;
}) {
  const [qty, setQty] = useState<Record<string, number>>({});
  const [kind, setKind] = useState<"door" | "comp">("door");
  const [name, setName] = useState("");
  const [paidBy, setPaidBy] = useState("Cash");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const types = props.board.types;
  const total = kind === "comp" ? 0 : types.reduce((s, t) => s + (t.doorPriceCents ?? t.priceCents) * (qty[t.typeId] ?? 0), 0);

  const save = async () => {
    setBusy(true);
    setError(undefined);
    try {
      props.onDone(
        await ticketsApi.doorSale(props.showId, props.callId, {
          kind,
          name: name || null,
          paidBy: kind === "door" ? paidBy : null,
          lines: types.map((t) => ({ typeId: t.typeId, qty: qty[t.typeId] ?? 0 })).filter((l) => l.qty > 0),
          checkedIn: true,
        }),
      );
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <Dialog title="Door sale or comp" onClose={props.onClose}>
      <div className="segmented" role="group" aria-label="Kind">
        <button type="button" aria-pressed={kind === "door"} onClick={() => setKind("door")}>
          Door sale
        </button>
        <button type="button" aria-pressed={kind === "comp"} onClick={() => setKind("comp")}>
          Comp (free)
        </button>
      </div>
      <div className="stack-sm">
        {types.map((t) => (
          <div className="tix-type" key={t.typeId}>
            <span className="tix-type-name">
              <span>{t.name}</span>
              <span className="small muted">{kind === "comp" ? "Free" : money(t.doorPriceCents ?? t.priceCents)}</span>
            </span>
            <span className="row">
              <button type="button" className="btn btn-sm btn-outline" aria-label={`One fewer ${t.name}`} onClick={() => setQty({ ...qty, [t.typeId]: Math.max(0, (qty[t.typeId] ?? 0) - 1) })}>
                −
              </button>
              <span className="tix-count">{qty[t.typeId] ?? 0}</span>
              <button type="button" className="btn btn-sm btn-outline" aria-label={`One more ${t.name}`} onClick={() => setQty({ ...qty, [t.typeId]: (qty[t.typeId] ?? 0) + 1 })}>
                +
              </button>
            </span>
          </div>
        ))}
      </div>
      <label className="field">
        <span>Name (optional)</span>
        <input className="input" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
      </label>
      {kind === "door" && (
        <label className="field">
          <span>Paid by</span>
          <input className="input" value={paidBy} maxLength={40} onChange={(e) => setPaidBy(e.target.value)} />
        </label>
      )}
      <p className="small muted">Recorded here only; collect the money at the box office. No online fee applies.</p>
      <FormError error={error} />
      <div className="dialog-actions">
        <button type="button" className="btn btn-outline" onClick={props.onClose}>
          Cancel
        </button>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={save}>
          {kind === "comp" ? "Add comp" : `Record sale · ${money(total)}`}
        </button>
      </div>
    </Dialog>
  );
}

function RefundDialog(props: { showId: string; order: OrderView; onClose: () => void; onDone: (o: OrderView) => void }) {
  const o = props.order;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const online = o.kind === "online" && o.totalCents > 0;
  const back = o.feeIncluded ? o.totalCents : o.subtotalCents;
  const go = async () => {
    setBusy(true);
    try {
      props.onDone(await ticketsApi.refund(props.showId, o.orderId));
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };
  return (
    <Dialog title={online ? `Refund ${o.name ?? "this order"}?` : `Cancel ${o.name ?? "this order"}?`} onClose={props.onClose}>
      {online ? (
        <p>
          {money(back)} goes back to their card and comes out of your Stripe balance.
          {!o.feeIncluded && o.feeCents ? ` The ${money(o.feeCents)} online fee isn't refunded.` : ""}
        </p>
      ) : (
        <p>Their seats are freed. {o.kind === "door" ? "Any cash refund is up to the box office." : ""}</p>
      )}
      <FormError error={error} />
      <div className="dialog-actions">
        <button type="button" className="btn btn-outline" onClick={props.onClose}>
          Keep it
        </button>
        <button type="button" className="btn btn-danger" disabled={busy} onClick={go}>
          {online ? `Refund ${money(back)}` : "Cancel order"}
        </button>
      </div>
    </Dialog>
  );
}

interface TypeRow {
  key: number;
  typeId?: string;
  name: string;
  price: string;
  door: string;
}
let nextKey = 1;
const dollars = (c: number | null | undefined) => (c == null ? "" : (c / 100).toFixed(2));

function SetupDialog(props: { board: TicketsBoard; showId: string; onClose: () => void; onSaved: (b: TicketsBoard) => void }) {
  const { board } = props;
  const s = board.setup;
  const fee = board.account.fee;
  const [onSale, setOnSale] = useState(s.onSale);
  const [capacity, setCapacity] = useState(String(s.capacity));
  const [reserve, setReserve] = useState(s.reserveAllowed);
  const [note, setNote] = useState(s.note ?? "");
  const [closed, setClosed] = useState<string[]>(s.closed);
  const [rows, setRows] = useState<TypeRow[]>(
    s.types.map((t) => ({ key: nextKey++, typeId: t.typeId, name: t.name, price: dollars(t.priceCents), door: dollars(t.doorPriceCents) })),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const net = (cents: number) => (fee.included && cents > 0 ? cents - fee.perTicketCents - Math.floor((cents * fee.percentBps) / 10000 + 0.5) : cents);

  const set = (key: number, patch: Partial<TypeRow>) => setRows(rows.map((r) => (r.key === key ? { ...r, ...patch } : r)));

  const save = async () => {
    setError(undefined);
    const types = [];
    for (const r of rows) {
      const price = toCents(r.price);
      const door = r.door.trim() ? toCents(r.door) : null;
      if (!r.name.trim()) return setError("Every kind of ticket needs a name");
      if (price === undefined || door === undefined) return setError(`${r.name}: prices look like 15 or 12.50`);
      types.push({ typeId: r.typeId ?? null, name: r.name.trim(), priceCents: price, doorPriceCents: door });
    }
    const cap = Number(capacity);
    if (!Number.isInteger(cap) || cap < 1) return setError("Seats has to be a whole number");
    setBusy(true);
    try {
      props.onSaved(
        await ticketsApi.setup(props.showId, {
          onSale,
          types,
          capacity: cap,
          capacities: s.capacities,
          closed,
          reserveAllowed: reserve,
          note: note || null,
        }),
      );
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <Dialog title="Prices and seats" onClose={props.onClose} wide>
      <label className="check-row">
        <input type="checkbox" checked={onSale} onChange={(e) => setOnSale(e.target.checked)} />
        <span>Tickets are on sale on the public page</span>
      </label>
      <div className="stack-sm">
        <span className="small muted">
          {fee.included
            ? `Your prices include the online fee (${money(fee.perTicketCents)} per ticket + ${fee.percentBps / 100}%), so you keep less per online ticket.`
            : `Patrons who pay online add a ${money(fee.perTicketCents)} per ticket + ${fee.percentBps / 100}% convenience fee. You get your full price.`}
        </span>
        <div className="tix-type-grid" role="table" aria-label="Kinds of ticket">
          <span className="small muted" role="columnheader">Kind</span>
          <span className="small muted" role="columnheader">Online $</span>
          <span className="small muted" role="columnheader">Door $ (if different)</span>
          <span className="small muted" role="columnheader">You keep online</span>
          <span />
          {rows.map((r) => {
            const cents = toCents(r.price);
            return (
              <div className="tix-type-row" role="row" key={r.key}>
                <input className="input input-sm" aria-label="Kind of ticket" value={r.name} maxLength={40} onChange={(e) => set(r.key, { name: e.target.value })} />
                <input className="input input-sm" aria-label={`${r.name} online price`} inputMode="decimal" value={r.price} onChange={(e) => set(r.key, { price: e.target.value })} />
                <input className="input input-sm" aria-label={`${r.name} door price`} inputMode="decimal" placeholder="Same" value={r.door} onChange={(e) => set(r.key, { door: e.target.value })} />
                <span className="small">{cents === undefined ? "" : money(net(cents))}</span>
                <button type="button" className="link-btn small" aria-label={`Remove ${r.name}`} onClick={() => setRows(rows.filter((x) => x.key !== r.key))}>
                  Remove
                </button>
              </div>
            );
          })}
        </div>
        <button type="button" className="btn btn-dashed btn-sm" onClick={() => setRows([...rows, { key: nextKey++, name: "", price: "", door: "" }])}>
          Add a kind of ticket
        </button>
      </div>
      <label className="field">
        <span>Seats per performance</span>
        <input className="input" inputMode="numeric" value={capacity} onChange={(e) => setCapacity(e.target.value)} />
      </label>
      <label className="check-row">
        <input type="checkbox" checked={reserve} onChange={(e) => setReserve(e.target.checked)} />
        <span>Let patrons reserve online and pay at the door (no fee)</span>
      </label>
      {board.performances.some((p) => !p.past) && (
        <fieldset className="stack-sm tix-fieldset">
          <legend className="small muted">Selling online for</legend>
          {board.performances
            .filter((p) => !p.past)
            .map((p) => (
              <label className="check-row" key={p.callId}>
                <input
                  type="checkbox"
                  checked={!closed.includes(p.callId)}
                  onChange={(e) => setClosed(e.target.checked ? closed.filter((c) => c !== p.callId) : [...closed, p.callId])}
                />
                <span>
                  {shortDate(p.date)} {time12(p.start)}
                </span>
              </label>
            ))}
        </fieldset>
      )}
      <label className="field">
        <span>Note on the ticket page (optional)</span>
        <textarea className="input" rows={2} maxLength={500} value={note} placeholder="Run time, parking, accessibility" onChange={(e) => setNote(e.target.value)} />
      </label>
      <FormError error={error} />
      <div className="dialog-actions">
        <button type="button" className="btn btn-outline" onClick={props.onClose}>
          Cancel
        </button>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={save}>
          Save
        </button>
      </div>
    </Dialog>
  );
}
