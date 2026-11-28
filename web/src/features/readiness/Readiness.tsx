import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ShowPageProps } from "../../App";
import { daysBetween, shortDate, time12, todayIso } from "../../lib/dates";
import { firstName } from "../../lib/people";
import { ActorShell, StaffShell } from "../../shell";
import { Dialog, ErrorView, FormError, Icon, Loading, useToast } from "../../ui";
import {
  OFF_BOOK,
  readinessApi,
  type BoardScene,
  type CallGoals,
  type DeadlineState,
  type GoalView,
  type MarkState,
  type MilestoneView,
  type ReadinessBoard,
  type ReadinessItem,
} from "./api";
import "./readiness.css";

type Tab = "board" | "goals";

/** The readiness board: scenes down the side, checklist items across, milestones above; and each call's goals. */
export function ReadinessPage(props: ShowPageProps) {
  const showId = props.view.show.showId;
  const staff = props.view.role === "staff";
  const [board, setBoard] = useState<ReadinessBoard>();
  const [error, setError] = useState<string>();
  const [tab, setTab] = useState<Tab>(props.sub === "goals" ? "goals" : "board");

  const load = useCallback(async () => {
    try {
      setBoard(await readinessApi.board(showId));
      setError(undefined);
    } catch (err) {
      setError((err as Error).message);
    }
  }, [showId]);
  useEffect(() => void load(), [load]);

  let body;
  if (error && !board) body = <ErrorView message={error} onRetry={() => void load()} />;
  else if (!board) body = <Loading />;
  else
    body = (
      <main className="page rd-page">
        <Header {...props} board={board} />
        <div className="segmented segmented-light rd-tabs" role="group" aria-label="View">
          <button type="button" aria-pressed={tab === "board"} onClick={() => setTab("board")}>
            Board
          </button>
          <button type="button" aria-pressed={tab === "goals"} onClick={() => setTab("goals")}>
            Rehearsal goals
          </button>
        </div>
        {tab === "board" ? (
          <Board {...props} board={board} setBoard={setBoard} reload={load} />
        ) : (
          <Goals {...props} board={board} reload={load} />
        )}
      </main>
    );

  if (staff) {
    return (
      <StaffShell view={props.view} current="readiness">
        {body}
      </StaffShell>
    );
  }
  return (
    <ActorShell showId={showId} current="show" archived={props.view.show.status === "archived"}>
      {body}
    </ActorShell>
  );
}

function Header(props: ShowPageProps & { board: ReadinessBoard }) {
  const opening = props.board.openingDate;
  const days = opening ? daysBetween(todayIso(), opening) : undefined;
  let countdown = "";
  if (opening && days !== undefined && days >= 0) {
    countdown = ` · ${days >= 14 ? `${Math.round(days / 7)} weeks` : days === 1 ? "1 day" : `${days} days`} to go`;
  }
  return (
    <div className="rd-head">
      <span className="kicker">Readiness</span>
      <h1 className="title-md">{props.view.show.name}</h1>
      {opening && (
        <p className="muted cond rd-countdown">
          Opens {shortDate(opening)}
          {countdown}
        </p>
      )}
    </div>
  );
}

// ---- The board ------------------------------------------------------------------------------------

function Pill(props: { date: string; state: DeadlineState }) {
  return (
    <span className={`rd-pill rd-pill-${props.state}`}>
      {props.state === "done" ? "✓ " : ""}
      {shortDate(props.date)}
    </span>
  );
}

function nextState(scene: BoardScene, itemId: string): MarkState {
  if ((scene.done ?? []).includes(itemId)) return "not_needed";
  if ((scene.notNeeded ?? []).includes(itemId)) return "todo";
  return "done";
}

function Board(
  props: ShowPageProps & { board: ReadinessBoard; setBoard: (b: ReadinessBoard) => void; reload: () => Promise<void> },
) {
  const { board } = props;
  const showId = props.view.show.showId;
  const edit = board.canEdit;
  const [toast, showToast] = useToast();
  const [milestone, setMilestone] = useState<MilestoneView | "new">();
  const [settings, setSettings] = useState(false);

  const mark = async (scene: BoardScene, item: ReadinessItem) => {
    const state = nextState(scene, item.itemId);
    const done = (scene.done ?? []).filter((i) => i !== item.itemId);
    const notNeeded = (scene.notNeeded ?? []).filter((i) => i !== item.itemId);
    if (state === "done") done.push(item.itemId);
    if (state === "not_needed") notNeeded.push(item.itemId);
    const swap = (s: BoardScene) => props.setBoard({ ...board, scenes: board.scenes.map((x) => (x.sceneId === s.sceneId ? s : x)) });
    swap({ ...scene, done, notNeeded });
    try {
      await readinessApi.mark(showId, scene.sceneId, item.itemId, state);
      await props.reload();
    } catch (err) {
      swap(scene);
      showToast(`Couldn't save that: ${(err as Error).message}`);
    }
  };

  const mine = board.myOffBook ?? [];
  const byAct = board.acts.map((a) => ({ act: a, scenes: board.scenes.filter((s) => s.actId === a.actId) }));

  return (
    <>
      {mine.length > 0 && (
        <section className="rd-mine" aria-label="Your off-book dates">
          {mine.map((m, i) => (
            <div key={m.date} className="rd-mile">
              <span>
                <strong>{i === 0 ? "You're off-book for " : "Then "}</strong>
                {m.labels.map((l) => l.split(" ")[0]).join(", ")}
              </span>
              <Pill date={m.date} state={m.state} />
            </div>
          ))}
        </section>
      )}

      <section className="rd-card" aria-label="Milestones">
        {board.milestones.length === 0 && !board.showOffBookDate ? (
          <p className="muted small rd-empty">
            No milestones yet.{edit ? " Add one like “Act 1 off-book” to give scenes their off-book dates." : ""}
          </p>
        ) : (
          <div className="rd-miles">
            {board.milestones.map((m) => {
              const scenes = m.coveredSceneIds ?? [];
              const label = coverLabel(board, m);
              const body = (
                <>
                  <span className="rd-mile-text">
                    <strong>{m.title}</strong>
                    {label && <span className="muted"> · {label}</span>}
                    {scenes.length > 0 && (
                      <span className="muted small">
                        {" "}
                        · {m.doneCount} of {scenes.length}
                      </span>
                    )}
                  </span>
                  <Pill date={m.date} state={m.state} />
                </>
              );
              return edit ? (
                <button key={m.milestoneId} type="button" className="rd-mile rd-mile-btn" onClick={() => setMilestone(m)}>
                  {body}
                </button>
              ) : (
                <div key={m.milestoneId} className="rd-mile">
                  {body}
                </div>
              );
            })}
            {board.showOffBookDate && (
              <div className="rd-mile">
                <span className="rd-mile-text">
                  <strong>Everything off-book</strong>
                  <span className="muted"> · from show settings</span>
                </span>
                <span className="rd-pill">{shortDate(board.showOffBookDate)}</span>
              </div>
            )}
          </div>
        )}
      </section>

      {board.scenes.length === 0 ? (
        <div className="empty">
          <strong>No scenes yet</strong>
          <span>Scenes come from the script breakdown. Add them there and they'll show up here.</span>
        </div>
      ) : (
        <section className="rd-card rd-grid-wrap" aria-label="Scenes">
          <table className="rd-grid">
            <thead>
              <tr>
                <th scope="col">Scene</th>
                {board.items.map((i) => (
                  <th key={i.itemId} scope="col" title={i.label}>
                    {i.short}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {byAct.map(({ act, scenes }) =>
                scenes.length === 0 ? null : (
                  <Act key={act.actId} name={act.name} offBook={act.offBookDate} span={board.items.length + 1}>
                    {scenes.map((s) => (
                      <tr key={s.sceneId} className={s.mine ? "rd-row-mine" : undefined}>
                        <th scope="row">
                          <span className="rd-num cond">{s.number}</span>
                          <span className="rd-name">{s.name}</span>
                        </th>
                        {board.items.map((i) => (
                          <td key={i.itemId}>
                            <Cell scene={s} item={i} edit={edit} onTap={() => void mark(s, i)} />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </Act>
                ),
              )}
            </tbody>
          </table>
        </section>
      )}

      <div className="rd-legend small muted">
        <span>
          <i className="rd-cell rd-cell-done">✓</i> done
        </span>
        <span>
          <i className="rd-cell rd-cell-due" /> off-book in the next 2 weeks
        </span>
        <span>
          <i className="rd-cell rd-cell-late" /> past due
        </span>
        <span>
          <i className="rd-cell rd-cell-na">–</i> not needed in this scene
        </span>
        {edit && <span>Tap a box to tick it, again for “not needed”, again to clear.</span>}
        {!edit && (board.myOffBook ?? []).length + board.scenes.filter((s) => s.mine).length > 0 && <span>Shaded rows are your scenes.</span>}
      </div>

      {edit && (
        <div className="rd-actions">
          <button type="button" className="btn btn-primary" onClick={() => setMilestone("new")}>
            <Icon name="plus" /> Milestone
          </button>
          <button type="button" className="btn" onClick={() => setSettings(true)}>
            Checklist items
          </button>
        </div>
      )}

      {milestone && (
        <MilestoneDialog
          showId={showId}
          board={board}
          milestone={milestone === "new" ? undefined : milestone}
          onClose={() => setMilestone(undefined)}
          onSaved={async () => {
            setMilestone(undefined);
            await props.reload();
          }}
        />
      )}
      {settings && (
        <ChecklistDialog
          showId={showId}
          board={board}
          onClose={() => setSettings(false)}
          onSaved={(b) => {
            setSettings(false);
            props.setBoard(b);
          }}
        />
      )}
      {toast}
    </>
  );
}

function coverLabel(board: ReadinessBoard, m: MilestoneView): string {
  const whole = board.acts.filter((a) => (m.actIds ?? []).includes(a.actId));
  // Every act with scenes: "every scene" reads better than the list of acts.
  const everyAct = board.acts.every((a) => whole.includes(a) || !board.scenes.some((s) => s.actId === a.actId));
  const acts = everyAct ? ["every scene"] : whole.map((a) => a.name);
  const scenes = board.scenes.filter((s) => (m.sceneIds ?? []).includes(s.sceneId)).map((s) => s.number);
  const item = board.items.find((i) => i.itemId === m.itemId);
  const what = [...acts, ...scenes].join(", ");
  if (!what) return "";
  return item && item.itemId !== OFF_BOOK ? `${what} ${item.label.toLowerCase()}` : what;
}

function Act(props: { name: string; offBook?: string | null; span: number; children: React.ReactNode }) {
  return (
    <>
      <tr className="rd-act">
        <td colSpan={props.span}>
          {props.name}
          {props.offBook ? ` · off-book ${shortDate(props.offBook)}` : ""}
        </td>
      </tr>
      {props.children}
    </>
  );
}

function Cell(props: { scene: BoardScene; item: ReadinessItem; edit: boolean; onTap: () => void }) {
  const { scene, item } = props;
  const done = (scene.done ?? []).includes(item.itemId);
  const na = (scene.notNeeded ?? []).includes(item.itemId);
  let cls = "rd-cell";
  let label = "not yet";
  if (done) {
    cls += " rd-cell-done";
    label = "done";
  } else if (na) {
    cls += " rd-cell-na";
    label = "not needed";
  } else if (item.itemId === OFF_BOOK && (scene.offBookState === "due" || scene.offBookState === "late")) {
    cls += ` rd-cell-${scene.offBookState}`;
    label = scene.offBookState === "late" ? "past due" : `due ${shortDate(scene.offBookDate ?? "")}`;
  }
  const text = done ? "✓" : na ? "–" : "";
  const aria = `${scene.number} ${item.label}: ${label}`;
  if (!props.edit) {
    return (
      <span className={cls} role="img" aria-label={aria}>
        {text}
      </span>
    );
  }
  return (
    <button type="button" className={cls} aria-label={aria} onClick={props.onTap}>
      {text}
    </button>
  );
}

// ---- Milestone dialog -----------------------------------------------------------------------------

function MilestoneDialog(props: {
  showId: string;
  board: ReadinessBoard;
  milestone?: MilestoneView;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const { board, milestone } = props;
  const [title, setTitle] = useState(milestone?.title ?? "");
  const [date, setDate] = useState(milestone?.date ?? "");
  const [itemId, setItemId] = useState<string>(milestone ? (milestone.itemId ?? "") : OFF_BOOK);
  const [acts, setActs] = useState<string[]>(milestone?.actIds ?? []);
  const [scenes, setScenes] = useState<string[]>(milestone?.sceneIds ?? []);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  const flip = (list: string[], id: string) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
  const tracks = itemId !== "";

  const save = async () => {
    setBusy(true);
    setError(undefined);
    const body = {
      title: title.trim(),
      date,
      itemId: tracks ? itemId : null,
      actIds: tracks ? acts : [],
      sceneIds: tracks ? scenes.filter((s) => !acts.includes(board.scenes.find((x) => x.sceneId === s)?.actId ?? "")) : [],
    };
    try {
      if (milestone) await readinessApi.updateMilestone(props.showId, milestone.milestoneId, body);
      else await readinessApi.createMilestone(props.showId, body);
      await props.onSaved();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!milestone) return;
    setBusy(true);
    try {
      await readinessApi.deleteMilestone(props.showId, milestone.milestoneId);
      await props.onSaved();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <Dialog title={milestone ? "Edit milestone" : "New milestone"} onClose={props.onClose}>
      <form
        className="rd-form"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <label className="field">
          What
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Act 1 off-book" maxLength={80} required autoFocus />
        </label>
        <label className="field">
          By
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
        </label>
        <label className="field">
          Scenes need
          <select value={itemId} onChange={(e) => setItemId(e.target.value)}>
            <option value="">Nothing to tick (e.g. a stumble-through)</option>
            {board.items.map((i) => (
              <option key={i.itemId} value={i.itemId}>
                {i.label}
              </option>
            ))}
          </select>
          {itemId === OFF_BOOK && <span className="hint">This sets the off-book date for the scenes you pick.</span>}
        </label>
        {tracks && (
          <fieldset className="rd-pick">
            <legend>Which scenes</legend>
            {board.acts.map((a) => {
              const whole = acts.includes(a.actId);
              const inAct = board.scenes.filter((s) => s.actId === a.actId);
              if (inAct.length === 0) return null;
              return (
                <div key={a.actId} className="rd-pick-act">
                  <label className="rd-check">
                    <input type="checkbox" checked={whole} onChange={() => setActs(flip(acts, a.actId))} />
                    <strong>All of {a.name}</strong>
                  </label>
                  <div className="rd-pick-scenes">
                    {inAct.map((s) => (
                      <label key={s.sceneId} className="rd-check">
                        <input
                          type="checkbox"
                          checked={whole || scenes.includes(s.sceneId)}
                          disabled={whole}
                          onChange={() => setScenes(flip(scenes, s.sceneId))}
                        />
                        {s.number} {s.name}
                      </label>
                    ))}
                  </div>
                </div>
              );
            })}
          </fieldset>
        )}
        <FormError error={error} />
        <div className="dialog-actions">
          {milestone && (
            <button type="button" className="btn btn-danger" onClick={() => void remove()} disabled={busy}>
              Delete
            </button>
          )}
          <span className="rd-spacer" />
          <button type="button" className="btn" onClick={props.onClose}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            Save
          </button>
        </div>
      </form>
    </Dialog>
  );
}

// ---- Checklist settings ---------------------------------------------------------------------------

type DraftItem = { itemId?: string; label: string; short: string };

function ChecklistDialog(props: { showId: string; board: ReadinessBoard; onClose: () => void; onSaved: (b: ReadinessBoard) => void }) {
  const [items, setItems] = useState<DraftItem[]>(props.board.items.map((i) => ({ ...i })));
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  const run = async (body: Parameters<typeof readinessApi.putChecklist>[1]) => {
    setBusy(true);
    setError(undefined);
    try {
      props.onSaved(await readinessApi.putChecklist(props.showId, body));
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };
  const set = (i: number, patch: Partial<DraftItem>) => setItems(items.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  const move = (i: number, by: number) => {
    const next = [...items];
    const [it] = next.splice(i, 1);
    if (it) next.splice(i + by, 0, it);
    setItems(next);
  };

  return (
    <Dialog title="Readiness checklist" onClose={props.onClose}>
      <p className="muted small">The boxes each scene gets on the board. Off-book can be renamed but stays, since off-book dates hang off it.</p>
      <div className="rd-presets">
        <span className="small muted">Start over from</span>
        <button type="button" className="btn btn-sm" disabled={busy} onClick={() => void run({ preset: "play" })}>
          Play
        </button>
        <button type="button" className="btn btn-sm" disabled={busy} onClick={() => void run({ preset: "musical" })}>
          Musical
        </button>
      </div>
      <form
        className="rd-form"
        onSubmit={(e) => {
          e.preventDefault();
          void run({ items: items.map((i) => ({ itemId: i.itemId ?? null, label: i.label.trim(), short: i.short.trim() })) });
        }}
      >
        <div className="rd-items">
          {items.map((it, i) => (
            <div key={it.itemId ?? `new-${i}`} className="rd-item-row">
              <input aria-label="Name" value={it.label} maxLength={30} required onChange={(e) => set(i, { label: e.target.value })} />
              <input aria-label="Column heading" value={it.short} maxLength={6} required onChange={(e) => set(i, { short: e.target.value })} />
              <span className="rd-item-tools">
                <button type="button" className="btn btn-sm" aria-label="Move up" disabled={i === 0} onClick={() => move(i, -1)}>
                  <Icon name="up" />
                </button>
                <button type="button" className="btn btn-sm" aria-label="Move down" disabled={i === items.length - 1} onClick={() => move(i, 1)}>
                  <Icon name="down" />
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  aria-label="Remove"
                  disabled={it.itemId === OFF_BOOK}
                  onClick={() => setItems(items.filter((_, j) => j !== i))}
                >
                  <Icon name="trash" />
                </button>
              </span>
            </div>
          ))}
        </div>
        {items.length < 8 && (
          <button type="button" className="btn btn-dashed" onClick={() => setItems([...items, { label: "", short: "" }])}>
            <Icon name="plus" /> Add an item (e.g. Fight call)
          </button>
        )}
        <FormError error={error} />
        <div className="dialog-actions">
          <button type="button" className="btn" onClick={props.onClose}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            Save
          </button>
        </div>
      </form>
    </Dialog>
  );
}

// ---- Goals ----------------------------------------------------------------------------------------

/** The call to open on: the next one from today, else the last one. */
function defaultCall(board: ReadinessBoard): string | undefined {
  const today = todayIso();
  const calls = board.calls ?? [];
  return (calls.find((c) => c.date >= today) ?? calls[calls.length - 1])?.callId;
}

function Goals(props: ShowPageProps & { board: ReadinessBoard; reload: () => Promise<void> }) {
  const { board } = props;
  const showId = props.view.show.showId;
  const calls = useMemo(() => board.calls ?? [], [board.calls]);
  const [callId, setCallId] = useState(() => defaultCall(board));
  const [goals, setGoals] = useState<CallGoals>();
  const [error, setError] = useState<string>();
  const [toast, showToast] = useToast();

  // Paging through calls quickly can bring answers back out of order: keep only the current call's.
  const current = useRef(callId);
  current.current = callId;
  const load = useCallback(async () => {
    if (!callId) return;
    try {
      const got = await readinessApi.goals(showId, callId);
      if (got.callId === current.current) setGoals(got);
      setError(undefined);
    } catch (err) {
      if (callId === current.current) setError((err as Error).message);
    }
  }, [showId, callId]);
  useEffect(() => void load(), [load]);

  if (calls.length === 0)
    return (
      <div className="empty">
        <strong>No calls yet</strong>
        <span>Goals go on rehearsal calls. Once there are calls on the schedule, set each night's goals here.</span>
      </div>
    );

  const idx = calls.findIndex((c) => c.callId === callId);
  const shown = calls[idx];
  const next = calls[idx + 1];
  const edit = Boolean(goals?.canEdit);

  const act = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
      await load();
      await props.reload();
    } catch (err) {
      showToast(`Couldn't save that: ${(err as Error).message}`);
    }
  };

  return (
    <>
      <div className="rd-callpick">
        <button type="button" className="btn btn-sm" aria-label="Earlier call" disabled={idx <= 0} onClick={() => setCallId(calls[idx - 1]?.callId)}>
          <Icon name="left" />
        </button>
        <select aria-label="Call" value={callId} onChange={(e) => setCallId(e.target.value)}>
          {calls.map((c) => (
            <option key={c.callId} value={c.callId}>
              {shortDate(c.date)} · {time12(c.start)}
              {c.title ? ` · ${c.title}` : ""}
              {c.goalCount ? ` (${c.doneCount}/${c.goalCount})` : ""}
            </option>
          ))}
        </select>
        <button type="button" className="btn btn-sm" aria-label="Later call" disabled={!next} onClick={() => setCallId(next?.callId)}>
          <Icon name="right" />
        </button>
      </div>

      {error && !goals ? (
        <ErrorView message={error} onRetry={() => void load()} />
      ) : !goals || goals.callId !== callId ? (
        <Loading />
      ) : (
        <section className="rd-card" aria-label="Goals">
          <div className="rd-sec">
            <span>{shown && shown.date === todayIso() ? "Tonight's goals" : "Goals"}</span>
            <span>
              {goals.goals.filter((g) => g.doneAt).length} / {goals.goals.length}
            </span>
          </div>
          {goals.goals.length === 0 && <p className="muted small rd-empty">No goals for this call{edit ? " yet." : "."}</p>}
          {goals.goals.map((g) => (
            <GoalRow
              key={g.goalId}
              goal={g}
              edit={edit}
              nextLabel={next ? shortDate(next.date) : undefined}
              onToggle={() => act(() => readinessApi.updateGoal(showId, g.callId, g.goalId, { done: !g.doneAt }))}
              onCarry={() => next && act(() => readinessApi.updateGoal(showId, g.callId, g.goalId, { callId: next.callId }))}
              onDelete={() => act(() => readinessApi.deleteGoal(showId, g.callId, g.goalId))}
            />
          ))}
          {edit && callId && <AddGoal board={board} onAdd={(body) => act(() => readinessApi.addGoal(showId, callId, body))} />}
        </section>
      )}
      {toast}
    </>
  );
}

function GoalRow(props: {
  goal: GoalView;
  edit: boolean;
  nextLabel?: string;
  onToggle: () => void;
  onCarry: () => void;
  onDelete: () => void;
}) {
  const g = props.goal;
  return (
    <div className={g.doneAt ? "rd-goal done" : "rd-goal"}>
      <input
        type="checkbox"
        className="rd-goal-box"
        checked={Boolean(g.doneAt)}
        disabled={!props.edit}
        onChange={props.onToggle}
        aria-label={`${g.text}: ${g.doneAt ? "done" : "not done"}`}
      />
      <div className="rd-goal-body">
        <span className="rd-goal-text">{g.text}</span>
        {g.ticksLabel && <span className="rd-goal-link">Ticks {g.ticksLabel}</span>}
        {g.milestoneTitle && <span className="rd-goal-link">→ {g.milestoneTitle}</span>}
        {g.doneAt && g.doneByName && <span className="small muted">Ticked by {firstName(g.doneByName)}</span>}
        {props.edit && !g.doneAt && props.nextLabel && (
          <button type="button" className="link-btn small" onClick={props.onCarry}>
            Carry over to {props.nextLabel}
          </button>
        )}
      </div>
      {props.edit && (
        <button type="button" className="btn btn-sm" aria-label={`Remove ${g.text}`} onClick={props.onDelete}>
          <Icon name="x" />
        </button>
      )}
    </div>
  );
}

function AddGoal(props: { board: ReadinessBoard; onAdd: (body: Parameters<typeof readinessApi.addGoal>[2]) => Promise<void> }) {
  const { board } = props;
  const [text, setText] = useState("");
  const [tick, setTick] = useState("");
  const [milestoneId, setMilestoneId] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    const [sceneId, itemId] = tick ? tick.split("|") : [];
    await props.onAdd({ text: text.trim(), sceneId: sceneId ?? null, itemId: itemId ?? null, milestoneId: milestoneId || null });
    setText("");
    setTick("");
    setMilestoneId("");
    setBusy(false);
  };

  return (
    <form
      className="rd-add"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      <input aria-label="New goal" value={text} onChange={(e) => setText(e.target.value)} placeholder="Block 2.2, run Act 1 off-book…" maxLength={200} required />
      <div className="rd-add-row">
        <select aria-label="Ticks on the board" value={tick} onChange={(e) => setTick(e.target.value)}>
          <option value="">Doesn't tick the board</option>
          {board.scenes.map((s) => (
            <optgroup key={s.sceneId} label={`${s.number} ${s.name}`}>
              {board.items.map((i) => (
                <option key={i.itemId} value={`${s.sceneId}|${i.itemId}`}>
                  Ticks {s.number} {i.label}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
        {board.milestones.length > 0 && (
          <select aria-label="Milestone" value={milestoneId} onChange={(e) => setMilestoneId(e.target.value)}>
            <option value="">No milestone</option>
            {board.milestones.map((m) => (
              <option key={m.milestoneId} value={m.milestoneId}>
                → {m.title}
              </option>
            ))}
          </select>
        )}
        <button type="submit" className="btn btn-primary" disabled={busy || !text.trim()}>
          <Icon name="plus" /> Goal
        </button>
      </div>
    </form>
  );
}
