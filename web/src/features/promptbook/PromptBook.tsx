import { useCallback, useEffect, useMemo, useState } from "react";
import type { ShowPageProps } from "../../App";
import { Link } from "../../router";
import { ActorShell, StaffShell } from "../../shell";
import { Dialog, ErrorView, FormError, Icon, Loading, useToast } from "../../ui";
import { DEPTS, deptLabel, promptBookApi, type Cue, type CueDept, type PromptBook, type PromptBookScene } from "./api";
import "./promptbook.css";

/** The cue sheet: every cue in script order under its scene, filterable by department. */
export function PromptBookPage(props: ShowPageProps) {
  const showId = props.view.show.showId;
  const staff = props.view.role === "staff";
  const [book, setBook] = useState<PromptBook>();
  const [error, setError] = useState<string>();
  const [dept, setDept] = useState<CueDept | "all">("all");
  const [editing, setEditing] = useState<Cue | { after?: Cue }>();
  const [importing, setImporting] = useState(false);
  const [toast, showToast] = useToast();

  const load = useCallback(async () => {
    try {
      setBook(await promptBookApi.book(showId));
      setError(undefined);
    } catch (err) {
      setError((err as Error).message);
    }
  }, [showId]);
  useEffect(() => void load(), [load]);

  const move = async (cue: Cue, direction: "up" | "down") => {
    try {
      await promptBookApi.move(showId, cue.cueId, direction);
      await load();
    } catch (err) {
      showToast(`Couldn't move it: ${(err as Error).message}`);
    }
  };

  let body;
  if (error && !book) body = <ErrorView message={error} onRetry={() => void load()} />;
  else if (!book) body = <Loading />;
  else {
    const counts = new Map<CueDept, number>();
    for (const c of book.cues) counts.set(c.dept, (counts.get(c.dept) ?? 0) + 1);
    const shown = dept === "all" ? book.cues : book.cues.filter((c) => c.dept === dept);
    body = (
      <main className="page pb-page">
        <div className="page-head pb-head">
          <div>
            <span className="kicker">Prompt book</span>
            <h1 className="title-md">{props.view.show.name}</h1>
          </div>
          <div className="row pb-actions">
            {book.cues.length > 0 && (
              <Link to={`/shows/${showId}/cues/call`} className="btn btn-primary">
                Call the show
              </Link>
            )}
            {book.cues.length > 0 && (
              <button type="button" className="btn" onClick={() => window.print()}>
                Print
              </button>
            )}
            {book.canEdit && (
              <button type="button" className="btn" onClick={() => setImporting(true)}>
                Import
              </button>
            )}
            {book.canEdit && (
              <button type="button" className="btn" onClick={() => setEditing({ after: undefined })}>
                <Icon name="plus" /> Cue
              </button>
            )}
          </div>
        </div>

        {book.cues.length === 0 ? (
          <div className="empty">
            <strong>No cues yet</strong>
            <span>
              {book.canEdit
                ? "Add each light, sound, fly and deck cue with the script page and the line it's called on, or import them from a spreadsheet. Then call the show from your phone."
                : "Stage management hasn't added any cues yet."}
            </span>
          </div>
        ) : (
          <>
            <div className="chips pb-filters" role="group" aria-label="Department">
              <button type="button" className="chip" aria-pressed={dept === "all"} onClick={() => setDept("all")}>
                All <span className="pb-n">{book.cues.length}</span>
              </button>
              {DEPTS.filter((d) => counts.has(d.id)).map((d) => (
                <button key={d.id} type="button" className="chip" aria-pressed={dept === d.id} onClick={() => setDept(d.id)} title={d.name}>
                  {d.label} <span className="pb-n">{counts.get(d.id)}</span>
                </button>
              ))}
            </div>
            <CueTable
              cues={shown}
              scenes={book.scenes}
              canEdit={book.canEdit}
              onEdit={(c) => setEditing(c)}
              onAddAfter={(c) => setEditing({ after: c })}
              onMove={(c, d) => void move(c, d)}
            />
          </>
        )}
      </main>
    );
  }

  const dialogs = (
    <>
      {editing && book && (
        <CueDialog
          showId={showId}
          scenes={book.scenes}
          cue={"cueId" in editing ? editing : undefined}
          after={"cueId" in editing ? undefined : editing.after}
          onClose={() => setEditing(undefined)}
          onSaved={async (message, keepOpen) => {
            if (!keepOpen) setEditing(undefined);
            await load();
            showToast(message);
          }}
        />
      )}
      {importing && (
        <ImportDialog
          showId={showId}
          hasCues={(book?.cues.length ?? 0) > 0}
          onClose={() => setImporting(false)}
          onDone={async (message) => {
            setImporting(false);
            await load();
            showToast(message);
          }}
        />
      )}
      {toast}
    </>
  );

  if (staff) {
    return (
      <StaffShell view={props.view} current="cues">
        {body}
        {dialogs}
      </StaffShell>
    );
  }
  return (
    <ActorShell showId={showId} current="show" archived={props.view.show.status === "archived"}>
      {body}
      {dialogs}
    </ActorShell>
  );
}

export function DeptTag(props: { dept: CueDept }) {
  return <span className={`pb-dept pb-${props.dept}`}>{deptLabel(props.dept)}</span>;
}

function sceneTitle(s: PromptBookScene) {
  return `${s.actName ? `${s.actName} · ` : ""}${s.number} ${s.name}`;
}

function CueTable(props: {
  cues: Cue[];
  scenes: PromptBookScene[];
  canEdit: boolean;
  onEdit: (c: Cue) => void;
  onAddAfter: (c: Cue) => void;
  onMove: (c: Cue, d: "up" | "down") => void;
}) {
  const sceneOf = useMemo(() => new Map(props.scenes.map((s) => [s.sceneId, s])), [props.scenes]);
  // A scene heading each time the scene changes down the list.
  const rows: ({ kind: "scene"; title: string; key: string } | { kind: "cue"; cue: Cue })[] = [];
  let current: string | null | undefined = undefined;
  for (const c of props.cues) {
    const scene = c.sceneId ?? null;
    if (scene !== current) {
      const s = scene ? sceneOf.get(scene) : undefined;
      rows.push({ kind: "scene", title: s ? sceneTitle(s) : "No scene", key: `s-${c.cueId}` });
      current = scene;
    }
    rows.push({ kind: "cue", cue: c });
  }
  return (
    <div className="pb-table" role="table" aria-label="Cues">
      <div className="pb-row pb-th" role="row">
        <span role="columnheader">Cue</span>
        <span role="columnheader">Page</span>
        <span role="columnheader">Standby / GO line</span>
        <span role="columnheader">What happens</span>
        <span role="columnheader">Notes</span>
        {props.canEdit && <span role="columnheader" className="pb-noprint" />}
      </div>
      {rows.map((r) =>
        r.kind === "scene" ? (
          <div key={r.key} className="pb-scene" role="row">
            <span role="cell">{r.title}</span>
          </div>
        ) : (
          <div key={r.cue.cueId} className="pb-row" role="row">
            <span role="cell" className="pb-cue">
              <DeptTag dept={r.cue.dept} /> <b>{r.cue.number}</b>
            </span>
            <span role="cell" className="pb-page">
              {r.cue.page ? `p. ${r.cue.page}` : ""}
            </span>
            <span role="cell" className="pb-line">
              {r.cue.line}
            </span>
            <span role="cell">{r.cue.action}</span>
            <span role="cell" className="pb-note">
              {r.cue.note}
            </span>
            {props.canEdit && (
              <span role="cell" className="pb-tools pb-noprint">
                <button type="button" onClick={() => props.onMove(r.cue, "up")} aria-label="Move up" title="Move up">
                  <Icon name="up" size={16} />
                </button>
                <button type="button" onClick={() => props.onMove(r.cue, "down")} aria-label="Move down" title="Move down">
                  <Icon name="down" size={16} />
                </button>
                <button type="button" onClick={() => props.onAddAfter(r.cue)} aria-label="Add a cue after this" title="Add after">
                  <Icon name="plus" size={16} />
                </button>
                <button type="button" onClick={() => props.onEdit(r.cue)} aria-label={`Edit ${deptLabel(r.cue.dept)} ${r.cue.number}`} title="Edit">
                  <Icon name="edit" size={16} />
                </button>
              </span>
            )}
          </div>
        ),
      )}
    </div>
  );
}

function CueDialog(props: {
  showId: string;
  scenes: PromptBookScene[];
  cue?: Cue;
  after?: Cue;
  onClose: () => void;
  onSaved: (message: string, keepOpen: boolean) => Promise<void>;
}) {
  const c = props.cue;
  const base = c ?? props.after;
  const [dept, setDept] = useState<CueDept>(c?.dept ?? props.after?.dept ?? "lx");
  const [number, setNumber] = useState(c?.number ?? "");
  const [page, setPage] = useState(base?.page ?? "");
  const [sceneId, setSceneId] = useState(base?.sceneId ?? "");
  // Left alone on a new cue, the server takes the scene of the cue it lands after.
  const [sceneTouched, setSceneTouched] = useState(Boolean(base));
  const [line, setLine] = useState(c?.line ?? "");
  const [action, setAction] = useState(c?.action ?? "");
  const [note, setNote] = useState(c?.note ?? "");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [lastAdded, setLastAdded] = useState<string>();
  const [afterId, setAfterId] = useState(props.after?.cueId);

  const save = async (another: boolean) => {
    if (!number.trim()) return setError("Give the cue a number, like 47 or F.");
    setBusy(true);
    setError(undefined);
    const fields = {
      dept,
      number: number.trim(),
      page: page.trim() || null,
      sceneId: sceneId || null,
      line: line.trim() || null,
      action: action.trim() || null,
      note: note.trim() || null,
    };
    try {
      if (c) {
        await promptBookApi.update(props.showId, c.cueId, fields);
        await props.onSaved("Cue saved", false);
      } else {
        const { sceneId: chosen, ...rest } = fields;
        const body = sceneTouched || chosen ? { ...rest, sceneId: chosen } : rest;
        const added = await promptBookApi.create(props.showId, { ...body, afterCueId: afterId ?? null });
        setSceneId(added.sceneId ?? "");
        setSceneTouched(true);
        const name = `${deptLabel(dept)} ${added.number}`;
        await props.onSaved(`Added ${name}`, another);
        if (another) {
          // Next cue on the same line (a light and a sound called together) is the common case.
          setLastAdded(name);
          setAfterId(added.cueId);
          setNumber("");
          setAction("");
          setNote("");
          setBusy(false);
        }
      }
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!c) return;
    setBusy(true);
    try {
      await promptBookApi.remove(props.showId, c.cueId);
      await props.onSaved("Cue removed", false);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <Dialog title={c ? "Edit cue" : "Add a cue"} onClose={props.onClose}>
      {lastAdded && <p className="small muted">Added {lastAdded}. Next one on the same line:</p>}
      <div className="form-grid pb-form">
        <label className="field">
          Department
          <select value={dept} onChange={(e) => setDept(e.target.value as CueDept)}>
            {DEPTS.map((d) => (
              <option key={d.id} value={d.id}>
                {d.label} · {d.name}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Cue
          <input value={number} maxLength={12} onChange={(e) => setNumber(e.target.value)} placeholder="47" autoFocus />
        </label>
        <label className="field">
          Page
          <input value={page} maxLength={8} onChange={(e) => setPage(e.target.value)} placeholder="38" />
        </label>
        <label className="field">
          Scene
          <select value={sceneId} onChange={(e) => {
              setSceneId(e.target.value);
              setSceneTouched(true);
            }}
          >
            <option value="">{sceneTouched ? "None" : "Same as the cue before"}</option>
            {props.scenes.map((s) => (
              <option key={s.sceneId} value={s.sceneId}>
                {s.number} {s.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label className="field">
        Standby / GO line <span className="hint">The words or moment you call it on</span>
        <input value={line} maxLength={300} onChange={(e) => setLine(e.target.value)} placeholder="“…couched in flowers.” or On Titania's exit" />
      </label>
      <label className="field">
        What happens
        <input value={action} maxLength={300} onChange={(e) => setAction(e.target.value)} placeholder="Fade to night, 8 count" />
      </label>
      <label className="field">
        Note <span className="hint">Optional, like who runs it</span>
        <input value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} />
      </label>
      <FormError error={error} />
      <div className="dialog-actions">
        {c &&
          (confirmDelete ? (
            <button type="button" className="btn btn-danger" disabled={busy} onClick={() => void remove()}>
              Remove this cue
            </button>
          ) : (
            <button type="button" className="btn" onClick={() => setConfirmDelete(true)}>
              <Icon name="trash" size={16} /> Remove
            </button>
          ))}
        <span style={{ flex: 1 }} />
        <button type="button" className="btn" onClick={props.onClose}>
          {lastAdded ? "Done" : "Cancel"}
        </button>
        {!c && (
          <button type="button" className="btn" disabled={busy} onClick={() => void save(true)}>
            Add and another
          </button>
        )}
        <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void save(false)}>
          {c ? "Save" : "Add cue"}
        </button>
      </div>
    </Dialog>
  );
}

function ImportDialog(props: { showId: string; hasCues: boolean; onClose: () => void; onDone: (message: string) => Promise<void> }) {
  const [csv, setCsv] = useState("");
  const [replace, setReplace] = useState(false);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  const pick = async (file: File | undefined) => {
    if (file) setCsv(await file.text());
  };

  const run = async () => {
    if (!csv.trim()) return setError("Choose a CSV file or paste the rows.");
    setBusy(true);
    setError(undefined);
    try {
      const r = await promptBookApi.importCsv(props.showId, csv, replace);
      const skipped = r.skipped?.length ? ` Skipped ${r.skipped.length}: ${r.skipped.slice(0, 3).join("; ")}` : "";
      await props.onDone(`Imported ${r.added} cue${r.added === 1 ? "" : "s"}.${skipped}`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <Dialog title="Import cues" onClose={props.onClose} wide>
      <p className="small muted">
        A CSV from a spreadsheet with columns Dept, Cue, Page, Line, Action and Note (a header row with those names, or the
        columns in that order). Rows come in in order, after the cues you have.
      </p>
      <label className="field">
        CSV file
        <input type="file" accept=".csv,text/csv,text/plain" onChange={(e) => void pick(e.target.files?.[0])} />
      </label>
      <label className="field">
        Or paste the rows
        <textarea value={csv} rows={8} onChange={(e) => setCsv(e.target.value)} placeholder={"Dept,Cue,Page,Line,Action\nLX,47,38,couched in flowers,Fade to night"} />
      </label>
      {props.hasCues && (
        <label className="row small">
          <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} /> Replace every cue that's there now
        </label>
      )}
      <FormError error={error} />
      <div className="dialog-actions">
        <button type="button" className="btn" onClick={props.onClose}>
          Cancel
        </button>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void run()}>
          Import
        </button>
      </div>
    </Dialog>
  );
}
