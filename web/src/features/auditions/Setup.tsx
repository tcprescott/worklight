import { useState } from "react";
import { shortDate, time12 } from "../../lib/dates";
import { FormError, Icon } from "../../ui";
import { auditionsApi, type QuestionBody, type QuestionKind } from "./api";
import type { BoardProps } from "./AuditionsPage";

const KINDS: [QuestionKind, string][] = [
  ["short", "Short answer"],
  ["paragraph", "Paragraph"],
  ["yesno", "Yes / no"],
  ["one", "Pick one"],
  ["many", "Pick several"],
];

/** The sign-up form: open or closed, the link, audition times, and the director's own questions. */
export function SetupView(props: BoardProps) {
  const { board, showId } = props;
  const [intro, setIntro] = useState(board.intro ?? "");
  const [location, setLocation] = useState(board.location ?? "");
  const [cbWhen, setCbWhen] = useState(board.callbackWhen ?? "");
  const [cbNote, setCbNote] = useState(board.callbackNote ?? "");
  const [questions, setQuestions] = useState<QuestionBody[]>(board.questions.map((q) => ({ ...q, options: q.options ?? [] })));
  const [error, setError] = useState<string>();
  const [dirty, setDirty] = useState(false);

  const run = async (work: () => Promise<typeof board>, done?: string) => {
    try {
      props.replace(await work());
      setError(undefined);
      if (done) props.toast(done);
    } catch (err) {
      setError((err as Error).message);
    }
  };
  const saveAll = () =>
    run(async () => {
      const b = await auditionsApi.setup(showId, {
        intro: intro || null,
        location: location || null,
        callbackWhen: cbWhen || null,
        callbackNote: cbNote || null,
        questions: questions.map((q) => ({ ...q, options: q.kind === "one" || q.kind === "many" ? (q.options ?? []).filter((o) => o.trim()) : [] })),
      });
      setDirty(false);
      setQuestions(b.questions.map((q) => ({ ...q, options: q.options ?? [] })));
      return b;
    }, "Saved");
  const edit = <T,>(set: (v: T) => void) => (v: T) => {
    set(v);
    setDirty(true);
  };
  const setQ = (i: number, patch: Partial<QuestionBody>) => {
    setQuestions(questions.map((q, j) => (j === i ? { ...q, ...patch } : q)));
    setDirty(true);
  };
  const move = (i: number, by: number) => {
    const next = [...questions];
    const [q] = next.splice(i, 1);
    next.splice(i + by, 0, q!);
    setQuestions(next);
    setDirty(true);
  };

  return (
    <div className="aud-setup">
      <section className="aud-card">
        <div className="aud-card-head">
          <h2>Sign-ups are {board.open ? "open" : "closed"}</h2>
          <button
            type="button"
            className={board.open ? "btn" : "btn btn-primary"}
            onClick={() => void run(() => auditionsApi.setup(showId, { open: !board.open }), board.open ? "Sign-ups closed" : "Sign-ups open")}
          >
            {board.open ? "Close sign-ups" : "Open sign-ups"}
          </button>
        </div>
        <div className="aud-link">
          <input className="input" readOnly value={board.link} onFocus={(e) => e.target.select()} aria-label="Sign-up link" />
          <button
            type="button"
            className="btn"
            onClick={() => {
              void navigator.clipboard?.writeText(board.link);
              props.toast("Link copied");
            }}
          >
            Copy link
          </button>
        </div>
        <p className="aud-hint">
          Anyone with this link can sign up; no account needed. Put it on your audition notice.{" "}
          <button type="button" className="aud-linkish" onClick={() => void run(() => auditionsApi.newLink(showId), "New link made; the old one no longer works")}>
            Make a new link
          </button>
        </p>
      </section>

      <section className="aud-card">
        <h2>Audition times</h2>
        <SlotList {...props} />
      </section>

      <section className="aud-card">
        <h2>On the form</h2>
        <label className="field">
          Where <span className="hint">Shown on the form and in confirmation emails.</span>
          <input value={location} onChange={(e) => edit(setLocation)(e.target.value)} maxLength={200} placeholder="Community Hall, 210 Elm St" />
        </label>
        <label className="field">
          Note at the top <span className="hint">What to prepare, what to wear.</span>
          <textarea value={intro} onChange={(e) => edit(setIntro)(e.target.value)} maxLength={2000} />
        </label>
        <p className="aud-hint">
          Everyone is asked for their name, email, phone, whether they're under 18 (with a parent or guardian), which parts they want, and which
          rehearsal nights they can't make. Add your own questions below.
        </p>
        {questions.map((q, i) => (
          <div key={q.questionId ?? `new-${i}`} className="aud-qedit">
            <div className="aud-qedit-row">
              <input className="input" value={q.label} onChange={(e) => setQ(i, { label: e.target.value })} placeholder="Question" maxLength={200} aria-label="Question" />
              <select className="input" value={q.kind} onChange={(e) => setQ(i, { kind: e.target.value as QuestionKind })} aria-label="Kind of answer">
                {KINDS.map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            {(q.kind === "one" || q.kind === "many") && (
              <input
                className="input"
                value={(q.options ?? []).join(", ")}
                onChange={(e) => setQ(i, { options: e.target.value.split(",").map((o) => o.trimStart()) })}
                placeholder="Choices, separated by commas"
                aria-label="Choices"
              />
            )}
            <input className="input" value={q.help ?? ""} onChange={(e) => setQ(i, { help: e.target.value || null })} placeholder="Help text (optional)" aria-label="Help text" />
            <div className="aud-qedit-row">
              <label className="aud-check">
                <input type="checkbox" checked={!!q.required} onChange={(e) => setQ(i, { required: e.target.checked })} />
                <span>Required</span>
              </label>
              <span className="aud-qedit-tools">
                <button type="button" className="btn btn-sm" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Move up">
                  <Icon name="up" size={16} />
                </button>
                <button type="button" className="btn btn-sm" disabled={i === questions.length - 1} onClick={() => move(i, 1)} aria-label="Move down">
                  <Icon name="down" size={16} />
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => {
                    setQuestions(questions.filter((_, j) => j !== i));
                    setDirty(true);
                  }}
                  aria-label="Remove question"
                >
                  <Icon name="trash" size={16} />
                </button>
              </span>
            </div>
          </div>
        ))}
        <button
          type="button"
          className="btn btn-dashed"
          onClick={() => {
            setQuestions([...questions, { label: "", kind: "short", required: false, options: [] }]);
            setDirty(true);
          }}
        >
          <Icon name="plus" /> Add a question
        </button>
      </section>

      <section className="aud-card">
        <h2>Callbacks</h2>
        <label className="field">
          When and where
          <input value={cbWhen} onChange={(e) => edit(setCbWhen)(e.target.value)} maxLength={300} placeholder="Sunday Dec 13, 2 PM, Community Hall" />
        </label>
        <label className="field">
          What to prepare <span className="hint">Optional</span>
          <textarea value={cbNote} onChange={(e) => edit(setCbNote)(e.target.value)} maxLength={2000} />
        </label>
      </section>

      <FormError error={error} />
      {dirty && (
        <div className="aud-save">
          <span>Unsaved changes</span>
          <button type="button" className="btn btn-primary" onClick={() => void saveAll()}>
            Save changes
          </button>
        </div>
      )}
    </div>
  );
}

function SlotList(props: BoardProps) {
  const { board, showId } = props;
  const [date, setDate] = useState("");
  const [start, setStart] = useState("10:00");
  const [count, setCount] = useState("6");
  const [every, setEvery] = useState("30");
  const [cap, setCap] = useState("1");
  const [error, setError] = useState<string>();
  const days = [...new Set(board.slots.map((s) => s.date))];
  const add = async () => {
    try {
      props.replace(
        await auditionsApi.addSlots(showId, {
          date,
          start,
          count: Number(count) || 1,
          everyMinutes: Number(every) || 30,
          capacity: Number(cap) || 1,
        }),
      );
      setError(undefined);
    } catch (err) {
      setError((err as Error).message);
    }
  };
  return (
    <>
      {days.map((d) => (
        <div key={d} className="aud-slot-edit">
          <div className="aud-month-name">{shortDate(d)}</div>
          <div className="chips">
            {board.slots
              .filter((s) => s.date === d)
              .map((s) => (
                <span key={s.slotId} className="chip">
                  {time12(s.start)} · {s.taken ?? 0}/{s.capacity}
                  <button
                    type="button"
                    className="aud-x"
                    aria-label={`Remove ${time12(s.start)}`}
                    onClick={async () => {
                      try {
                        props.replace(await auditionsApi.deleteSlot(showId, s.slotId));
                      } catch (err) {
                        props.toast((err as Error).message);
                      }
                    }}
                  >
                    <Icon name="x" size={14} />
                  </button>
                </span>
              ))}
          </div>
        </div>
      ))}
      <div className="aud-slot-form">
        <label className="field">
          Date
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label className="field">
          First time
          <input type="time" value={start} onChange={(e) => setStart(e.target.value)} />
        </label>
        <label className="field">
          How many
          <input inputMode="numeric" value={count} onChange={(e) => setCount(e.target.value.replace(/\D/g, ""))} />
        </label>
        <label className="field">
          Minutes apart
          <input inputMode="numeric" value={every} onChange={(e) => setEvery(e.target.value.replace(/\D/g, ""))} />
        </label>
        <label className="field">
          People each
          <input inputMode="numeric" value={cap} onChange={(e) => setCap(e.target.value.replace(/\D/g, ""))} />
        </label>
      </div>
      <FormError error={error} />
      <button type="button" className="btn" disabled={!date || !start} onClick={() => void add()}>
        <Icon name="plus" /> Add times
      </button>
    </>
  );
}
