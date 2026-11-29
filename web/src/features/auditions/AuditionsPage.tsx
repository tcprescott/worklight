import { useCallback, useEffect, useMemo, useState } from "react";
import type { ShowPageProps } from "../../App";
import { longDate, shortDate, time12, todayIso } from "../../lib/dates";
import { Link } from "../../router";
import { StaffShell } from "../../shell";
import { Dialog, ErrorView, FormError, Icon, Loading, useToast } from "../../ui";
import { auditionsApi, type AuditionBoard, type AuditionerView } from "./api";
import { CastingView } from "./Casting";
import { SetupView } from "./Setup";
import { SignupForm } from "./SignupForm";
import "./auditions.css";

type View = "day" | "casting" | "setup";

export interface BoardProps {
  board: AuditionBoard;
  showId: string;
  replace: (board: AuditionBoard) => void;
  replacePerson: (p: AuditionerView) => void;
  open: (p: AuditionerView) => void;
  toast: (m: string) => void;
}

/** Staff side of auditions: the day's running order, casting role by role, and setup. */
export function AuditionsPage(props: ShowPageProps) {
  const showId = props.view.show.showId;
  const view: View = props.sub === "casting" || props.sub === "setup" ? props.sub : "day";
  const [board, setBoard] = useState<AuditionBoard>();
  const [error, setError] = useState<string>();
  const [openId, setOpenId] = useState<string>();
  const [toast, showToast] = useToast();

  const load = useCallback(async () => {
    try {
      setBoard(await auditionsApi.board(showId));
      setError(undefined);
    } catch (err) {
      setError((err as Error).message);
    }
  }, [showId]);
  useEffect(() => {
    void load();
  }, [load]);
  // A volunteer at the door checks people in on another phone: keep up with them.
  useEffect(() => {
    const t = window.setInterval(() => document.visibilityState === "visible" && !openId && void load(), 20_000);
    return () => window.clearInterval(t);
  }, [load, openId]);

  const replacePerson = (p: AuditionerView) =>
    setBoard((b) => (b ? { ...b, people: b.people.map((x) => (x.personId === p.personId ? p : x)) } : b));

  let body;
  if (error && !board) body = <ErrorView message={error} onRetry={() => void load()} />;
  else if (!board) body = <Loading />;
  else {
    const shared: BoardProps = { board, showId, replace: setBoard, replacePerson, open: (p) => setOpenId(p.personId), toast: showToast };
    body = (
      <main className="page aud-page">
        <div className="aud-head">
          <span className="kicker">Auditions</span>
          <h1 className="title-md">{props.view.show.name}</h1>
          <nav className="aud-tabs" aria-label="Auditions">
            <Link to={`/shows/${showId}/auditions`} current={view === "day"}>
              Audition day
            </Link>
            <Link to={`/shows/${showId}/auditions/casting`} current={view === "casting"}>
              Callbacks and casting
            </Link>
            <Link to={`/shows/${showId}/auditions/setup`} current={view === "setup"}>
              Sign-up form
            </Link>
          </nav>
        </div>
        {view === "day" && <DayView {...shared} />}
        {view === "casting" && <CastingView {...shared} />}
        {view === "setup" && <SetupView {...shared} />}
      </main>
    );
  }
  const person = board?.people.find((p) => p.personId === openId);
  return (
    <StaffShell view={props.view} current="auditions">
      {body}
      {board && person && (
        <PersonDialog
          board={board}
          showId={showId}
          person={person}
          onChange={replacePerson}
          onRemoved={() => {
            setOpenId(undefined);
            void load();
          }}
          onClose={() => setOpenId(undefined)}
          toast={showToast}
        />
      )}
      {toast}
    </StaffShell>
  );
}

// ---- Audition day: the running order --------------------------------------------------------------

function DayView(props: BoardProps) {
  const { board, showId } = props;
  const [walkIn, setWalkIn] = useState(false);
  const today = todayIso();
  const dates = useMemo(() => [...new Set(board.slots.map((s) => s.date))], [board.slots]);
  const [date, setDate] = useState(() => dates.find((d) => d >= today) ?? dates[0]);
  const people = board.people.filter((p) => !p.cancelled);
  const daySlots = board.slots.filter((s) => s.date === date);
  const noSlot = people.filter((p) => !p.slotId || !board.slots.some((s) => s.slotId === p.slotId));
  const here = people.filter((p) => p.checkedInAt).length;
  const seen = people.filter((p) => p.seen).length;

  if (board.people.length === 0 && board.slots.length === 0)
    return (
      <div className="empty">
        <strong>No auditions set up yet</strong>
        <span>Add audition times and open the sign-up form, then share its link.</span>
        <Link to={`/shows/${showId}/auditions/setup`} className="btn btn-primary">
          Set up the sign-up form
        </Link>
      </div>
    );

  return (
    <>
      <div className="aud-stats">
        <span>{people.length} signed up</span>
        <span>{here} here</span>
        <span>{seen} seen</span>
        <span>{people.filter((p) => p.callback).length} callbacks</span>
      </div>
      {dates.length > 1 && (
        <div className="chips" role="group" aria-label="Audition day">
          {dates.map((d) => (
            <button key={d} type="button" className="chip" aria-pressed={d === date} onClick={() => setDate(d)}>
              {shortDate(d)}
            </button>
          ))}
        </div>
      )}
      <div className="aud-run">
        {daySlots.map((s) => {
          const inSlot = people.filter((p) => p.slotId === s.slotId);
          return (
            <section key={s.slotId} className="aud-slot-group" aria-label={time12(s.start)}>
              <h2 className="aud-slot-head">
                <span>{time12(s.start)}</span>
                <span>
                  {inSlot.length === 0
                    ? "Open"
                    : `${inSlot.filter((p) => p.seen).length} of ${inSlot.length} seen`}
                </span>
              </h2>
              {inSlot.map((p) => (
                <PersonRow key={p.personId} {...props} p={p} />
              ))}
            </section>
          );
        })}
        {noSlot.length > 0 && (
          <section className="aud-slot-group" aria-label="Walk-ins and no time">
            <h2 className="aud-slot-head">
              <span>Walk-ins</span>
              <span>{noSlot.length}</span>
            </h2>
            {noSlot.map((p) => (
              <PersonRow key={p.personId} {...props} p={p} />
            ))}
          </section>
        )}
      </div>
      <div className="row">
        <button type="button" className="btn" onClick={() => setWalkIn(true)}>
          <Icon name="plus" /> Walk-in
        </button>
      </div>
      {walkIn && (
        <Dialog title="Add a walk-in" onClose={() => setWalkIn(false)} wide>
          <SignupForm
            source={{ ...board, slots: daySlots }}
            door
            submitLabel="Add and check in"
            onSubmit={async (body) => {
              const p = await auditionsApi.walkIn(showId, body);
              props.replace({ ...board, people: [...board.people, p] });
              setWalkIn(false);
              props.toast(`${p.name} is checked in`);
            }}
          />
        </Dialog>
      )}
    </>
  );
}

export function partNames(board: AuditionBoard, ids: string[] | undefined): string[] {
  const names = new Map(board.roles.map((r) => [r.charId, r.name]));
  return (ids ?? []).map((id) => names.get(id)).filter((n): n is string => !!n);
}

export function Stars(props: { value: number }) {
  if (!props.value) return null;
  const full = Math.round(props.value);
  return (
    <span className="aud-stars" aria-label={`${props.value} stars`}>
      {"★".repeat(full)}
      {"☆".repeat(3 - full)}
    </span>
  );
}

function PersonRow(props: BoardProps & { p: AuditionerView }) {
  const { p, board, showId } = props;
  const parts = p.anyRole ? ["Any part", ...partNames(board, p.charIds)] : partNames(board, p.charIds);
  const checkIn = async (ev: React.MouseEvent) => {
    ev.stopPropagation();
    try {
      props.replacePerson(await auditionsApi.update(showId, p.personId, { checkedIn: !p.checkedInAt }));
    } catch (err) {
      props.toast((err as Error).message);
    }
  };
  const status = p.callback ? (
    <span className="aud-pill cb">Callback</span>
  ) : p.seen ? (
    <span className="aud-pill">Seen</span>
  ) : p.checkedInAt ? (
    <span className="aud-pill here">Here {new Date(p.checkedInAt).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</span>
  ) : (
    <button type="button" className="btn btn-sm" onClick={(ev) => void checkIn(ev)}>
      Check in
    </button>
  );
  return (
    <div
      className={`aud-person${p.checkedInAt && !p.seen ? " now" : ""}`}
      role="button"
      tabIndex={0}
      onClick={() => props.open(p)}
      onKeyDown={(e) => e.key === "Enter" && props.open(p)}
    >
      <div className="aud-person-top">
        <strong>
          {p.name}
          {p.minor && <span className="aud-pill minor">{p.age ? p.age : "Minor"}</span>}
        </strong>
        {status}
      </div>
      <div className="aud-person-sub">
        {parts.join(", ") || "No parts picked"}
        {p.stars > 0 && (
          <>
            {" · "}
            <Stars value={p.stars} />
          </>
        )}
        {" · "}
        <ConflictCount p={p} board={board} />
        {p.minor && p.guardianName && ` · guardian: ${p.guardianName}`}
      </div>
    </div>
  );
}

export function ConflictCount(props: { p: AuditionerView; board: AuditionBoard }) {
  const n = props.p.conflictDates?.length ?? 0;
  const rehearsals = props.board.days.filter((d) => d.kind === "rehearsal").length;
  if (n === 0) return <>no conflicts</>;
  const many = rehearsals > 0 && n / rehearsals > 0.15;
  return <span className={many ? "aud-warn" : undefined}>{n === 1 ? "1 conflict" : `${n} conflicts`}{many ? " ⚠" : ""}</span>;
}

// ---- One person ------------------------------------------------------------------------------------

function PersonDialog(props: {
  board: AuditionBoard;
  showId: string;
  person: AuditionerView;
  onChange: (p: AuditionerView) => void;
  onRemoved: () => void;
  onClose: () => void;
  toast: (m: string) => void;
}) {
  const { board, showId, person: p } = props;
  const mine = p.notes?.find((n) => n.mine);
  const [text, setText] = useState(mine?.text ?? "");
  const [stars, setStars] = useState(mine?.stars ?? 0);
  const [error, setError] = useState<string>();
  const [removing, setRemoving] = useState(false);
  const others = (p.notes ?? []).filter((n) => !n.mine);
  const slot = board.slots.find((s) => s.slotId === p.slotId);

  const save = async (patch: Parameters<typeof auditionsApi.update>[2]) => {
    try {
      props.onChange(await auditionsApi.update(showId, p.personId, patch));
      setError(undefined);
    } catch (err) {
      setError((err as Error).message);
    }
  };
  const saveNote = async (next: { text?: string; stars?: number }) => {
    try {
      props.onChange(await auditionsApi.note(showId, p.personId, { text: (next.text ?? text) || null, stars: next.stars ?? stars }));
      setError(undefined);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <Dialog title={p.name} onClose={props.onClose} wide>
      <div className="aud-detail">
        <div className="aud-detail-facts">
          {p.minor && <span className="aud-pill minor">Under 18{p.age ? ` · ${p.age}` : ""}</span>}
          {p.walkIn && <span className="aud-pill">Walk-in</span>}
          {p.cancelled && <span className="aud-pill">Cancelled</span>}
          <span>{slot ? `${shortDate(slot.date)}, ${time12(slot.start)}` : "No time"}</span>
          <a href={`mailto:${p.email}`}>{p.email}</a>
          {p.phone && <a href={`tel:${p.phone}`}>{p.phone}</a>}
        </div>
        {p.minor && (p.guardianName || p.guardianPhone) && (
          <div className="aud-detail-row">
            <span className="aud-label">Guardian</span>
            <span>
              {[p.guardianName, p.guardianPhone, p.guardianEmail].filter(Boolean).join(" · ")}
            </span>
          </div>
        )}
        <div className="aud-detail-row">
          <span className="aud-label">Wants</span>
          <span>{[...(p.anyRole ? ["Any part"] : []), ...partNames(board, p.charIds)].join(", ") || "Nothing picked"}</span>
        </div>
        <div className="aud-detail-row">
          <span className="aud-label">Conflicts</span>
          <span>
            {p.conflictDates?.length ? p.conflictDates.map(shortDate).join(", ") : "None"}
            {p.conflictNote && <em className="aud-detail-note"> "{p.conflictNote}"</em>}
          </span>
        </div>
        {board.questions.map((q) => {
          const a = p.answers?.[q.questionId];
          return a?.length ? (
            <div key={q.questionId} className="aud-detail-row">
              <span className="aud-label">{q.label}</span>
              <span>{a.join(", ")}</span>
            </div>
          ) : null;
        })}

        <div className="aud-toggles">
          <label className="aud-check">
            <input type="checkbox" checked={!!p.checkedInAt} onChange={(e) => void save({ checkedIn: e.target.checked })} />
            <span>Here</span>
          </label>
          <label className="aud-check">
            <input type="checkbox" checked={!!p.seen} onChange={(e) => void save({ seen: e.target.checked })} />
            <span>Seen</span>
          </label>
          <label className="aud-check">
            <input type="checkbox" checked={!!p.callback} onChange={(e) => void save({ callback: e.target.checked })} />
            <span>Callback</span>
          </label>
        </div>

        <div className="field">
          Your note <span className="hint">Only staff on this show see notes.</span>
          <textarea value={text} onChange={(e) => setText(e.target.value)} onBlur={() => text !== (mine?.text ?? "") && void saveNote({ text })} maxLength={2000} />
        </div>
        <div className="aud-rate" role="group" aria-label="Your rating">
          {[1, 2, 3].map((n) => (
            <button
              key={n}
              type="button"
              className="aud-star"
              aria-pressed={stars >= n}
              aria-label={`${n} star${n > 1 ? "s" : ""}`}
              onClick={() => {
                const next = stars === n ? 0 : n;
                setStars(next);
                void saveNote({ stars: next });
              }}
            >
              {stars >= n ? "★" : "☆"}
            </button>
          ))}
        </div>
        {others.map((n) => (
          <div key={n.userId} className="aud-other-note">
            <strong>{n.name}</strong> <Stars value={n.stars ?? 0} />
            {n.text && <p>{n.text}</p>}
          </div>
        ))}
        <FormError error={error} />
        <div className="row aud-detail-foot">
          <button type="button" className="btn btn-primary" onClick={props.onClose}>
            Done
          </button>
          {removing ? (
            <button
              type="button"
              className="btn btn-danger"
              onClick={async () => {
                await auditionsApi.remove(showId, p.personId);
                props.toast(`Removed ${p.name}`);
                props.onRemoved();
              }}
            >
              Remove {p.name} and their notes
            </button>
          ) : (
            <button type="button" className="btn" onClick={() => setRemoving(true)}>
              <Icon name="trash" size={16} /> Remove
            </button>
          )}
        </div>
        {board.castPostedAt && p.invitedUserId && (
          <p className="aud-hint">Cast and invited {longDate(board.castPostedAt.slice(0, 10))}.</p>
        )}
      </div>
    </Dialog>
  );
}
