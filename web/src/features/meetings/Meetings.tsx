import { useCallback, useEffect, useState } from "react";
import type { ShowPageProps } from "../../App";
import { longDate, shortDate, time12, todayIso } from "../../lib/dates";
import { Link, navigate } from "../../router";
import { ActorShell, StaffShell } from "../../shell";
import { ErrorView, FormError, Icon, Loading, useToast } from "../../ui";
import { meetingsApi, type DeptNoteView, type MeetingDetail, type MeetingPerson, type MeetingSection, type MeetingsHome, type MeetingSummary } from "./api";
import "../reports/reports.css";
import "./meetings.css";

const plural = (n: number, word: string) => `${n} ${n === 1 ? word : word === "person" ? "people" : `${word}s`}`;

/** /shows/:id/meetings and /meetings/:callId. Staff run them; invited staff and crew read them. */
export function MeetingsPage(props: ShowPageProps) {
  const showId = props.view.show.showId;
  const body = props.sub ? <MeetingView showId={showId} callId={props.sub} /> : <MeetingList {...props} />;
  if (props.view.role === "staff") {
    return (
      <StaffShell view={props.view} current="meetings">
        {body}
      </StaffShell>
    );
  }
  return (
    <ActorShell showId={showId} current="calls" archived={props.view.show.status === "archived"}>
      {body}
    </ActorShell>
  );
}

function useLoad<T>(load: () => Promise<T>): [T | undefined, string | undefined, () => Promise<void>, (v: T) => void] {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();
  const reload = useCallback(async () => {
    try {
      setData(await load());
      setError(undefined);
    } catch (err) {
      setError((err as Error).message);
    }
  }, [load]);
  useEffect(() => void reload(), [reload]);
  return [data, error, reload, setData];
}

// ---- The list --------------------------------------------------------------------------------------

function MeetingList(props: ShowPageProps) {
  const show = props.view.show;
  const load = useCallback(() => meetingsApi.home(show.showId), [show.showId]);
  const [home, error, reload] = useLoad<MeetingsHome>(load);
  const [scheduling, setScheduling] = useState(false);

  if (error && !home) return <ErrorView message={error} onRetry={() => void reload()} />;
  if (!home) return <Loading />;
  const mine = new Set(home.mine);
  const open = home.open.filter((c) => c.open > 0).sort((a, b) => Number(mine.has(b.key)) - Number(mine.has(a.key)));

  return (
    <main className="page rp-page">
      <div className="rp-head">
        <span className="kicker">Production meetings</span>
        <h1 className="title-md">{show.name}</h1>
        <p className="muted">
          Each meeting goes around the departments. Action items stay open until that department marks them done, and carry into the next meeting and the nightly reports.
        </p>
      </div>

      {home.canEdit &&
        (scheduling ? (
          <ScheduleMeeting showId={show.showId} home={home} onCancel={() => setScheduling(false)} />
        ) : (
          <div>
            <button type="button" className="btn btn-primary" onClick={() => setScheduling(true)}>
              <Icon name="plus" /> Schedule a meeting
            </button>
          </div>
        ))}

      <section aria-label="Open action items" className="rp-open">
        <h2 className="rp-h2">Open action items</h2>
        {open.length ? (
          <div className="chips">
            {open.map((c) => (
              <span key={c.key} className="chip mt-count">
                {c.name}
                {mine.has(c.key) ? " (you)" : ""} <span className="rp-n">{c.open}</span>
              </span>
            ))}
          </div>
        ) : (
          <p className="muted small">Nothing open. Every department is caught up.</p>
        )}
      </section>

      <MeetingRows showId={show.showId} label="Upcoming" rows={home.upcoming} empty={home.canEdit ? "No meetings scheduled." : "You're not invited to any coming up."} />
      {home.past.length > 0 && <MeetingRows showId={show.showId} label="Past" rows={home.past} />}
    </main>
  );
}

function MeetingRows(props: { showId: string; label: string; rows: MeetingSummary[]; empty?: string }) {
  return (
    <section aria-label={props.label}>
      <h2 className="rp-h2">{props.label}</h2>
      {props.rows.length === 0 ? (
        <p className="muted small">{props.empty}</p>
      ) : (
        <div className="rp-list">
          {props.rows.map((m) => (
            <Link key={m.callId} to={`/shows/${props.showId}/meetings/${m.callId}`} className="rp-row">
              <span className="rp-date">{shortDate(m.date)}</span>
              <span className="rp-row-main">
                <strong>{m.title}</strong>
                <span className="small muted">
                  {time12(m.start)}
                  {m.location ? ` · ${m.location}` : ""} · {plural(m.invited ?? 0, "person")} invited
                  {m.items ? ` · ${plural(m.items, "item")}, ${m.openItems ?? 0} open` : ""}
                </span>
              </span>
              <MeetingTag m={m} />
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}

function MeetingTag(props: { m: MeetingSummary }) {
  const m = props.m;
  if (m.cancelled) return <span className="rp-tag rp-tag-open">Cancelled</span>;
  if (m.publishedAt) return <span className="rp-tag rp-tag-sent">Notes sent</span>;
  if (!m.onSchedule) return <span className="rp-tag rp-tag-draft">Not on schedule yet</span>;
  return <span className="rp-tag rp-tag-draft">Draft notes</span>;
}

function ScheduleMeeting(props: { showId: string; home: MeetingsHome; onCancel: () => void }) {
  const { home } = props;
  // Everyone on staff and everyone placed in a department, to start with.
  const placed = new Set(home.departments.flatMap((d) => d.userIds ?? []));
  const [userIds, setUserIds] = useState<string[]>(home.team.filter((p) => p.role === "staff" || placed.has(p.userId)).map((p) => p.userId));
  const [date, setDate] = useState(todayIso());
  const [start, setStart] = useState("18:00");
  const [end, setEnd] = useState("19:00");
  const [location, setLocation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const flip = (id: string) => setUserIds((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]));

  const create = async () => {
    setError(undefined);
    if (end <= start) return setError("The meeting has to end after it starts.");
    if (!userIds.length) return setError("Invite at least one person.");
    setBusy(true);
    try {
      const made = await meetingsApi.create(props.showId, { date, start, end, location: location.trim() || null, userIds, topics: [] });
      navigate(`/shows/${props.showId}/meetings/${made.meeting.callId}`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <section className="rp-start" aria-label="Schedule a meeting">
      <h2 className="rp-h2">Schedule a meeting</h2>
      <div className="rp-other">
        <label className="field">
          Date
          <input id="mt-date" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label className="field">
          Starts
          <input id="mt-start" type="time" value={start} onChange={(e) => setStart(e.target.value)} />
        </label>
        <label className="field">
          Ends
          <input id="mt-end" type="time" value={end} onChange={(e) => setEnd(e.target.value)} />
        </label>
      </div>
      <label className="field">
        Location <span className="hint">Optional</span>
        <input id="mt-location" value={location} maxLength={200} onChange={(e) => setLocation(e.target.value)} />
      </label>
      <div className="stack-sm">
        <span className="field">Who's invited</span>
        <div className="chips">
          {home.team.map((p) => (
            <button key={p.userId} type="button" className="chip" aria-pressed={userIds.includes(p.userId)} onClick={() => flip(p.userId)}>
              {p.name ?? "Invited"}
            </button>
          ))}
        </div>
      </div>
      <p className="small muted">It goes on the schedule as a production meeting. The people you invite hear about it when you publish that week.</p>
      <FormError error={error} />
      <div className="dialog-actions">
        <button type="button" className="btn" onClick={props.onCancel}>
          Cancel
        </button>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void create()}>
          {busy ? "Scheduling..." : "Schedule it"}
        </button>
      </div>
    </section>
  );
}

// ---- One meeting: the running agenda ----------------------------------------------------------------

function MeetingView(props: { showId: string; callId: string }) {
  const { showId, callId } = props;
  const load = useCallback(() => meetingsApi.get(showId, callId), [showId, callId]);
  const [detail, error, reload, setDetail] = useLoad<MeetingDetail>(load);
  const [toast, say] = useToast();

  if (error && !detail) return <ErrorView message={error} onRetry={() => void reload()} />;
  if (!detail) return <Loading />;
  const m = detail.meeting;
  const edit = detail.canEdit;
  // Invitees see their own departments first; staff see the roll call in order.
  const sections = edit ? detail.sections : [...detail.sections].sort((a, b) => Number(b.mine) - Number(a.mine));
  const shown = edit ? sections : sections.filter((s) => s.minutes || s.items.length || s.carried.length);
  const quiet = edit ? [] : sections.filter((s) => !s.minutes && !s.items.length && !s.carried.length);
  const update = async (body: Parameters<typeof meetingsApi.update>[2]) => setDetail(await meetingsApi.update(showId, callId, body));

  return (
    <main className="page rp-page">
      <Link to={`/shows/${showId}/meetings`} className="rp-back small">
        <Icon name="left" /> All meetings
      </Link>
      <div className="rp-sheet">
        <div className="rp-bar">
          <span className="rp-bar-k">
            {m.publishedAt ? `Notes sent ${shortDate(m.publishedAt.slice(0, 10))}${detail.publishedByName ? ` by ${detail.publishedByName}` : ""}` : edit ? "Draft notes" : "Agenda"}
            {m.cancelled ? " · Cancelled" : ""}
          </span>
          <span className="rp-bar-title">{m.title}</span>
          <span className="rp-bar-w">
            {longDate(m.date)}, {time12(m.start)}
            {m.location ? ` · ${m.location}` : ""} · {plural(detail.invitees.length, "person")} invited
          </span>
        </div>

        {edit && !m.onSchedule && (
          <p className="mt-notice small">
            This meeting isn't on the published schedule yet. Publish that week on the <Link to={`/shows/${showId}/schedule`}>Schedule</Link> so the people invited get it on their calendars.
          </p>
        )}

        {edit && <Invitees showId={showId} detail={detail} onSave={(userIds) => void update({ userIds }).then(() => say("Invites changed. Publish the schedule to tell them."))} />}

        <Topics topics={detail.topics} edit={edit} onSave={(topics) => void update({ topics })} />

        {shown.map((s) => (
          <Department key={s.key} section={s} detail={detail} showId={showId} onMinutes={(text) => void update({ minutes: { [s.key]: text } })} onChanged={reload} />
        ))}
        {quiet.length > 0 && (
          <div className="rp-sec rp-sec-quiet">
            <span>{quiet.map((s) => s.name).join(" · ")}</span>
            <span>Nothing to report</span>
          </div>
        )}

        {edit && !m.cancelled && <PublishBar detail={detail} showId={showId} onSent={(msg) => (say(msg), void reload())} />}
      </div>
      {toast}
    </main>
  );
}

function Invitees(props: { showId: string; detail: MeetingDetail; onSave: (userIds: string[]) => void }) {
  const [open, setOpen] = useState(false);
  const [home, setHome] = useState<MeetingsHome>();
  const ids = props.detail.invitees.map((p) => p.userId);
  const [picked, setPicked] = useState<string[]>(ids);
  const showId = props.showId;
  useEffect(() => {
    if (open && !home) void meetingsApi.home(showId).then(setHome);
  }, [open, home, showId]);
  const flip = (id: string) => setPicked((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]));
  return (
    <>
      <div className="rp-sec">
        <span>Invited</span>
        <button type="button" className="mt-link" onClick={() => setOpen(!open)}>
          {open ? "Done" : "Change"}
        </button>
      </div>
      {open && home ? (
        <div className="mt-pad">
          <div className="chips">
            {home.team.map((p) => (
              <button key={p.userId} type="button" className="chip" aria-pressed={picked.includes(p.userId)} onClick={() => flip(p.userId)}>
                {p.name ?? "Invited"}
              </button>
            ))}
          </div>
          <div className="dialog-actions">
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={!picked.length}
              onClick={() => {
                props.onSave(picked);
                setOpen(false);
              }}
            >
              Save invites
            </button>
          </div>
        </div>
      ) : (
        <p className="mt-pad small muted">{props.detail.invitees.map((p) => p.name ?? "Invited").join(", ")}</p>
      )}
    </>
  );
}

function Topics(props: { topics: string[]; edit: boolean; onSave: (topics: string[]) => void }) {
  const [text, setText] = useState("");
  if (!props.edit && !props.topics.length) return null;
  return (
    <section aria-label="Topics">
      <div className="rp-sec">
        <span>Topics</span>
        <span>{props.topics.length || ""}</span>
      </div>
      <ul className="rp-notes">
        {props.topics.map((t, i) => (
          <li key={`${i}-${t}`} className="rp-note">
            <span className="rp-bullet" aria-hidden>
              •
            </span>
            <span className="rp-note-text">{t}</span>
            {props.edit && (
              <span className="rp-note-end">
                <button type="button" className="rp-x" aria-label={`Remove ${t}`} onClick={() => props.onSave(props.topics.filter((_, j) => j !== i))}>
                  <Icon name="x" />
                </button>
              </span>
            )}
          </li>
        ))}
      </ul>
      {props.edit && (
        <form
          className="rp-add"
          onSubmit={(e) => {
            e.preventDefault();
            if (!text.trim()) return;
            props.onSave([...props.topics, text.trim()]);
            setText("");
          }}
        >
          <input id="mt-topic" value={text} onChange={(e) => setText(e.target.value)} placeholder="Add a topic, like the tech week schedule" maxLength={200} aria-label="Add a topic" />
          {text.trim() && (
            <button type="submit" className="btn btn-sm btn-primary">
              Add
            </button>
          )}
        </form>
      )}
    </section>
  );
}

function Department(props: {
  section: MeetingSection;
  detail: MeetingDetail;
  showId: string;
  onMinutes: (text: string) => void;
  onChanged: () => Promise<void>;
}) {
  const { section: s, detail, showId } = props;
  const edit = detail.canEdit;
  const callId = detail.meeting.callId;
  const [text, setText] = useState("");
  const [owner, setOwner] = useState("");
  const [error, setError] = useState<string>();
  const add = async () => {
    if (!text.trim()) return;
    setError(undefined);
    try {
      await meetingsApi.addItem(showId, callId, s.key, text.trim(), owner || undefined);
      setText("");
      setOwner("");
      await props.onChanged();
    } catch (err) {
      setError((err as Error).message);
    }
  };
  const open = [...s.items, ...s.carried].filter((n) => n.status === "open").length;
  return (
    <section aria-label={s.name}>
      <div className={`rp-sec${s.mine ? " rp-sec-mine" : ""}`}>
        <span>
          {s.name}
          {s.mine ? " (you)" : ""}
        </span>
        <span>{open ? `${open} open` : ""}</span>
      </div>
      {edit ? (
        <textarea
          id={`mt-min-${s.key}`}
          className="rp-text mt-minutes"
          defaultValue={s.minutes ?? ""}
          maxLength={4000}
          rows={1}
          placeholder={`What did ${s.name.toLowerCase()} report?`}
          onBlur={(e) => e.target.value !== (s.minutes ?? "") && props.onMinutes(e.target.value)}
        />
      ) : (
        s.minutes && <p className="rp-general">{s.minutes}</p>
      )}
      <ul className="rp-notes">
        {s.items.map((n) => (
          <ItemRow
            key={n.noteId}
            showId={showId}
            item={n}
            fresh
            onRemove={edit ? () => meetingsApi.removeItem(showId, callId, n.noteId).then(props.onChanged) : undefined}
            onChanged={props.onChanged}
          />
        ))}
        {s.carried.map((n) => (
          <ItemRow key={n.noteId} showId={showId} item={n} onChanged={props.onChanged} />
        ))}
      </ul>
      {edit && (
        <form
          className="rp-add mt-add"
          onSubmit={(e) => {
            e.preventDefault();
            void add();
          }}
        >
          <input id={`mt-add-${s.key}`} value={text} onChange={(e) => setText(e.target.value)} placeholder={`Add an action item for ${s.name}`} maxLength={1000} aria-label={`Add an action item for ${s.name}`} />
          {text.trim() && (
            <>
              <select id={`mt-owner-${s.key}`} className="input-sm" value={owner} onChange={(e) => setOwner(e.target.value)} aria-label="Who's doing it">
                <option value="">Anyone in {s.name}</option>
                {detail.invitees.map((p: MeetingPerson) => (
                  <option key={p.userId} value={p.userId}>
                    {p.name ?? "Invited"}
                  </option>
                ))}
              </select>
              <button type="submit" className="btn btn-sm btn-primary">
                Add
              </button>
            </>
          )}
        </form>
      )}
      <FormError error={error} />
    </section>
  );
}

function ItemRow(props: { showId: string; item: DeptNoteView; fresh?: boolean; onRemove?: () => Promise<void>; onChanged: () => Promise<void> }) {
  const n = props.item;
  const [busy, setBusy] = useState(false);
  const done = n.status === "done";
  const toggle = async () => {
    setBusy(true);
    try {
      await meetingsApi.setItemStatus(props.showId, n.noteId, done ? "open" : "done");
      await props.onChanged();
    } finally {
      setBusy(false);
    }
  };
  return (
    <li className={`rp-note${done ? " rp-note-done" : ""}`}>
      <span className="rp-bullet" aria-hidden>
        •
      </span>
      <span className="rp-note-text">
        {n.text}
        {n.ownerName && <span className="small muted"> · {n.ownerName}</span>}
        {!props.fresh && <span className="small muted"> · {n.sourceDate ? `open since ${shortDate(n.sourceDate)}` : "still open"}</span>}
        {done && n.closedByName && <span className="small muted"> · done by {n.closedByName}</span>}
      </span>
      <span className="rp-note-end">
        {n.canClose ? (
          <button type="button" className={`rp-tag rp-tag-btn ${done ? "rp-tag-done" : "rp-tag-open"}`} disabled={busy} onClick={() => void toggle()} aria-pressed={done}>
            {done ? "Done" : "Mark done"}
          </button>
        ) : (
          <span className={`rp-tag ${done ? "rp-tag-done" : props.fresh ? "rp-tag-new" : "rp-tag-open"}`}>{done ? "Done" : props.fresh ? "New" : "Open"}</span>
        )}
        {props.onRemove && (
          <button type="button" className="rp-x" aria-label="Remove action item" onClick={() => void props.onRemove?.()}>
            <Icon name="x" />
          </button>
        )}
      </span>
    </li>
  );
}

function PublishBar(props: { detail: MeetingDetail; showId: string; onSent: (message: string) => void }) {
  const { detail, showId } = props;
  const m = detail.meeting;
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const send = async () => {
    setBusy(true);
    setError(undefined);
    try {
      const res = await meetingsApi.publish(showId, m.callId);
      setConfirming(false);
      props.onSent(`Notes sent to ${plural(res.recipients, "person")}`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="rp-send">
      {confirming ? (
        <>
          <span className="small">
            Email {m.publishedAt ? "the updated notes" : "the notes"} to {plural(detail.invitees.length, "person")} invited? Each sees their own action items first.
          </span>
          <button type="button" className="btn btn-outline btn-sm" onClick={() => setConfirming(false)}>
            Cancel
          </button>
          <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={() => void send()}>
            Send
          </button>
        </>
      ) : (
        <>
          <span className="small muted">{m.publishedAt ? (detail.unsentChanges ? "Changed since the notes went out." : "Notes are out.") : "Saved as you go. Only staff see the notes until you publish them."}</span>
          {(!m.publishedAt || detail.unsentChanges) && (
            <button type="button" className="btn btn-primary" onClick={() => setConfirming(true)}>
              {m.publishedAt ? "Send update" : "Publish notes"}
            </button>
          )}
        </>
      )}
      <FormError error={error} />
    </div>
  );
}

// ---- My calls card (invited crew) --------------------------------------------------------------------

export function MeetingsCard(props: { showId: string }) {
  const [home, setHome] = useState<MeetingsHome>();
  useEffect(() => {
    let live = true;
    meetingsApi
      .home(props.showId)
      .then((h) => live && setHome(h))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [props.showId]);
  if (!home) return null;
  const next = home.upcoming[0];
  const latest = home.past.find((m) => m.publishedAt);
  const target = next ?? latest;
  if (!target) return null;
  const line = next ? `Next: ${shortDate(next.date)}, ${time12(next.start)}` : `Notes from ${shortDate(latest!.date)}`;
  return (
    <Link to={`/shows/${props.showId}/meetings/${target.callId}`} className="rp-card">
      <Icon name="people" />
      <span>
        <strong>Production meetings</strong>
        <span className="small muted">{line}</span>
      </span>
      <Icon name="right" />
    </Link>
  );
}
