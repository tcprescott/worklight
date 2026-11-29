import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api } from "../../api";
import { useIsPhone } from "../../lib/useMedia";
import type { Member } from "../../types";
import { Dialog, ErrorView, FormError, Icon, Loading, Sheet, useToast } from "../../ui";
import { incidentsApi, KINDS, kindLabel, type IncidentKind, type IncidentView, type IncidentsPage } from "./api";
import "./incidents.css";

const tel = (phone: string) => `tel:${phone.replace(/[^\d+]/g, "")}`;

/** "2026-11-27T19:40" or an ISO time -> "Nov 27, 7:40 PM"; anything else is shown as typed. */
export function when(value: string): string {
  const d = new Date(value);
  if (!/^\d{4}-\d{2}-\d{2}/.test(value) || Number.isNaN(d.getTime())) return value;
  const date = d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  return value.length > 10 ? `${date}, ${d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}` : date;
}

function nowLocal(): string {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}

function Panel(props: { title: string; phone: boolean; onClose: () => void; children: ReactNode }) {
  return props.phone ? (
    <Sheet title={props.title} onClose={props.onClose}>
      {props.children}
    </Sheet>
  ) : (
    <Dialog title={props.title} onClose={props.onClose} wide>
      {props.children}
    </Dialog>
  );
}

function who(i: IncidentView): string {
  return i.people.map((p) => p.name ?? "Someone").join(", ");
}

function StatusTag(props: { incident: IncidentView }) {
  const i = props.incident;
  if (i.status === "resolved") return <span className="tag">Resolved</span>;
  if (i.guardiansPending.length) return <span className="tag tag-soft">Guardian not told</span>;
  return <span className="tag tag-soft">Open</span>;
}

export function IncidentRow(props: { incident: IncidentView; onOpen: () => void; showName?: boolean }) {
  const i = props.incident;
  const title = who(i) || i.whatHappened;
  return (
    <div className="sf-row" role="button" tabIndex={0} onClick={props.onOpen} onKeyDown={(e) => e.key === "Enter" && props.onOpen()}>
      <span className="grow stack-sm sf-gap">
        <span className="row sf-name">
          <strong className="in-clip">{title}</strong>
          {i.people.some((p) => p.minor) && <span className="tag tag-plum">Minor</span>}
        </span>
        <span className="muted small in-clip">
          {[props.showName && i.showName, kindLabel(i.kind), who(i) ? i.whatHappened : null, when(i.occurredAt), i.private && "private report"]
            .filter(Boolean)
            .join(" · ")}
        </span>
      </span>
      <StatusTag incident={i} />
    </div>
  );
}

/** The Incidents view inside the staff Safety tab. */
export function IncidentsView(props: { showId: string }) {
  const phone = useIsPhone();
  const [page, setPage] = useState<IncidentsPage>();
  const [error, setError] = useState<string>();
  const [filing, setFiling] = useState(false);
  const [openId, setOpenId] = useState<string>();
  const [toast, showToast] = useToast();

  const load = useCallback(async () => {
    try {
      setPage(await incidentsApi.list(props.showId));
      setError(undefined);
    } catch (err) {
      setError((err as Error).message);
    }
  }, [props.showId]);
  useEffect(() => {
    void load();
  }, [load]);

  if (error && !page) return <ErrorView message={error} onRetry={() => void load()} />;
  if (!page) return <Loading />;
  const open = page.incidents.filter((i) => i.status === "open");
  const done = page.incidents.filter((i) => i.status !== "open");
  const current = page.incidents.find((i) => i.incidentId === openId);

  return (
    <div className="stack">
      {page.canFile && (
        <button className="btn btn-primary in-file" onClick={() => setFiling(true)}>
          <Icon name="plus" size={16} /> Log an incident
        </button>
      )}
      {!page.canRead && (
        <p className="note">You can see the reports you filed. The stage managers, the director and staff they choose can see every report.</p>
      )}
      {page.incidents.length === 0 ? (
        <div className="empty">
          <strong>No incidents logged</strong>
          <span>Injuries, illness, hazards and other problems go here. Cast and crew can also report one privately from their show page.</span>
        </div>
      ) : (
        <>
          {open.length > 0 && <span className="caps">Open · {open.length}</span>}
          <div className="list">
            {open.map((i) => (
              <IncidentRow key={i.incidentId} incident={i} onOpen={() => setOpenId(i.incidentId)} />
            ))}
          </div>
          {done.length > 0 && <span className="caps">Resolved</span>}
          <div className="list">
            {done.map((i) => (
              <IncidentRow key={i.incidentId} incident={i} onOpen={() => setOpenId(i.incidentId)} />
            ))}
          </div>
        </>
      )}
      <p className="muted small">Reports delete themselves seven years after they're filed.</p>
      {filing && (
        <IncidentForm
          showId={props.showId}
          staff
          phone={phone}
          onClose={() => setFiling(false)}
          onSaved={async (i) => {
            setFiling(false);
            showToast("Report saved");
            await load();
            if (page.canRead) setOpenId(i.incidentId);
          }}
        />
      )}
      {current && (
        <IncidentDetail
          showId={props.showId}
          incident={current}
          canFollowUp={page.canRead}
          phone={phone}
          onChanged={load}
          onClose={() => setOpenId(undefined)}
        />
      )}
      {toast}
    </div>
  );
}

/** Staff log a report about named people; cast and crew send a shorter private one. */
export function IncidentForm(props: {
  showId: string;
  staff: boolean;
  phone: boolean;
  onClose: () => void;
  onSaved: (i: IncidentView) => void | Promise<void>;
}) {
  const [kind, setKind] = useState<IncidentKind>(props.staff ? "injury" : "hazard");
  const [members, setMembers] = useState<Member[]>([]);
  const [people, setPeople] = useState<string[]>([]);
  const [occurredAt, setOccurredAt] = useState(nowLocal);
  const [location, setLocation] = useState("");
  const [whatHappened, setWhatHappened] = useState("");
  const [actionTaken, setActionTaken] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (props.staff) void api.members(props.showId).then((m) => setMembers(m.filter((x) => x.status === "joined")), () => undefined);
  }, [props.showId, props.staff]);

  async function save() {
    setBusy(true);
    try {
      const saved = await incidentsApi.file(props.showId, {
        kind,
        peopleIds: people,
        occurredAt,
        location: location || null,
        whatHappened,
        actionTaken: actionTaken || null,
      });
      await props.onSaved(saved);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  const name = (id: string) => members.find((m) => m.userId === id)?.name ?? "Someone";
  const kinds = props.staff ? KINDS : KINDS.filter((k) => ["injury", "hazard", "behavior", "other"].includes(k.id));
  return (
    <Panel title={props.staff ? "Log an incident" : "Report a problem"} phone={props.phone} onClose={props.onClose}>
      <form
        className="stack in-form"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        {!props.staff && (
          <p className="note">This goes privately to the stage managers. Only you and the staff who handle reports can see it.</p>
        )}
        <fieldset className="stack-sm">
          <legend className="caps">What kind</legend>
          <div className="row in-chips">
            {kinds.map((k) => (
              <button key={k.id} type="button" className="chip" aria-pressed={kind === k.id} onClick={() => setKind(k.id)}>
                {k.label}
              </button>
            ))}
          </div>
        </fieldset>
        {props.staff && (
          <label className="field">
            Who was involved
            <select
              value=""
              onChange={(e) => {
                const id = e.target.value;
                if (id && !people.includes(id)) setPeople([...people, id]);
              }}
            >
              <option value="">{people.length ? "Add someone else" : "Choose a person (or leave blank for a hazard)"}</option>
              {members
                .filter((m) => !people.includes(m.userId))
                .map((m) => (
                  <option key={m.userId} value={m.userId}>
                    {m.name ?? m.email}
                  </option>
                ))}
            </select>
            {people.length > 0 && (
              <span className="row in-chips">
                {people.map((id) => (
                  <button key={id} type="button" className="chip" aria-pressed="true" onClick={() => setPeople(people.filter((p) => p !== id))}>
                    {name(id)} ✕
                  </button>
                ))}
              </span>
            )}
          </label>
        )}
        <div className="in-two">
          <label className="field">
            When
            <input type="datetime-local" value={occurredAt} onChange={(e) => setOccurredAt(e.target.value)} required />
          </label>
          <label className="field">
            Where
            <input value={location} onChange={(e) => setLocation(e.target.value)} placeholder="Stair unit, stage left" maxLength={200} />
          </label>
        </div>
        <label className="field">
          What happened
          <textarea value={whatHappened} onChange={(e) => setWhatHappened(e.target.value)} maxLength={4000} required rows={4} />
        </label>
        {props.staff && (
          <label className="field">
            What was done
            <textarea
              value={actionTaken}
              onChange={(e) => setActionTaken(e.target.value)}
              placeholder="First aid, who was called, whether they kept rehearsing"
              maxLength={4000}
              rows={3}
            />
          </label>
        )}
        <FormError error={error} />
        <div className="row in-actions">
          <button type="button" className="btn" onClick={props.onClose}>
            Cancel
          </button>
          <button className="btn btn-primary" disabled={busy || !whatHappened.trim()}>
            {props.staff ? "Save report" : "Send to stage managers"}
          </button>
        </div>
      </form>
    </Panel>
  );
}

/** One report: locked original, "Guardian told" for minors, follow-up notes, and resolving. */
export function IncidentDetail(props: {
  showId: string;
  incident: IncidentView;
  canFollowUp: boolean;
  phone: boolean;
  onChanged: () => void | Promise<void>;
  onClose: () => void;
}) {
  const i = props.incident;
  const [note, setNote] = useState("");
  const [toReporter, setToReporter] = useState(false);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(undefined);
    try {
      await fn();
      await props.onChanged();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel title={`${kindLabel(i.kind)}${i.people.length ? ` · ${who(i)}` : ""}`} phone={props.phone} onClose={props.onClose}>
      <div className="stack">
        <span className="muted small">
          Filed by {i.filedByName ?? "someone"}
          {i.private && " (private report)"} · {when(i.filedAt)} · the original can't be changed
        </span>
        <dl className="in-facts">
          <dt>When</dt>
          <dd>{when(i.occurredAt)}</dd>
          {i.location && (
            <>
              <dt>Where</dt>
              <dd>{i.location}</dd>
            </>
          )}
          <dt>What happened</dt>
          <dd className="in-pre">{i.whatHappened}</dd>
          {i.actionTaken && (
            <>
              <dt>What was done</dt>
              <dd className="in-pre">{i.actionTaken}</dd>
            </>
          )}
        </dl>

        {i.guardians.map((g) => (
          <div key={g.userId} className="spread in-guardian-done">
            <span className="stack-sm sf-gap">
              <strong>Guardian told{i.people.length > 1 ? ` (${i.people.find((p) => p.userId === g.userId)?.name ?? ""})` : ""}</strong>
              <span className="muted small">
                {g.told}, {g.toldAt} · ticked by {g.byName}
              </span>
            </span>
            <span className="tag">Done</span>
          </div>
        ))}
        {props.canFollowUp &&
          i.guardiansPending.map((g) => (
            <GuardianStep key={g.userId} pending={g} busy={busy} onTold={(told, at) => run(() => incidentsApi.guardianTold(props.showId, i.incidentId, g.userId, told, at))} />
          ))}

        {(i.notes.length > 0 || props.canFollowUp) && <span className="caps">{props.canFollowUp ? "Follow-up notes" : "Replies"}</span>}
        {i.notes.map((n, k) => (
          <div key={k} className="stack-sm sf-gap in-note">
            <span className="muted small">
              {when(n.at)} · {n.byName}
              {props.canFollowUp && n.toReporter && " · sent to the person who reported it"}
            </span>
            <span className="in-pre">{n.text}</span>
          </div>
        ))}
        {!props.canFollowUp && i.notes.length === 0 && <span className="muted small">No reply yet. Stage management has your report.</span>}

        {props.canFollowUp && (
          <form
            className="stack-sm"
            onSubmit={(e) => {
              e.preventDefault();
              void run(async () => {
                await incidentsApi.addNote(props.showId, i.incidentId, note, toReporter);
                setNote("");
                setToReporter(false);
              });
            }}
          >
            <textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add a follow-up note" maxLength={4000} rows={2} />
            <div className="spread">
              {i.private ? (
                <label className="row small">
                  <input type="checkbox" checked={toReporter} onChange={(e) => setToReporter(e.target.checked)} /> Send to {i.filedByName ?? "them"}
                </label>
              ) : (
                <span />
              )}
              <button className="btn btn-sm" disabled={busy || !note.trim()}>
                Add note
              </button>
            </div>
          </form>
        )}
        <FormError error={error} />
        {props.canFollowUp && (
          <div className="row in-actions">
            {i.status === "open" ? (
              <button
                className="btn btn-primary"
                disabled={busy || i.guardiansPending.length > 0}
                title={i.guardiansPending.length ? "Tick Guardian told first" : undefined}
                onClick={() => void run(() => incidentsApi.setStatus(props.showId, i.incidentId, "resolved"))}
              >
                Mark resolved
              </button>
            ) : (
              <>
                <span className="muted small grow">
                  Resolved by {i.resolvedByName} · {i.resolvedAt && when(i.resolvedAt)}
                </span>
                <button className="btn" disabled={busy} onClick={() => void run(() => incidentsApi.setStatus(props.showId, i.incidentId, "open"))}>
                  Reopen
                </button>
              </>
            )}
          </div>
        )}
      </div>
    </Panel>
  );
}

function GuardianStep(props: {
  pending: IncidentView["guardiansPending"][number];
  busy: boolean;
  onTold: (told: string, at: string) => Promise<void>;
}) {
  const g = props.pending;
  const first = g.contacts[0];
  const [told, setTold] = useState(first ? `${first.name}${first.relationship ? ` (${first.relationship.toLowerCase()})` : ""}, ` : "");
  const [at, setAt] = useState(nowLocal);
  return (
    <form
      className="in-guardian stack-sm"
      onSubmit={(e) => {
        e.preventDefault();
        void props.onTold(told, at);
      }}
    >
      <strong>Tell {g.name ?? "their"}'s guardian</strong>
      {g.contacts.length === 0 && <span className="small">No guardian contact on file. Check the Contacts view.</span>}
      {g.contacts.map((c, k) => (
        <span key={k} className="spread small">
          <span>
            {c.name}
            {c.relationship && ` (${c.relationship.toLowerCase()})`} · {c.phone}
          </span>
          <a className="btn btn-sm btn-outline" href={tel(c.phone)}>
            <Icon name="phone" size={14} /> Call
          </a>
        </span>
      ))}
      <div className="in-two">
        <label className="field">
          Who was told, and how
          <input value={told} onChange={(e) => setTold(e.target.value)} placeholder="Ada Okafor, in person at pickup" maxLength={200} required />
        </label>
        <label className="field">
          When
          <input type="datetime-local" value={at} onChange={(e) => setAt(e.target.value)} required />
        </label>
      </div>
      <button className="btn btn-sm btn-primary in-file" disabled={props.busy || !told.trim()}>
        Guardian told
      </button>
    </form>
  );
}
