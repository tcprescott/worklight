import { useState } from "react";
import { longDate, todayIso } from "../../lib/dates";
import { firstName } from "../../lib/people";
import { FormError, ErrorView, Icon, Loading, useToast } from "../../ui";
import { useAsync } from "../../useAsync";
import { notebookApi, type Notebook as NotebookData, type NotebookEntry, type PersonalNoteKind } from "./api";
import "./notebook.css";

/**
 * A person's notes for a show, by rehearsal: the line notes stage management released to them and the
 * notes they keep for themselves. Works the same whether or not stage management ever sends any.
 */
export function Notebook(props: { showId: string }) {
  const { data, error, reload } = useAsync<NotebookData>(() => notebookApi.notebook(props.showId), [props.showId]);
  const [adding, setAdding] = useState(false);
  const [toast, showToast] = useToast();
  if (error && !data) return <ErrorView message={error} onRetry={() => void reload()} />;
  if (!data) return <Loading />;

  const remove = async (e: NotebookEntry) => {
    try {
      await notebookApi.remove(props.showId, e.noteId);
      showToast("Note removed");
      await reload();
    } catch (err) {
      showToast((err as Error).message);
    }
  };

  return (
    <div className="actor-section nb">
      {data.canWrite &&
        (adding ? (
          <NoteForm
            showId={props.showId}
            scenes={data.scenes}
            onCancel={() => setAdding(false)}
            onSaved={async () => {
              setAdding(false);
              showToast("Saved to your notes");
              await reload();
            }}
          />
        ) : (
          <button type="button" className="btn btn-primary nb-add" onClick={() => setAdding(true)}>
            <Icon name="plus" /> My note
          </button>
        ))}
      {data.days.length === 0 ? (
        <div className="actor-empty">
          <strong>No notes yet</strong>
          Keep your own notes here: a line you keep missing, or anything from rehearsal you want to remember. Line notes from stage management show
          up here too, and only you can see them.
        </div>
      ) : (
        data.days.map((d) => (
          <section key={d.date} className="nb-day" aria-label={longDate(d.date)}>
            <div className="nb-day-head">
              <strong>{longDate(d.date)}</strong>
              {d.titles.length > 0 && <span className="small muted">{d.titles.join(", ")}</span>}
            </div>
            {d.entries.map((e) => (
              <Entry key={e.noteId} entry={e} onRemove={data.canWrite && e.source === "mine" ? () => void remove(e) : undefined} />
            ))}
          </section>
        ))
      )}
      <p className="small muted">Your own notes are private. Stage management's notes are just for you and them.</p>
      {toast}
    </div>
  );
}

function Entry(props: { entry: NotebookEntry; onRemove?: () => void }) {
  const e = props.entry;
  const both = e.scriptText && e.saidText;
  return (
    <div className="nb-entry">
      <div className="nb-pg cond">{e.page ?? "—"}</div>
      <div className="nb-body">
        <div className="nb-top">
          <span className={e.source === "mine" ? "nb-src nb-src-mine" : "nb-src"}>{e.source === "mine" ? "Mine" : e.fromName ? `From ${firstName(e.fromName)}` : "Stage management"}</span>
          <span className="nb-kind">{e.kindLabel}</span>
          {e.isNew && <span className="ln-tag ln-tag-new">New</span>}
          {e.updatedAfterRelease && <span className="ln-tag ln-tag-new">Updated</span>}
          {e.sceneLabel && <span className="small muted">{e.sceneLabel}</span>}
        </div>
        {both ? (
          <div className="nb-said">
            <div>
              <span className="caps small muted">Script</span> "{e.scriptText}"
            </div>
            <div>
              <span className="caps small muted">{e.source === "mine" ? "I say" : "You said"}</span> "{e.saidText}"
            </div>
          </div>
        ) : (
          (e.scriptText || e.saidText) && <div className="nb-said">"{e.scriptText ?? e.saidText}"</div>
        )}
        {e.comment && <div className="nb-comment">{e.comment}</div>}
      </div>
      {props.onRemove && (
        <button type="button" className="btn-icon" aria-label="Remove note" onClick={props.onRemove}>
          <Icon name="x" size={16} />
        </button>
      )}
    </div>
  );
}

function NoteForm(props: { showId: string; scenes: NotebookData["scenes"]; onCancel: () => void; onSaved: () => Promise<void> }) {
  const [date, setDate] = useState(todayIso());
  const [kind, setKind] = useState<PersonalNoteKind>("line");
  const [page, setPage] = useState("");
  const [sceneId, setSceneId] = useState("");
  const [script, setScript] = useState("");
  const [said, setSaid] = useState("");
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const line = kind === "line";

  const save = async () => {
    setBusy(true);
    setError(undefined);
    try {
      await notebookApi.add(props.showId, {
        date,
        kind,
        page: page.trim() || null,
        sceneId: sceneId || null,
        scriptText: line ? script.trim() || null : null,
        saidText: line ? said.trim() || null : null,
        comment: comment.trim() || null,
      });
      await props.onSaved();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <form
      className="nb-form"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <div className="segmented segmented-block" role="group" aria-label="Kind of note">
        <button type="button" aria-pressed={line} onClick={() => setKind("line")}>
          A line
        </button>
        <button type="button" aria-pressed={!line} onClick={() => setKind("rehearsal")}>
          Rehearsal note
        </button>
      </div>
      <div className="nb-form-row">
        <label className="field">
          Rehearsal
          <input id="nb-date" type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
        </label>
        <label className="field nb-page">
          Page
          <input id="nb-page" value={page} onChange={(e) => setPage(e.target.value)} maxLength={10} />
        </label>
      </div>
      {props.scenes.length > 0 && (
        <label className="field">
          Scene
          <select id="nb-scene" value={sceneId} onChange={(e) => setSceneId(e.target.value)}>
            <option value="">Any scene</option>
            {props.scenes.map((s) => (
              <option key={s.sceneId} value={s.sceneId}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
      )}
      {line && (
        <>
          <label className="field">
            The line
            <textarea id="nb-script" value={script} onChange={(e) => setScript(e.target.value)} rows={2} maxLength={1000} placeholder="Do not say so, Lysander; say not so." />
          </label>
          <label className="field">
            What I keep saying instead (optional)
            <input id="nb-said" value={said} onChange={(e) => setSaid(e.target.value)} maxLength={1000} />
          </label>
        </>
      )}
      <label className="field">
        {line ? "Note (optional)" : "Note"}
        <textarea id="nb-comment" value={comment} onChange={(e) => setComment(e.target.value)} rows={2} maxLength={1000} placeholder={line ? "Keep missing the second half" : "Bring knee pads Thursday"} />
      </label>
      <FormError error={error} />
      <div className="nb-form-row">
        <button type="submit" className="btn btn-primary" disabled={busy || !(script.trim() || said.trim() || comment.trim())}>
          Save
        </button>
        <button type="button" className="btn btn-outline" onClick={props.onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
