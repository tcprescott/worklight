import { useEffect, useMemo, useRef, useState } from "react";
import type { ShowPageProps } from "../../App";
import { shrinkPhoto } from "../../lib/photos";
import { Link } from "../../router";
import { AccountMenu, ActorShell, StaffShell } from "../../shell";
import { Dialog, ErrorView, FormError, Icon, Loading, Sheet, useToast } from "../../ui";
import { useAsync } from "../../useAsync";
import {
  blockingApi,
  type BeatView,
  type BlockingHome,
  type MyBlockingNote,
  type SceneBlocking,
  type SceneSummary,
  type StageCharacter,
  type StageMark,
  type Suggestion,
} from "./api";
import { autoArrows, charColor, Stage, type StagePicture } from "./Stage";
import "./blocking.css";

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
const pages = (s: SceneSummary) =>
  s.firstPage ? (s.firstPage === s.lastPage ? `p. ${s.firstPage}` : `pp. ${s.firstPage}–${s.lastPage}`) : null;
const MAX_PHOTOS = 6;
/** How long a scene is on screen before its changes count as seen. */
const SEEN_MS = 2000;

/** /shows/:id/blocking and /shows/:id/blocking/:sceneId. Staff write it; everyone in the show reads it. */
export function BlockingPage(props: ShowPageProps) {
  const staff = props.view.role === "staff";
  const showId = props.view.show.showId;
  const body = props.sub ? <SceneView {...props} sceneId={props.sub} /> : <SceneList {...props} />;
  if (staff) {
    return (
      <StaffShell view={props.view} current="blocking">
        <main className="page bk-page">{body}</main>
      </StaffShell>
    );
  }
  return (
    <ActorShell showId={showId} current="show" archived={props.view.show.status === "archived"}>
      <div className="bk-actor">{body}</div>
    </ActorShell>
  );
}

function Head(props: ShowPageProps & { title: string; back?: boolean; children?: React.ReactNode }) {
  const show = props.view.show;
  const staff = props.view.role === "staff";
  return (
    <header className={staff ? "bk-head" : "actor-head bk-head"}>
      {!staff && (
        <div className="actor-topline">
          <span className="kicker">{show.name}</span>
          <AccountMenu showId={show.showId} isStaff={false} />
        </div>
      )}
      {props.back && (
        <Link to={`/shows/${show.showId}/blocking`} className="bk-back small">
          <Icon name="left" size={14} /> All scenes
        </Link>
      )}
      <span className="kicker">Blocking</span>
      <h1 className={staff ? "title-md" : undefined}>{props.title}</h1>
      {props.children}
    </header>
  );
}

// ---- Scenes ---------------------------------------------------------------------------------------

function SceneList(props: ShowPageProps) {
  const showId = props.view.show.showId;
  const { data: home, error, reload } = useAsync<BlockingHome>(() => blockingApi.home(showId), [showId]);
  const staff = props.view.role === "staff";
  const inAny = Boolean(home?.scenes.some((s) => s.inScene));
  const [mineOnly, setMineOnly] = useState(true);

  if (error && !home) return <ErrorView message={error} onRetry={() => void reload()} />;
  if (!home) return <Loading />;
  const scenes = !staff && inAny && mineOnly ? home.scenes.filter((s) => s.inScene) : home.scenes;
  return (
    <>
      <Head {...props} title={staff ? "Blocking" : "Blocking"}>
        <p className="muted small bk-lede">
          {staff
            ? "Write each scene's blocking as beats, with a stage picture. The whole company can read it, and actors see what changed since they last looked."
            : "Where everyone moves, scene by scene. Your dot has a ring around it. Add your own notes; only you see them."}
        </p>
        {staff && home.suggestionCount > 0 && <span className="bk-tag bk-tag-plum">{plural(home.suggestionCount, "suggestion")} from the cast</span>}
      </Head>
      {!staff && inAny && (
        <div className="segmented bk-filter" role="group" aria-label="Which scenes">
          <button type="button" aria-pressed={mineOnly} onClick={() => setMineOnly(true)}>
            Scenes I'm in
          </button>
          <button type="button" aria-pressed={!mineOnly} onClick={() => setMineOnly(false)}>
            All scenes
          </button>
        </div>
      )}
      {home.scenes.length === 0 ? (
        <div className="empty">
          <strong>No scenes yet</strong>
          <span>{staff ? "Add acts and scenes in the Breakdown first; blocking goes scene by scene." : "Blocking shows up here once the scenes are set."}</span>
        </div>
      ) : (
        <nav className="bk-scenes" aria-label="Scenes">
          {scenes.map((s) => (
            <Link key={s.sceneId} to={`/shows/${showId}/blocking/${s.sceneId}`} className="bk-scene">
              <span className="bk-scene-num cond">{s.number}</span>
              <span className="bk-scene-main">
                <strong>{s.name}</strong>
                <span className="small muted">
                  {s.beatCount ? [plural(s.beatCount, "beat"), pages(s)].filter(Boolean).join(" · ") : "No blocking yet"}
                  {s.myNoteCount ? ` · ${plural(s.myNoteCount, "note")} of yours` : ""}
                </span>
              </span>
              <span className="bk-scene-tags">
                {s.changedCount > 0 && <span className="bk-tag bk-tag-warn">{s.changedCount} changed</span>}
                {staff && s.suggestionCount > 0 && <span className="bk-tag bk-tag-plum">{plural(s.suggestionCount, "suggestion")}</span>}
              </span>
              <Icon name="right" size={16} />
            </Link>
          ))}
        </nav>
      )}
    </>
  );
}

// ---- One scene ------------------------------------------------------------------------------------

function SceneView(props: ShowPageProps & { sceneId: string }) {
  const showId = props.view.show.showId;
  const { data, error, reload, setData } = useAsync<SceneBlocking>(() => blockingApi.scene(showId, props.sceneId), [showId, props.sceneId]);
  const [editing, setEditing] = useState<{ beat?: BeatView; index: number }>();
  const [zoom, setZoom] = useState<BeatView>();
  const [noting, setNoting] = useState<string | null>();
  const [toast, showToast] = useToast();
  const staff = props.view.role === "staff";

  // Once it's been on screen a moment, the changes count as seen (the flags stay up until the next visit).
  const loaded = Boolean(data);
  useEffect(() => {
    if (!loaded) return;
    const t = window.setTimeout(() => void blockingApi.markSeen(showId, props.sceneId).catch(() => undefined), SEEN_MS);
    return () => window.clearTimeout(t);
  }, [loaded, showId, props.sceneId]);

  const inScene = useMemo(() => data?.characters.filter((c) => c.inScene) ?? [], [data]);
  if (error && !data) return <ErrorView message={error} onRetry={() => void reload()} />;
  if (!data) return <Loading />;
  const { scene, beats } = data;
  const sceneNotes = data.myNotes.filter((n) => !n.beatId || !beats.some((b) => b.beatId === n.beatId));
  const changed = beats.filter((b) => b.isChanged || b.isNew).length;
  // Re-fetching after the scene counts as seen would drop the "changed" flags, so keep them on screen.
  const refresh = async () => {
    const flags = new Map(beats.map((b) => [b.beatId, { isNew: b.isNew, isChanged: b.isChanged }]));
    const fresh = await blockingApi.scene(showId, props.sceneId);
    setData({ ...fresh, beats: fresh.beats.map((b) => ({ ...b, ...(flags.get(b.beatId) ?? {}) })) });
  };

  return (
    <>
      <Head {...props} title={`${scene.number} ${scene.name}`} back>
        <span className="small muted">
          {beats.length ? [plural(beats.length, "beat"), pages(scene)].filter(Boolean).join(" · ") : "No blocking yet"}
          {changed ? ` · ${changed} changed since you last looked` : ""}
        </span>
        {inScene.length > 0 && <Legend characters={inScene} />}
      </Head>

      {staff && data.suggestions.length > 0 && (
        <section className="bk-suggestions" aria-label="Suggestions from the cast">
          <div className="bk-sec">Suggestions from the cast</div>
          {data.suggestions.map((s) => (
            <SuggestionRow key={s.noteId} showId={showId} suggestion={s} onDone={refresh} showToast={showToast} />
          ))}
        </section>
      )}

      <section className="bk-beats" aria-label="Beats">
        {beats.length === 0 && (
          <div className="bk-empty">
            {staff ? "No beats yet. Add the first one: where it happens, the blocking, and where everyone stands." : "The director hasn't written blocking for this scene yet. You can keep your own notes below."}
          </div>
        )}
        {beats.map((b, i) => (
          <BeatCard
            key={b.beatId}
            beat={b}
            index={i}
            data={data}
            showId={showId}
            onZoom={() => setZoom(b)}
            onEdit={data.canEdit ? () => setEditing({ beat: b, index: i }) : undefined}
            noting={noting === b.beatId}
            onNote={data.canNote && !staff ? () => setNoting(b.beatId) : undefined}
            onNoteDone={async () => (setNoting(undefined), await refresh())}
            showToast={showToast}
          />
        ))}
        {data.canEdit && (
          <button type="button" className="bk-add" onClick={() => setEditing({ index: beats.length })}>
            <Icon name="plus" size={16} /> Add beat{beats.length ? ` after B${beats.length}` : ""}
          </button>
        )}
      </section>

      {!staff && (
      <section className="bk-mine" aria-label="Your notes on this scene">
        <div className="bk-sec">Your notes on this scene</div>
        {sceneNotes.map((n) => (
          <MyNote key={n.noteId} showId={showId} note={n} canNote={data.canNote} onChanged={refresh} showToast={showToast} />
        ))}
        {data.canNote &&
          (noting === null ? (
            <NoteForm showId={showId} sceneId={props.sceneId} onDone={async () => (setNoting(undefined), await refresh())} onCancel={() => setNoting(undefined)} />
          ) : (
            <button type="button" className="bk-add" onClick={() => setNoting(null)}>
              <Icon name="plus" size={16} /> My note
            </button>
          ))}
        <p className="small muted bk-foot">Your notes are private. Send one to stage management to suggest it for the blocking.</p>
      </section>
      )}

      {editing && (
        <BeatEditor
          showId={showId}
          sceneId={props.sceneId}
          characters={data.characters}
          beat={editing.beat}
          index={editing.index}
          prev={beats[editing.index - 1]}
          last={editing.index === beats.length - 1}
          onClose={() => setEditing(undefined)}
          onSaved={async (message) => {
            setEditing(undefined);
            showToast(message);
            await refresh();
          }}
        />
      )}
      {zoom && (
        <Sheet title={`B${beats.indexOf(zoom) + 1}${zoom.page ? ` · p. ${zoom.page}` : ""}`} onClose={() => setZoom(undefined)}>
          <div className="bk-zoom">
            <Stage picture={zoom} characters={data.characters} big label={`Stage picture for ${zoom.text}`} />
            <div className="bk-text">{zoom.text}</div>
            <Legend characters={data.characters.filter((c) => zoom.marks.some((m) => m.charId === c.charId))} />
          </div>
        </Sheet>
      )}
      {toast}
    </>
  );
}

function Legend(props: { characters: StageCharacter[] }) {
  return (
    <div className="bk-legend">
      {props.characters.map((c) => (
        <span key={c.charId} className={c.mine ? "bk-legend-mine" : undefined}>
          <i style={{ background: charColor(c) }} />
          {c.name}
        </span>
      ))}
    </div>
  );
}

function BeatCard(props: {
  beat: BeatView;
  index: number;
  data: SceneBlocking;
  showId: string;
  onZoom: () => void;
  onEdit?: () => void;
  noting: boolean;
  onNote?: () => void;
  onNoteDone: () => Promise<void>;
  showToast: (m: string) => void;
}) {
  const b = props.beat;
  const notes = props.data.myNotes.filter((n) => n.beatId === b.beatId);
  return (
    <article className={`bk-beat${b.isChanged || b.isNew ? " bk-beat-flag" : ""}`}>
      <div className="bk-pg cond">
        {b.page ?? "—"}
        <small>B{props.index + 1}</small>
      </div>
      <div className="bk-body">
        {(b.isNew || b.isChanged) && (
          <span>
            <span className="bk-tag bk-tag-warn">{b.isNew ? "New" : "Changed"}</span>
          </span>
        )}
        {b.isChanged && b.prevCue && <s className="bk-cue bk-old">"{b.prevCue}"</s>}
        {b.cue && <span className="bk-cue">"{b.cue}"</span>}
        {b.isChanged && b.prevText && <s className="bk-text bk-old">{b.prevText}</s>}
        <span className="bk-text">{b.text}</span>
        {(b.photos ?? []).length > 0 && (
          <div className="bk-photos">
            {(b.photos ?? []).map((p) => (
              <a key={p.photoId} href={p.url} target="_blank" rel="noreferrer">
                <img src={p.url} alt="Rehearsal photo" loading="lazy" />
              </a>
            ))}
          </div>
        )}
        {notes.map((n) => (
          <MyNote key={n.noteId} showId={props.showId} note={n} canNote={props.data.canNote} onChanged={props.onNoteDone} showToast={props.showToast} />
        ))}
        {props.noting && (
          <NoteForm showId={props.showId} sceneId={b.sceneId} beat={b} onDone={props.onNoteDone} onCancel={() => void props.onNoteDone()} />
        )}
        <div className="bk-actions">
          {props.onNote && !props.noting && (
            <button type="button" className="link-btn small" onClick={props.onNote}>
              + My note
            </button>
          )}
          {props.onEdit && (
            <button type="button" className="link-btn small" onClick={props.onEdit}>
              Edit
            </button>
          )}
        </div>
      </div>
      <button type="button" className="bk-thumb" onClick={props.onZoom} aria-label={`Enlarge the stage picture for beat ${props.index + 1}`}>
        <Stage picture={b} characters={props.data.characters} />
      </button>
    </article>
  );
}

// ---- Personal notes -------------------------------------------------------------------------------

function MyNote(props: { showId: string; note: MyBlockingNote; canNote: boolean; onChanged: () => Promise<void>; showToast: (m: string) => void }) {
  const n = props.note;
  const [busy, setBusy] = useState(false);
  const waiting = Boolean(n.sentAt && !n.handledAt);
  const run = async (what: () => Promise<unknown>, done: string) => {
    setBusy(true);
    try {
      await what();
      props.showToast(done);
      await props.onChanged();
    } catch (err) {
      props.showToast((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="bk-note">
      <div className="bk-note-top">
        <span>My note{n.page ? ` · p. ${n.page}` : ""}</span>
        {waiting && <span className="bk-tag bk-tag-plum">Sent to stage management</span>}
        {n.handledAs === "added" && <span className="bk-tag bk-tag-done">Added to the blocking</span>}
        {n.handledAs === "dismissed" && <span className="bk-tag">Set aside</span>}
      </div>
      <div>{n.text}</div>
      {props.canNote && (
        <div className="bk-actions">
          {waiting ? (
            <button type="button" className="link-btn small" disabled={busy} onClick={() => void run(() => blockingApi.unsendMyNote(props.showId, n.noteId), "Taken back")}>
              Take back
            </button>
          ) : (
            !n.handledAt && (
              <button type="button" className="link-btn small" disabled={busy} onClick={() => void run(() => blockingApi.sendMyNote(props.showId, n.noteId), "Sent to stage management")}>
                Send to SM
              </button>
            )
          )}
          {!waiting && (
            <button type="button" className="link-btn small" disabled={busy} onClick={() => void run(() => blockingApi.deleteMyNote(props.showId, n.noteId), "Note removed")}>
              Remove
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function NoteForm(props: { showId: string; sceneId: string; beat?: BeatView; onDone: () => Promise<void>; onCancel: () => void }) {
  const [text, setText] = useState("");
  const [page, setPage] = useState(props.beat?.page ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const save = async () => {
    setBusy(true);
    setError(undefined);
    try {
      await blockingApi.addMyNote(props.showId, { sceneId: props.sceneId, beatId: props.beat?.beatId ?? null, page: page.trim() || null, text: text.trim() });
      await props.onDone();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };
  const id = props.beat?.beatId ?? "scene";
  return (
    <form
      className="bk-note-form"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <label className="field">
        <span className="sr-only">Your note</span>
        <textarea id={`bk-note-${id}`} value={text} onChange={(e) => setText(e.target.value)} rows={2} maxLength={1000} placeholder="Sit on the second count, left hand on the bench" required autoFocus />
      </label>
      <div className="bk-note-row">
        {!props.beat && (
          <label className="field bk-page-field">
            Page
            <input id={`bk-note-page-${id}`} value={page} onChange={(e) => setPage(e.target.value)} maxLength={10} inputMode="text" />
          </label>
        )}
        <button type="submit" className="btn btn-primary btn-sm" disabled={busy || !text.trim()}>
          Save note
        </button>
        <button type="button" className="btn btn-outline btn-sm" onClick={props.onCancel}>
          Cancel
        </button>
      </div>
      <FormError error={error} />
    </form>
  );
}

function SuggestionRow(props: { showId: string; suggestion: Suggestion; onDone: () => Promise<void>; showToast: (m: string) => void }) {
  const s = props.suggestion;
  const [busy, setBusy] = useState(false);
  const act = async (action: "add" | "dismiss") => {
    setBusy(true);
    try {
      await blockingApi.handleSuggestion(props.showId, s.noteId, action);
      props.showToast(action === "add" ? "Added as a beat" : "Set aside");
      await props.onDone();
    } catch (err) {
      props.showToast((err as Error).message);
      setBusy(false);
    }
  };
  return (
    <div className="bk-suggestion">
      <div className="small muted">
        From {s.fromName ?? "a cast member"}
        {s.beatLabel ? ` · on ${s.beatLabel}` : s.page ? ` · p. ${s.page}` : ""}
      </div>
      <div>{s.text}</div>
      <div className="bk-actions">
        <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={() => void act("add")}>
          Add to the blocking
        </button>
        <button type="button" className="btn btn-outline btn-sm" disabled={busy} onClick={() => void act("dismiss")}>
          Set aside
        </button>
      </div>
    </div>
  );
}

// ---- Editing a beat (staff) -----------------------------------------------------------------------

function BeatEditor(props: {
  showId: string;
  sceneId: string;
  characters: StageCharacter[];
  beat?: BeatView;
  index: number;
  prev?: BeatView;
  last: boolean;
  onClose: () => void;
  onSaved: (message: string) => Promise<void>;
}) {
  const { beat, prev } = props;
  const prevMarks: StageMark[] = prev?.marks ?? [];
  const [page, setPage] = useState(beat?.page ?? prev?.page ?? "");
  const [cue, setCue] = useState(beat?.cue ?? "");
  const [text, setText] = useState(beat?.text ?? "");
  // A new beat starts where the last one left everyone, so you only drag who moved.
  const [picture, setPicture] = useState<StagePicture>(() =>
    beat ? { marks: beat.marks, arrows: beat.arrows, pieces: beat.pieces } : { marks: prevMarks, arrows: [], pieces: prev?.pieces ?? [] },
  );
  const [crosses, setCrosses] = useState(true);
  const [photos, setPhotos] = useState(beat?.photos ?? []);
  const [piece, setPiece] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [error, setError] = useState<string>();
  const file = useRef<HTMLInputElement>(null);

  const ordered = [...props.characters].sort((a, b) => Number(b.inScene) - Number(a.inScene) || a.order - b.order);
  const onStage = new Set(picture.marks.map((m) => m.charId));
  const change = (p: StagePicture) => setPicture(crosses ? { ...p, arrows: autoArrows(prevMarks, p.marks) } : p);

  const toggle = (c: StageCharacter) => {
    if (onStage.has(c.charId)) return change({ ...picture, marks: picture.marks.filter((m) => m.charId !== c.charId) });
    // Enter near centre, nudged so new dots don't land on top of each other.
    const n = picture.marks.length;
    change({ ...picture, marks: [...picture.marks, { charId: c.charId, x: 40 + ((n * 9) % 30), y: 45 + ((n * 7) % 20) }] });
  };
  const addPiece = () => {
    const label = piece.trim();
    if (!label) return;
    setPicture({ ...picture, pieces: [...picture.pieces, { label: label.slice(0, 30), x: 40, y: 30, w: 20, h: 14 }] });
    setPiece("");
  };
  const addPhoto = async (f: File) => {
    setUploading(true);
    setError(undefined);
    try {
      const made = await blockingApi.uploadPhoto(props.showId, await shrinkPhoto(f));
      setPhotos((ps) => [...ps, made]);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setUploading(false);
    }
  };

  const save = async () => {
    setBusy(true);
    setError(undefined);
    const fields = {
      page: page.trim() || null,
      cue: cue.trim() || null,
      text: text.trim(),
      marks: picture.marks,
      arrows: picture.arrows,
      pieces: picture.pieces,
      photoIds: photos.map((p) => p.photoId),
    };
    try {
      if (beat) await blockingApi.updateBeat(props.showId, beat.beatId, fields);
      else await blockingApi.createBeat(props.showId, props.sceneId, { ...fields, afterBeatId: prev?.beatId ?? null });
      await props.onSaved(beat ? "Beat saved" : "Beat added");
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };
  const run = async (what: () => Promise<unknown>, message: string) => {
    setBusy(true);
    try {
      await what();
      await props.onSaved(message);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <Dialog title={beat ? `Beat ${props.index + 1}` : `New beat ${props.index + 1}`} onClose={props.onClose} wide>
      <form
        className="bk-editor"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <div className="bk-editor-where">
          <label className="field">
            Page
            <input id="bk-page" value={page} onChange={(e) => setPage(e.target.value)} maxLength={10} placeholder="31" />
          </label>
          <label className="field">
            Cue line
            <input id="bk-cue" value={cue} onChange={(e) => setCue(e.target.value)} maxLength={300} placeholder="Lie further off, in human modesty" />
          </label>
        </div>
        <label className="field">
          Blocking
          <textarea id="bk-text" className="bk-mono" value={text} onChange={(e) => setText(e.target.value)} rows={2} maxLength={1000} placeholder="HER X SL to bank, sits. LYS X SR, lies" required />
          <span className="small muted">Shorthand works: X cross, ENT enter, EX exit, DSL, USC and so on.</span>
        </label>

        <div className="bk-editor-stage">
          <Stage picture={picture} characters={props.characters} big onChange={change} label="Stage picture. Drag the dots to place everyone." />
          <span className="small muted">Drag dots and set pieces. {prev ? "Dots start where the last beat left them." : ""}</span>
        </div>
        <div className="bk-palette" role="group" aria-label="Who's on stage">
          {ordered.map((c) => (
            <button key={c.charId} type="button" className="bk-chip" aria-pressed={onStage.has(c.charId)} onClick={() => toggle(c)}>
              <i style={{ background: charColor(c) }} />
              {c.name}
            </button>
          ))}
        </div>
        <label className="check-row small">
          <input
            id="bk-crosses"
            type="checkbox"
            checked={crosses}
            onChange={(e) => {
              setCrosses(e.target.checked);
              setPicture({ ...picture, arrows: e.target.checked ? autoArrows(prevMarks, picture.marks) : [] });
            }}
          />
          Draw arrows for crosses from the last beat
        </label>

        <div className="bk-pieces">
          {picture.pieces.map((p, i) => (
            <span key={i} className="bk-chip bk-chip-piece">
              {p.label}
              <button type="button" aria-label={`Remove ${p.label}`} onClick={() => setPicture({ ...picture, pieces: picture.pieces.filter((_, j) => j !== i) })}>
                <Icon name="x" size={12} />
              </button>
            </span>
          ))}
          <input id="bk-piece" className="input input-sm" value={piece} onChange={(e) => setPiece(e.target.value)} placeholder="Set piece, e.g. bench" maxLength={30} onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addPiece())} />
          <button type="button" className="btn btn-outline btn-sm" onClick={addPiece} disabled={!piece.trim()}>
            Add
          </button>
        </div>

        <div className="bk-photos bk-photos-edit">
          {photos.map((p) => (
            <span key={p.photoId} className="bk-photo">
              <img src={p.url} alt="Rehearsal photo" />
              <button type="button" aria-label="Remove photo" onClick={() => setPhotos(photos.filter((x) => x.photoId !== p.photoId))}>
                <Icon name="x" size={12} />
              </button>
            </span>
          ))}
          {photos.length < MAX_PHOTOS && (
            <button type="button" className="btn btn-outline btn-sm" onClick={() => file.current?.click()} disabled={uploading}>
              <Icon name="camera" size={16} /> {uploading ? "Adding…" : "Photo"}
            </button>
          )}
          <input
            ref={file}
            id="bk-photo-file"
            type="file"
            accept="image/*"
            hidden
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f) void addPhoto(f);
            }}
          />
        </div>

        <FormError error={error} />
        <div className="dialog-actions bk-editor-actions">
          {beat && (
            <span className="bk-editor-more">
              <button type="button" className="btn btn-outline btn-sm" disabled={busy || props.index === 0} onClick={() => void run(() => blockingApi.moveBeat(props.showId, beat.beatId, "up"), "Moved up")} aria-label="Move up">
                <Icon name="up" size={16} />
              </button>
              <button type="button" className="btn btn-outline btn-sm" disabled={busy || props.last} onClick={() => void run(() => blockingApi.moveBeat(props.showId, beat.beatId, "down"), "Moved down")} aria-label="Move down">
                <Icon name="down" size={16} />
              </button>
              {confirmDelete ? (
                <button type="button" className="btn btn-danger btn-sm" disabled={busy} onClick={() => void run(() => blockingApi.deleteBeat(props.showId, beat.beatId), "Beat deleted")}>
                  Delete this beat
                </button>
              ) : (
                <button type="button" className="btn btn-outline btn-sm" onClick={() => setConfirmDelete(true)}>
                  <Icon name="trash" size={16} /> Delete
                </button>
              )}
            </span>
          )}
          <button type="button" className="btn btn-outline" onClick={props.onClose}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy || !text.trim()}>
            {beat ? "Save beat" : "Add beat"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

// ---- Cards elsewhere ------------------------------------------------------------------------------

/** On the actor's show page: a way into the blocking, with what changed. */
export function BlockingCard(props: { showId: string }) {
  const { data } = useAsync<BlockingHome | undefined>(() => blockingApi.home(props.showId).catch(() => undefined), [props.showId]);
  if (!data || !data.scenes.some((s) => s.beatCount > 0)) return null;
  const changed = data.scenes.filter((s) => s.changedCount > 0);
  const mine = data.scenes.filter((s) => s.inScene && s.beatCount > 0);
  return (
    <>
      <div className="actor-section-head">
        <h2>Blocking</h2>
        {changed.length > 0 && <span className="actor-unread-count">{changed.length}</span>}
      </div>
      <div className="actor-section">
        <Link to={changed.length === 1 ? `/shows/${props.showId}/blocking/${changed[0]!.sceneId}` : `/shows/${props.showId}/blocking`} className="actor-todo">
          <span className="actor-todo-text">
            <strong>{changed.length ? `Blocking changed in ${changed.map((s) => s.number).join(", ")}` : "Your blocking"}</strong>
            <span>{mine.length ? `${plural(mine.length, "scene")} you're in have blocking.` : "See where everyone moves, scene by scene."}</span>
          </span>
          <Icon name="right" />
        </Link>
      </div>
    </>
  );
}
