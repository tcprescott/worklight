import { useCallback, useEffect, useRef, useState } from "react";
import { time12 } from "../../lib/dates";
import type { TechModel } from "../../pages/director/AttendancePage";
import { useSession } from "../../session";
import { clockTime, isHere, key, peopleOn } from "../../pages/director/tech/lib";
import { placesApi, type PlacesMark, type PlacesView } from "./api";
import "./places.css";

const PLACES_TYPES = new Set(["performance", "dress"]);
const POLL_MS = 30_000;
// A call button needs a second tap within this long, so a stray tap doesn't page the whole company.
const ARM_MS = 4_000;

export interface Places {
  night?: PlacesView;
  /** Who's called tonight, not in yet, and hasn't said they're out. */
  missing: string[];
  readOnly: boolean;
  timezone: string;
  status?: string;
  send: (mark: PlacesMark) => Promise<void>;
  nudge: (userIds?: string[]) => Promise<void>;
  setCurtain: (curtain: string | null) => Promise<void>;
}

/** Tonight's curtain and calls, when tonight is a performance or dress rehearsal. */
export function usePlaces(m: TechModel): Places | undefined {
  const tonight = m.tonight;
  const on = !!tonight && tonight.calls.some((c) => PLACES_TYPES.has(c.type));
  const date = tonight?.date;
  const [night, setNight] = useState<PlacesView>();
  const [status, setStatus] = useState<string>();
  const { me } = useSession();

  const load = useCallback(async () => {
    if (!on || !date) return;
    try {
      setNight(await placesApi.night(m.showId, date));
    } catch {
      // The attendance board still works without the call buttons.
    }
  }, [on, date, m.showId]);

  useEffect(() => {
    void load();
    if (!on) return;
    const t = window.setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, POLL_MS);
    return () => window.clearInterval(t);
  }, [load, on]);

  if (!on || !tonight || !date) return undefined;
  const missing = peopleOn(m.att, tonight)
    .map((p) => p.userId)
    // Not you: you know you're here.
    .filter((uid) => uid !== me.user.userId)
    .filter((uid) => {
      const c = m.map.get(key(date, uid));
      return !isHere(c) && c?.report !== "absent" && c?.status !== "absent";
    });

  const run = async (work: () => Promise<string>) => {
    try {
      setStatus(await work());
    } catch (err) {
      setStatus(`Couldn't send that: ${(err as Error).message}`);
    }
  };

  return {
    night,
    missing,
    readOnly: m.readOnly,
    timezone: m.timezone,
    status,
    send: (mark) =>
      run(async () => {
        const v = await placesApi.sendCall(m.showId, date, mark);
        setNight(v);
        const sent = v.marks.find((x) => x.mark === mark)!;
        return `${sent.label} called. ${phones(sent.reached, sent.called, v.pushOn)}`;
      }),
    nudge: (userIds) =>
      run(async () => {
        const r = await placesApi.nudge(m.showId, date, userIds);
        setNight(r.night);
        if (!r.nudged) return "Nobody to nudge.";
        return `Nudged ${r.nudged === 1 ? "1 person" : `${r.nudged} people`}. ${phones(r.reached, r.nudged, r.night.pushOn)}`;
      }),
    setCurtain: (curtain) =>
      run(async () => {
        const v = await placesApi.setCurtain(m.showId, date, curtain);
        setNight(v);
        return `Curtain is ${time12(v.curtain)}.`;
      }),
  };
}

function phones(reached: number, of: number, pushOn: boolean): string {
  if (!pushOn) return "Push isn't set up on this Places, Please, so nobody's phone was told.";
  if (reached === of) return `It reached all ${of === 1 ? "1 phone" : `${of} phones`}.`;
  return `${reached} of ${of} have notifications on; tell the rest in person.`;
}

/** Curtain time and the four call buttons, above tonight's lists. */
export function PlacesBar(props: { places: Places }) {
  const { night, readOnly, timezone, status, missing } = props.places;
  const [armed, setArmed] = useState<PlacesMark>();
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [curtain, setCurtain] = useState("");
  const timer = useRef<number>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  if (!night) return null;

  const tap = async (mark: PlacesMark) => {
    if (readOnly || !night.live || busy) return;
    if (armed !== mark) {
      setArmed(mark);
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setArmed(undefined), ARM_MS);
      return;
    }
    setArmed(undefined);
    setBusy(true);
    await props.places.send(mark);
    setBusy(false);
  };

  return (
    <section className="places" aria-label="Calls">
      <div className="places-curtain">
        {editing ? (
          <form
            className="places-curtain-form"
            onSubmit={async (e) => {
              e.preventDefault();
              await props.places.setCurtain(curtain || null);
              setEditing(false);
            }}
          >
            <label>
              Curtain <input type="time" value={curtain} onChange={(e) => setCurtain(e.target.value)} required autoFocus />
            </label>
            <button type="submit" className="btn btn-sm btn-primary">
              Save
            </button>
            <button type="button" className="btn btn-sm" onClick={() => setEditing(false)}>
              Cancel
            </button>
          </form>
        ) : (
          <>
            <span>
              Curtain <strong>{time12(night.curtain)}</strong>
              {night.curtainGuessed && <span className="places-guess"> · a guess, check it</span>}
            </span>
            {!readOnly && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  setCurtain(night.curtain);
                  setEditing(true);
                }}
              >
                Change
              </button>
            )}
          </>
        )}
      </div>
      <div className="places-calls">
        {night.marks.map((mk) => {
          const cls = mk.sentAt ? "sent" : night.nextMark === mk.mark ? "next" : "";
          return (
            <button
              key={mk.mark}
              type="button"
              className={`places-call ${cls}${armed === mk.mark ? " armed" : ""}`}
              disabled={readOnly || !night.live || busy}
              onClick={() => void tap(mk.mark)}
              aria-label={mk.sentAt ? `${mk.label}, sent. Tap twice to send again` : `Call ${mk.label.toLowerCase()}`}
            >
              <strong>{mk.label}</strong>
              <small>
                {armed === mk.mark
                  ? mk.sentAt
                    ? "Tap to resend"
                    : "Tap to send"
                  : mk.sentAt
                    ? `sent ${clockTime(mk.sentAt, timezone)}`
                    : `${night.nextMark === mk.mark ? "due " : ""}${time12(mk.due)}`}
              </small>
            </button>
          );
        })}
      </div>
      {!readOnly && night.live && missing.length > 0 && (
        <div className="places-nudge">
          <span>
            {missing.length === 1 ? "1 person isn't" : `${missing.length} people aren't`} signed in.
          </span>
          <button type="button" className="btn btn-sm" disabled={busy} onClick={() => void props.places.nudge()}>
            Nudge {missing.length === 1 ? "them" : "all"}
          </button>
        </div>
      )}
      {!night.pushOn && <p className="places-note">Push notifications aren't set up here, so calls are logged but no phones are told.</p>}
      {status && (
        <p className="places-status" role="status">
          {status}
        </p>
      )}
    </section>
  );
}

/** Nudge one person who isn't in yet, or when they were last nudged. */
export function NudgeButton(props: { places?: Places; userId: string }) {
  const p = props.places;
  if (!p?.night?.live || p.readOnly || !p.missing.includes(props.userId)) return null;
  const at = p.night.nudged[props.userId];
  return (
    <button
      type="button"
      className="btn btn-sm places-nudge-one"
      title={at ? `Nudged ${clockTime(at, p.timezone)}` : undefined}
      onClick={() => void p.nudge([props.userId])}
    >
      {at ? `Nudged ${clockTime(at, p.timezone)}` : "Nudge"}
    </button>
  );
}
