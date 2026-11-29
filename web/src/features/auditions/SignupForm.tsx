import { useMemo, useState, type FormEvent } from "react";
import { longDate, shortDate, time12 } from "../../lib/dates";
import { FormError } from "../../ui";
import type { AuditionDay, AuditionQuestion, AuditionRole, MySignup, SignupBody, SlotView } from "./api";

export interface FormSource {
  roles: AuditionRole[];
  days: AuditionDay[];
  noConflictsFrom?: string | null;
  slots: SlotView[];
  questions: AuditionQuestion[];
}

type Answers = Record<string, string[]>;

/** The audition form: about you, parts, conflicts, the director's questions, and a time. */
export function SignupForm(props: {
  source: FormSource;
  initial?: Partial<MySignup>;
  submitLabel: string;
  /** Staff entering a walk-in at the door: no questions, time optional. */
  door?: boolean;
  onSubmit: (body: SignupBody) => Promise<void>;
}) {
  const { source, initial = {} } = props;
  const [name, setName] = useState(initial.name ?? "");
  const [email, setEmail] = useState(initial.email ?? "");
  const [phone, setPhone] = useState(initial.phone ?? "");
  const [minor, setMinor] = useState(initial.minor ?? false);
  const [age, setAge] = useState(initial.age ? String(initial.age) : "");
  const [gName, setGName] = useState(initial.guardianName ?? "");
  const [gPhone, setGPhone] = useState(initial.guardianPhone ?? "");
  const [gEmail, setGEmail] = useState(initial.guardianEmail ?? "");
  const [parts, setParts] = useState<string[]>(initial.charIds ?? []);
  const [anyRole, setAnyRole] = useState(initial.anyRole ?? false);
  const [conflicts, setConflicts] = useState<string[]>(initial.conflictDates ?? []);
  const [conflictNote, setConflictNote] = useState(initial.conflictNote ?? "");
  const [answers, setAnswers] = useState<Answers>(initial.answers ?? {});
  const [slotId, setSlotId] = useState<string | undefined>(initial.slotId ?? undefined);
  const [website, setWebsite] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  const toggle = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  const rehearsals = source.days.filter((d) => d.kind === "rehearsal");
  const months = useMemo(() => {
    const out = new Map<string, AuditionDay[]>();
    for (const d of rehearsals) {
      const key = new Date(`${d.date}T12:00:00`).toLocaleDateString(undefined, { month: "long", year: "numeric" });
      out.set(key, [...(out.get(key) ?? []), d]);
    }
    return [...out];
  }, [rehearsals]);
  const slotDays = useMemo(() => {
    const out = new Map<string, SlotView[]>();
    for (const s of source.slots) out.set(s.date, [...(out.get(s.date) ?? []), s]);
    return [...out];
  }, [source.slots]);
  const firstNight = source.days[0];
  const usual = rehearsals[0] ? `${time12(rehearsals[0].start)} to ${time12(rehearsals[0].end)}` : "";

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    setError(undefined);
    if (!props.door && source.slots.length > 0 && !slotId) return setError("Pick an audition time");
    setBusy(true);
    try {
      await props.onSubmit({
        name,
        email,
        phone: phone || null,
        minor,
        age: minor && age ? Number(age) : null,
        guardianName: minor ? gName || null : null,
        guardianPhone: minor ? gPhone || null : null,
        guardianEmail: minor ? gEmail || null : null,
        charIds: parts,
        anyRole,
        conflictDates: conflicts,
        conflictNote: conflictNote || null,
        answers: props.door ? {} : answers,
        slotId: slotId ?? null,
        website: website || null,
      });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="aud-form" onSubmit={(ev) => void submit(ev)}>
      <section className="aud-step">
        <h2 className="aud-step-title">About you</h2>
        <label className="field">
          Name
          <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={100} autoComplete="name" />
        </label>
        <label className="field">
          Email
          <span className="hint">Where we'll send your audition time{props.door ? "" : " and any callback"}.</span>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
        </label>
        <label className="field">
          Phone <span className="hint">Optional</span>
          <input type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} maxLength={40} autoComplete="tel" />
        </label>
        <label className="aud-check">
          <input type="checkbox" checked={minor} onChange={(e) => setMinor(e.target.checked)} />
          <span>Under 18</span>
        </label>
        {minor && (
          <div className="aud-guardian">
            <label className="field">
              Age
              <input inputMode="numeric" value={age} onChange={(e) => setAge(e.target.value.replace(/\D/g, "").slice(0, 2))} />
            </label>
            <label className="field">
              Parent or guardian's name
              <input value={gName} onChange={(e) => setGName(e.target.value)} required maxLength={100} />
            </label>
            <label className="field">
              Their phone
              <input type="tel" value={gPhone} onChange={(e) => setGPhone(e.target.value)} maxLength={40} />
            </label>
            <label className="field">
              Their email <span className="hint">They'll get a copy of every email too.</span>
              <input type="email" value={gEmail} onChange={(e) => setGEmail(e.target.value)} />
            </label>
          </div>
        )}
      </section>

      {source.roles.length > 0 && (
        <section className="aud-step">
          <h2 className="aud-step-title">Parts</h2>
          <p className="aud-hint">Which parts would you like to be considered for?</p>
          <div className="chips">
            {source.roles.map((r) => (
              <button
                key={r.charId}
                type="button"
                className="chip chip-lg"
                aria-pressed={parts.includes(r.charId)}
                onClick={() => setParts(toggle(parts, r.charId))}
              >
                {r.name}
              </button>
            ))}
          </div>
          <label className="aud-check">
            <input type="checkbox" checked={anyRole} onChange={(e) => setAnyRole(e.target.checked)} />
            <span>I'd take any part</span>
          </label>
        </section>
      )}

      {rehearsals.length > 0 && (
        <section className="aud-step">
          <h2 className="aud-step-title">Conflicts</h2>
          <p className="aud-hint">
            Rehearsals {usual ? `usually run ${usual}` : ""}
            {firstNight ? `, starting ${longDate(firstNight.date)}` : ""}. Tap any you can't make.
            {source.noConflictsFrom ? ` Everyone is needed every night from ${longDate(source.noConflictsFrom)} on.` : ""}
          </p>
          {months.map(([month, days]) => (
            <div key={month} className="aud-month">
              <div className="aud-month-name">{month}</div>
              <div className="aud-days">
                {days.map((d) => {
                  const off = conflicts.includes(d.date);
                  return (
                    <button
                      key={d.date}
                      type="button"
                      className={`aud-day${off ? " off" : ""}`}
                      aria-pressed={off}
                      aria-label={`${longDate(d.date)}${off ? ", can't make it" : ""}`}
                      onClick={() => setConflicts(toggle(conflicts, d.date))}
                    >
                      <span>{new Date(`${d.date}T12:00:00`).toLocaleDateString(undefined, { weekday: "short" })}</span>
                      <strong>{Number(d.date.slice(8))}</strong>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
          <p className="aud-count">{conflicts.length === 0 ? "No conflicts marked" : `${conflicts.length} marked`}</p>
          <label className="field">
            Anything else about your schedule? <span className="hint">Optional</span>
            <textarea value={conflictNote} onChange={(e) => setConflictNote(e.target.value)} maxLength={1000} />
          </label>
        </section>
      )}

      {!props.door && source.questions.length > 0 && (
        <section className="aud-step">
          <h2 className="aud-step-title">A few more questions</h2>
          {source.questions.map((q) => (
            <Question key={q.questionId} q={q} value={answers[q.questionId] ?? []} onChange={(v) => setAnswers({ ...answers, [q.questionId]: v })} />
          ))}
        </section>
      )}

      {slotDays.length > 0 && (
        <section className="aud-step">
          <h2 className="aud-step-title">{props.door ? "Time" : "Pick a time"}</h2>
          {slotDays.map(([day, slots]) => (
            <div key={day} className="aud-slot-day">
              <div className="aud-month-name">{longDate(day)}</div>
              <div className="aud-slots">
                {slots.map((s) => {
                  const left = s.capacity - (s.taken ?? 0);
                  const mine = s.slotId === initial.slotId;
                  const full = left <= 0 && !mine;
                  return (
                    <button
                      key={s.slotId}
                      type="button"
                      className="aud-slot"
                      aria-pressed={slotId === s.slotId}
                      disabled={full && !props.door}
                      onClick={() => setSlotId(slotId === s.slotId && props.door ? undefined : s.slotId)}
                    >
                      <strong>{time12(s.start)}</strong>
                      <span>{full ? "Full" : s.capacity > 1 ? `${left} of ${s.capacity} left` : "Open"}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </section>
      )}

      {/* People never see this; form-filling bots do. */}
      <input className="aud-trap" tabIndex={-1} autoComplete="off" aria-hidden="true" value={website} onChange={(e) => setWebsite(e.target.value)} name="website" />

      <FormError error={error} />
      <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={busy}>
        {busy ? "Saving..." : props.submitLabel}
      </button>
    </form>
  );
}

function Question(props: { q: AuditionQuestion; value: string[]; onChange: (v: string[]) => void }) {
  const { q, value, onChange } = props;
  const label = (
    <>
      {q.label}
      {!q.required && <span className="hint"> Optional</span>}
      {q.help && <span className="hint">{q.help}</span>}
    </>
  );
  if (q.kind === "short" || q.kind === "paragraph") {
    return (
      <label className="field">
        {label}
        {q.kind === "short" ? (
          <input value={value[0] ?? ""} onChange={(e) => onChange([e.target.value])} required={q.required} maxLength={200} />
        ) : (
          <textarea value={value[0] ?? ""} onChange={(e) => onChange([e.target.value])} required={q.required} maxLength={2000} />
        )}
      </label>
    );
  }
  const options = q.kind === "yesno" ? ["Yes", "No"] : (q.options ?? []);
  const many = q.kind === "many";
  return (
    <fieldset className="aud-q">
      <legend className="field">{label}</legend>
      <div className="chips">
        {options.map((o) => (
          <button
            key={o}
            type="button"
            className="chip chip-lg"
            aria-pressed={value.includes(o)}
            onClick={() => onChange(many ? (value.includes(o) ? value.filter((x) => x !== o) : [...value, o]) : value[0] === o ? [] : [o])}
          >
            {o}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

export function slotLabel(s: SlotView | undefined | null): string {
  return s ? `${shortDate(s.date)}, ${time12(s.start)}` : "No time";
}
