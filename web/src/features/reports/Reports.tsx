import { useCallback, useEffect, useState } from "react";
import type { ShowPageProps } from "../../App";
import { longDate, shortDate, time12, todayIso } from "../../lib/dates";
import { Link, navigate } from "../../router";
import { ActorShell, StaffShell } from "../../shell";
import { ErrorView, FormError, Icon, Loading, useToast } from "../../ui";
import {
  reportsApi,
  type CallOption,
  type DepartmentIn,
  type DepartmentsView,
  type DeptNoteView,
  type NotesView,
  type ReportDetail,
  type ReportSection,
  type ReportsHome,
  type UpdateReportBody,
} from "./api";
import "./reports.css";

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
const KIND = { rehearsal: "Rehearsal report", performance: "Performance report" } as const;

/** /shows/:id/reports, /reports/:reportId and /reports/departments. Staff and crew only. */
export function ReportsPage(props: ShowPageProps) {
  const showId = props.view.show.showId;
  const staff = props.view.role === "staff";
  let body;
  if (props.sub === "departments") body = <Departments showId={showId} />;
  else if (props.sub) body = <ReportView showId={showId} reportId={props.sub} />;
  else body = <ReportList {...props} />;
  if (staff) {
    return (
      <StaffShell view={props.view} current="reports">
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

function ReportList(props: ShowPageProps) {
  const show = props.view.show;
  const load = useCallback(() => reportsApi.home(show.showId), [show.showId]);
  const [home, error, reload] = useLoad<ReportsHome>(load);
  const [dept, setDept] = useState<string>();

  if (error && !home) return <ErrorView message={error} onRetry={() => void reload()} />;
  if (!home) return <Loading />;
  const mine = new Set(home.mine);
  const counts = [...home.open].sort((a, b) => Number(mine.has(b.key)) - Number(mine.has(a.key)));
  const anyOpen = counts.some((c) => c.open > 0);

  return (
    <main className="page rp-page">
      <div className="rp-head">
        <span className="kicker">Reports</span>
        <h1 className="title-md">{show.name}</h1>
        <p className="muted">
          The nightly report to staff and crew, with notes for each department. Notes stay open until that department marks them done.
        </p>
        {props.view.role === "staff" && (
          <Link to={`/shows/${show.showId}/reports/departments`} className="small rp-link">
            Departments and who's in them
          </Link>
        )}
      </div>

      {home.canWrite && <StartReport showId={show.showId} calls={home.calls} />}

      <section aria-label="Open notes" className="rp-open">
        <h2 className="rp-h2">Open notes</h2>
        {anyOpen ? (
          <div className="chips">
            {counts
              .filter((c) => c.open > 0)
              .map((c) => (
                <button
                  key={c.key}
                  type="button"
                  className="chip"
                  aria-pressed={dept === c.key}
                  onClick={() => setDept(dept === c.key ? undefined : c.key)}
                >
                  {c.name}
                  {mine.has(c.key) ? " (you)" : ""} <span className="rp-n">{c.open}</span>
                </button>
              ))}
          </div>
        ) : (
          <p className="muted small">Nothing open. Every department is caught up.</p>
        )}
        {dept && <OpenNotes showId={show.showId} department={dept} onChanged={reload} />}
      </section>

      <section aria-label="Reports">
        <h2 className="rp-h2">Reports</h2>
        {home.reports.length === 0 ? (
          <p className="muted small">No reports yet.{home.canWrite ? " Start one from tonight's call above." : ""}</p>
        ) : (
          <div className="rp-list">
            {home.reports.map((r) => (
              <Link key={r.reportId} to={`/shows/${show.showId}/reports/${r.reportId}`} className="rp-row">
                <span className="rp-date">{shortDate(r.date)}</span>
                <span className="rp-row-main">
                  <strong>{r.title}</strong>
                  <span className="small muted">
                    {KIND[r.kind ?? "rehearsal"]} · {plural(r.noteCount ?? 0, "note")}
                  </span>
                </span>
                {r.sentAt ? <span className="rp-tag rp-tag-sent">Sent</span> : <span className="rp-tag rp-tag-draft">Draft</span>}
              </Link>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}

function StartReport(props: { showId: string; calls: CallOption[] }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [date, setDate] = useState(todayIso());
  const [kind, setKind] = useState<"rehearsal" | "performance">("rehearsal");
  const fresh = props.calls.filter((c) => !c.hasReport).slice(0, 4);

  const start = async (body: Parameters<typeof reportsApi.create>[1]) => {
    setBusy(true);
    setError(undefined);
    try {
      const made = await reportsApi.create(props.showId, body);
      navigate(`/shows/${props.showId}/reports/${made.reportId}`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <section className="rp-start" aria-label="Start a report">
      <h2 className="rp-h2">Write a report</h2>
      {fresh.map((c) => (
        <button key={c.callId} type="button" className="rp-call" disabled={busy} onClick={() => void start({ callId: c.callId })}>
          <span className="rp-date">{shortDate(c.date)}</span>
          <span className="rp-row-main">
            <strong>{c.label}</strong>
            <span className="small muted">
              {time12(c.start)} to {time12(c.end)}
            </span>
          </span>
          <Icon name="right" />
        </button>
      ))}
      <div className="rp-other">
        <label className="field">
          Another day
          <input id="rp-date" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label className="field">
          Kind
          <select id="rp-kind" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
            <option value="rehearsal">Rehearsal</option>
            <option value="performance">Performance</option>
          </select>
        </label>
        <button type="button" className="btn btn-outline" disabled={busy || !date} onClick={() => void start({ date, kind })}>
          Start
        </button>
      </div>
      <FormError error={error} />
    </section>
  );
}

function OpenNotes(props: { showId: string; department: string; onChanged: () => Promise<void> }) {
  const { showId, department } = props;
  const load = useCallback(() => reportsApi.openNotes(showId, department), [showId, department]);
  const [notes, error, reload] = useLoad<NotesView>(load);
  if (error) return <FormError error={error} />;
  if (!notes) return <Loading />;
  return (
    <ul className="rp-notes rp-notes-boxed">
      {notes.notes.map((n) => (
        <NoteRow
          key={n.noteId}
          showId={showId}
          note={n}
          onChanged={async () => {
            await reload();
            await props.onChanged();
          }}
        />
      ))}
    </ul>
  );
}

// ---- One report -------------------------------------------------------------------------------------

function ReportView(props: { showId: string; reportId: string }) {
  const { showId, reportId } = props;
  const load = useCallback(() => reportsApi.get(showId, reportId), [showId, reportId]);
  const [detail, error, reload] = useLoad<ReportDetail>(load);
  const [toast, say] = useToast();

  if (error && !detail) return <ErrorView message={error} onRetry={() => void reload()} />;
  if (!detail) return <Loading />;
  const r = detail.report;
  const sections = [...detail.sections].sort((a, b) => Number(b.mine) - Number(a.mine));
  const busy = sections.filter((s) => s.notes.length || s.carried.length || detail.canEdit);
  const quiet = detail.canEdit ? [] : sections.filter((s) => !s.notes.length && !s.carried.length);

  return (
    <main className="page rp-page">
      <Link to={`/shows/${showId}/reports`} className="rp-back small">
        <Icon name="left" /> All reports
      </Link>
      <div className="rp-sheet">
        <div className="rp-bar">
          <span className="rp-bar-k">
            {KIND[r.kind ?? "rehearsal"]} · {r.sentAt ? `Sent ${shortDate(r.sentAt.slice(0, 10))}${r.sentByName ? ` by ${r.sentByName}` : ""}` : "Draft"}
          </span>
          {detail.canEdit ? (
            <input
              id="rp-title"
              className="rp-bar-title"
              defaultValue={r.title}
              maxLength={100}
              aria-label="Title"
              onBlur={(e) => {
                const title = e.target.value.trim();
                if (title && title !== r.title) void reportsApi.update(showId, reportId, { title }).then(reload);
              }}
            />
          ) : (
            <span className="rp-bar-title">{r.title}</span>
          )}
          <span className="rp-bar-w">{longDate(r.date)}</span>
        </div>

        <Facts detail={detail} showId={showId} onSaved={reload} />

        <div className="rp-sec">
          <span>General</span>
        </div>
        {detail.canEdit ? (
          <textarea
            id="rp-general"
            className="rp-text"
            defaultValue={r.general ?? ""}
            maxLength={4000}
            rows={3}
            placeholder="How the night went, schedule notes, anything for everyone"
            onBlur={(e) => {
              const general = e.target.value;
              if (general !== (r.general ?? "")) void reportsApi.update(showId, reportId, { general }).then(reload);
            }}
          />
        ) : (
          <p className="rp-general">{r.general || <span className="muted">No general notes.</span>}</p>
        )}

        {busy.map((s) => (
          <Section key={s.key} section={s} detail={detail} showId={showId} onChanged={reload} />
        ))}
        {quiet.length > 0 && (
          <div className="rp-sec rp-sec-quiet">
            <span>{quiet.map((s) => s.name).join(" · ")}</span>
            <span>No notes</span>
          </div>
        )}

        {detail.canSend && <SendBar detail={detail} showId={showId} onSent={(m) => (say(m), void reload())} />}
      </div>
      {toast}
    </main>
  );
}

const REHEARSAL_TIMES: [keyof UpdateReportBody, string][] = [
  ["start", "Started"],
  ["end", "Ended"],
];
const PERFORMANCE_TIMES: [keyof UpdateReportBody, string][] = [
  ["houseOpen", "House open"],
  ["curtainUp", "Curtain up"],
  ["intermissionStart", "Intermission"],
  ["intermissionEnd", "Intermission ends"],
  ["curtainDown", "Curtain down"],
];

function Facts(props: { detail: ReportDetail; showId: string; onSaved: () => Promise<void> }) {
  const { detail, showId } = props;
  const r = detail.report;
  const save = (body: UpdateReportBody) => void reportsApi.update(showId, r.reportId, body).then(props.onSaved);
  const perf = r.kind === "performance";
  const times = perf ? PERFORMANCE_TIMES : REHEARSAL_TIMES;
  const value = (k: keyof UpdateReportBody) => (r as Record<string, unknown>)[k] as string | null | undefined;
  const absent = detail.attendance.filter((a) => a.status === "absent");
  const late = detail.attendance.filter((a) => a.status !== "absent");
  const who = (a: (typeof detail.attendance)[number]) =>
    `${a.name ?? "Someone"}${a.time ? ` (${a.status === "left_early" ? "left " : ""}${time12(a.time)})` : a.status === "left_early" ? " (left early)" : ""}`;

  return (
    <>
      <div className="rp-sec">
        <span>{perf ? "Tonight's performance" : "Tonight"}</span>
      </div>
      <dl className="rp-facts">
        {times.map(([k, label]) =>
          detail.canEdit ? (
            <div key={k} className="rp-fact">
              <dt>
                <label htmlFor={`rp-${k}`}>{label}</label>
              </dt>
              <dd>
                <input id={`rp-${k}`} type="time" className="input-sm" defaultValue={value(k) ?? ""} onBlur={(e) => e.target.value !== (value(k) ?? "") && save({ [k]: e.target.value || null })} />
              </dd>
            </div>
          ) : value(k) ? (
            <div key={k} className="rp-fact">
              <dt>{label}</dt>
              <dd>{time12(value(k))}</dd>
            </div>
          ) : null,
        )}
        {perf && (detail.canEdit || r.houseCount != null) && (
          <div className="rp-fact">
            <dt>
              <label htmlFor="rp-house">House</label>
            </dt>
            <dd>
              {detail.canEdit ? (
                <input
                  id="rp-house"
                  type="number"
                  min={0}
                  className="input-sm rp-num"
                  defaultValue={r.houseCount ?? ""}
                  onBlur={(e) => {
                    const n = e.target.value === "" ? null : Number(e.target.value);
                    if (n !== (r.houseCount ?? null)) save({ houseCount: n });
                  }}
                />
              ) : (
                r.houseCount
              )}
            </dd>
          </div>
        )}
        {!perf && (detail.canEdit || r.worked) && (
          <div className="rp-fact rp-fact-wide">
            <dt>
              <label htmlFor="rp-worked">Worked</label>
            </dt>
            <dd>
              {detail.canEdit ? (
                <input id="rp-worked" className="input-sm" defaultValue={r.worked ?? ""} maxLength={1000} onBlur={(e) => e.target.value !== (r.worked ?? "") && save({ worked: e.target.value })} />
              ) : (
                r.worked
              )}
            </dd>
          </div>
        )}
        <div className="rp-fact rp-fact-wide">
          <dt>Absent</dt>
          <dd>{absent.length ? absent.map(who).join(", ") : "Nobody"}</dd>
        </div>
        {late.length > 0 && (
          <div className="rp-fact rp-fact-wide">
            <dt>Late or left</dt>
            <dd>{late.map(who).join(", ")}</dd>
          </div>
        )}
      </dl>
      {!r.sentAt && <p className="rp-from small muted">Absent and late come from attendance, and are kept as they are when you send.</p>}
    </>
  );
}

function Section(props: { section: ReportSection; detail: ReportDetail; showId: string; onChanged: () => Promise<void> }) {
  const { section: s, detail, showId } = props;
  const [text, setText] = useState("");
  const [error, setError] = useState<string>();
  const add = async () => {
    if (!text.trim()) return;
    setError(undefined);
    try {
      await reportsApi.addNote(showId, detail.report.reportId, s.key, text.trim());
      setText("");
      await props.onChanged();
    } catch (err) {
      setError((err as Error).message);
    }
  };
  const count = s.notes.length + s.carried.length;
  return (
    <section aria-label={s.name}>
      <div className={`rp-sec${s.mine ? " rp-sec-mine" : ""}`}>
        <span>
          {s.name}
          {s.mine ? " (you)" : ""}
        </span>
        <span>{count ? count : "No notes"}</span>
      </div>
      <ul className="rp-notes">
        {s.notes.map((n) => (
          <NoteRow
            key={n.noteId}
            showId={showId}
            note={n}
            tag={n.status === "done" ? undefined : "new"}
            onRemove={detail.canEdit ? () => reportsApi.removeNote(showId, detail.report.reportId, n.noteId).then(props.onChanged) : undefined}
            onChanged={props.onChanged}
          />
        ))}
        {s.carried.map((n) => (
          <NoteRow key={n.noteId} showId={showId} note={n} carried onChanged={props.onChanged} />
        ))}
      </ul>
      {detail.canEdit && (
        <form
          className="rp-add"
          onSubmit={(e) => {
            e.preventDefault();
            void add();
          }}
        >
          <input
            id={`rp-add-${s.key}`}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={`Add a ${s.name.toLowerCase()} note`}
            maxLength={1000}
            aria-label={`Add a ${s.name} note`}
          />
          {text.trim() && (
            <button type="submit" className="btn btn-sm btn-primary">
              Add
            </button>
          )}
        </form>
      )}
      <FormError error={error} />
    </section>
  );
}

function NoteRow(props: {
  showId: string;
  note: DeptNoteView;
  tag?: "new";
  carried?: boolean;
  onRemove?: () => Promise<void>;
  onChanged: () => Promise<void>;
}) {
  const n = props.note;
  const [busy, setBusy] = useState(false);
  const done = n.status === "done";
  const toggle = async () => {
    setBusy(true);
    try {
      await reportsApi.setNoteStatus(props.showId, n.noteId, done ? "open" : "done");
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
        {props.carried && <span className="small muted"> · {n.sourceDate ? `from ${shortDate(n.sourceDate)}` : "still open"}</span>}
        {done && n.closedByName && <span className="small muted"> · done by {n.closedByName}</span>}
      </span>
      <span className="rp-note-end">
        {n.canClose && !n.draft ? (
          <button type="button" className={`rp-tag rp-tag-btn ${done ? "rp-tag-done" : "rp-tag-open"}`} disabled={busy} onClick={() => void toggle()} aria-pressed={done}>
            {done ? "Done" : "Mark done"}
          </button>
        ) : (
          <span className={`rp-tag ${done ? "rp-tag-done" : props.tag === "new" ? "rp-tag-new" : "rp-tag-open"}`}>{done ? "Done" : props.tag === "new" ? "New" : "Open"}</span>
        )}
        {props.onRemove && (
          <button type="button" className="rp-x" aria-label="Remove note" onClick={() => void props.onRemove?.()}>
            <Icon name="x" />
          </button>
        )}
      </span>
    </li>
  );
}

function SendBar(props: { detail: ReportDetail; showId: string; onSent: (message: string) => void }) {
  const { detail, showId } = props;
  const r = detail.report;
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const send = async () => {
    setBusy(true);
    setError(undefined);
    try {
      const res = await reportsApi.send(showId, r.reportId);
      setConfirming(false);
      props.onSent(`Sent to ${plural(res.recipients, "person")}`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const remove = async () => {
    await reportsApi.remove(showId, r.reportId);
    navigate(`/shows/${showId}/reports`);
  };
  return (
    <div className="rp-send">
      {confirming ? (
        <>
          <span className="small">
            {r.sentAt ? "Send the updated report" : "Send this report"} to {plural(detail.recipients, "staff and crew member")}?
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
          {!r.sentAt && (
            <button type="button" className="btn btn-outline btn-sm" onClick={() => void remove()}>
              Delete draft
            </button>
          )}
          <button type="button" className="btn btn-primary" onClick={() => setConfirming(true)}>
            {r.sentAt ? "Send update" : "Send report"}
          </button>
        </>
      )}
      <FormError error={error} />
    </div>
  );
}

// ---- Departments ------------------------------------------------------------------------------------

function Departments(props: { showId: string }) {
  const { showId } = props;
  const load = useCallback(() => reportsApi.departments(showId), [showId]);
  const [view, error, reload, setView] = useLoad<DepartmentsView>(load);
  const [rows, setRows] = useState<DepartmentIn[]>();
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string>();
  const [toast, say] = useToast();
  useEffect(() => {
    if (view) setRows(view.departments.map((d) => ({ key: d.key, name: d.name, userIds: d.userIds ?? [] })));
  }, [view]);

  if (error && !view) return <ErrorView message={error} onRetry={() => void reload()} />;
  if (!view || !rows) return <Loading />;
  const set = (i: number, patch: Partial<DepartmentIn>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const move = (i: number, by: number) => {
    const next = [...rows];
    const [row] = next.splice(i, 1);
    next.splice(i + by, 0, row!);
    setRows(next);
  };
  const save = async () => {
    setSaving(true);
    setSaveError(undefined);
    try {
      setView(await reportsApi.saveDepartments(showId, rows.filter((r) => r.name.trim())));
      say("Departments saved");
    } catch (err) {
      setSaveError((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <main className="page rp-page">
      <Link to={`/shows/${showId}/reports`} className="rp-back small">
        <Icon name="left" /> Reports
      </Link>
      <div className="rp-head">
        <span className="kicker">Departments</span>
        <h1 className="title-md">Who gets which notes</h1>
        <p className="muted">
          Reports list departments in this order. People in a department see its notes first and can mark them done.
          {view.saved ? "" : " This is the starting list, with people placed by their department or title."}
        </p>
      </div>
      <div className="rp-depts">
        {rows.map((d, i) => (
          <div key={d.key ?? `new-${i}`} className="rp-dept">
            <div className="rp-dept-top">
              <input
                id={`rp-dept-${i}`}
                className="input-sm"
                value={d.name}
                maxLength={60}
                aria-label="Department name"
                disabled={!view.canEdit}
                onChange={(e) => set(i, { name: e.target.value })}
              />
              {view.canEdit && (
                <span className="rp-dept-tools">
                  <button type="button" className="rp-x" aria-label="Move up" disabled={i === 0} onClick={() => move(i, -1)}>
                    <Icon name="up" />
                  </button>
                  <button type="button" className="rp-x" aria-label="Move down" disabled={i === rows.length - 1} onClick={() => move(i, 1)}>
                    <Icon name="down" />
                  </button>
                  <button type="button" className="rp-x" aria-label={`Remove ${d.name}`} onClick={() => setRows(rows.filter((_, j) => j !== i))}>
                    <Icon name="trash" />
                  </button>
                </span>
              )}
            </div>
            <div className="chips">
              {view.team.map((m) => {
                const on = (d.userIds ?? []).includes(m.userId);
                return (
                  <button
                    key={m.userId}
                    type="button"
                    className="chip"
                    aria-pressed={on}
                    disabled={!view.canEdit}
                    onClick={() => set(i, { userIds: on ? (d.userIds ?? []).filter((u) => u !== m.userId) : [...(d.userIds ?? []), m.userId] })}
                  >
                    {m.name ?? "Invited"}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>
      {view.canEdit && (
        <div className="rp-send">
          <button type="button" className="btn btn-dashed" onClick={() => setRows([...rows, { name: "", userIds: [] }])}>
            <Icon name="plus" /> Add a department
          </button>
          <button type="button" className="btn btn-primary" disabled={saving} onClick={() => void save()}>
            Save
          </button>
        </div>
      )}
      <FormError error={saveError} />
      {toast}
    </main>
  );
}

// ---- My calls card (crew) ----------------------------------------------------------------------------

export function ReportsCard(props: { showId: string }) {
  const [home, setHome] = useState<ReportsHome>();
  useEffect(() => {
    let live = true;
    reportsApi
      .home(props.showId)
      .then((h) => live && setHome(h))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [props.showId]);
  if (!home) return null;
  const mine = new Set(home.mine);
  const open = home.open.filter((c) => mine.has(c.key) && c.open > 0);
  const latest = home.reports.find((r) => r.sentAt);
  if (!home.canWrite && !latest && open.length === 0) return null;
  const line = open.length
    ? open.map((c) => `${c.open} open ${c.name.toLowerCase()} note${c.open === 1 ? "" : "s"}`).join(", ")
    : latest
      ? `Latest: ${latest.title}, ${shortDate(latest.date)}`
      : "Write tonight's report";
  return (
    <Link to={`/shows/${props.showId}/reports`} className="rp-card">
      <Icon name="lines" />
      <span>
        <strong>Rehearsal reports</strong>
        <span className="small muted">{line}</span>
      </span>
      <Icon name="right" />
    </Link>
  );
}
