import { useCallback, useEffect, useMemo, useState } from "react";
import type { ShowPageProps } from "../../App";
import { Link } from "../../router";
import { ErrorView, Loading } from "../../ui";
import { promptBookApi, stepName, steps, type PromptBook } from "./api";
import { DeptTag } from "./PromptBook";
import "./promptbook.css";

const AHEAD = 4;

function savedStep(key: string): number {
  try {
    return Number(localStorage.getItem(key) ?? 0) || 0;
  } catch {
    return 0;
  }
}

/**
 * Calling the show: the cue you're standing by fills the screen, one big GO moves on. Dark, so it doesn't
 * glow backstage. Where you are is kept on this device only.
 */
export function CallingPage(props: ShowPageProps) {
  const showId = props.view.show.showId;
  const key = `pp-calling-${showId}`;
  const [book, setBook] = useState<PromptBook>();
  const [error, setError] = useState<string>();
  const [at, setAt] = useState(() => savedStep(key));
  const [jumping, setJumping] = useState(false);

  const load = useCallback(async () => {
    try {
      setBook(await promptBookApi.book(showId));
      setError(undefined);
    } catch (err) {
      setError((err as Error).message);
    }
  }, [showId]);
  useEffect(() => void load(), [load]);

  const list = useMemo(() => steps(book?.cues ?? []), [book]);
  const sceneOf = useMemo(() => new Map((book?.scenes ?? []).map((s) => [s.sceneId, s])), [book]);
  const index = Math.min(Math.max(at, 0), list.length);

  const goTo = useCallback(
    (i: number) => {
      const next = Math.min(Math.max(i, 0), list.length);
      setAt(next);
      try {
        localStorage.setItem(key, String(next));
      } catch {
        // Fine: it just won't remember the place.
      }
    },
    [key, list.length],
  );

  // Space or Enter calls GO, Backspace or the left arrow steps back (a keyboard or a page-turner pedal).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (jumping) return;
      if (e.key === " " || e.key === "Enter" || e.key === "ArrowRight" || e.key === "PageDown") {
        e.preventDefault();
        goTo(index + 1);
      } else if (e.key === "Backspace" || e.key === "ArrowLeft" || e.key === "PageUp") {
        e.preventDefault();
        goTo(index - 1);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [goTo, index, jumping]);

  // Keep the screen awake while calling, where the browser allows it.
  useEffect(() => {
    type Lock = { release: () => Promise<void> };
    const wake = (navigator as Navigator & { wakeLock?: { request: (t: "screen") => Promise<Lock> } }).wakeLock;
    if (!wake) return;
    let lock: Lock | undefined;
    let live = true;
    const take = () => {
      if (document.visibilityState === "visible")
        wake.request("screen").then(
          (l) => (live ? (lock = l) : void l.release()),
          () => undefined,
        );
    };
    take();
    document.addEventListener("visibilitychange", take);
    return () => {
      live = false;
      document.removeEventListener("visibilitychange", take);
      void lock?.release();
    };
  }, []);

  if (error && !book)
    return (
      <div className="pb-call">
        <ErrorView message={error} onRetry={() => void load()} />
      </div>
    );
  if (!book)
    return (
      <div className="pb-call">
        <Loading />
      </div>
    );

  const step = list[index];
  const first = step?.cues[0];
  const scene = first?.sceneId ? sceneOf.get(first.sceneId) : undefined;
  const ahead = list.slice(index + 1, index + 1 + AHEAD);

  return (
    <div className="pb-call">
      <header className="pb-call-top">
        <Link to={`/shows/${showId}/cues`} className="pb-call-exit">
          ✕ Done
        </Link>
        <span>
          {props.view.show.name}
          {scene && <b> · {scene.number}</b>}
        </span>
        <span>{first?.page ? `p. ${first.page}` : ""}</span>
      </header>

      {list.length === 0 ? (
        <div className="pb-call-body">
          <p className="pb-call-end">No cues in the prompt book yet.</p>
        </div>
      ) : !step ? (
        <div className="pb-call-body">
          <div className="pb-call-next pb-call-done">
            <span className="pb-k">End of the cue list</span>
            <span className="pb-call-num">That's the show</span>
          </div>
          <div className="pb-call-row">
            <button type="button" className="pb-call-ghost" onClick={() => goTo(index - 1)}>
              ◀ Back
            </button>
            <button type="button" className="pb-call-ghost" onClick={() => goTo(0)}>
              Start over
            </button>
          </div>
        </div>
      ) : (
        <div className="pb-call-body">
          <section className="pb-call-next" aria-live="polite">
            <span className="pb-k">
              Standing by · {index + 1} of {list.length}
            </span>
            <div className="pb-call-num">
              {step.cues.map((c) => (
                <span key={c.cueId}>
                  <DeptTag dept={c.dept} /> {c.number}
                </span>
              ))}
            </div>
            {first?.line && <div className="pb-call-line">{first.line}</div>}
            {step.cues.map((c) =>
              c.action || c.note ? (
                <div key={c.cueId} className="pb-call-what">
                  {step.cues.length > 1 && <b>{c.number}: </b>}
                  {[c.action, c.note].filter(Boolean).join(" · ")}
                </div>
              ) : null,
            )}
          </section>
          <button type="button" className="pb-call-go" onClick={() => goTo(index + 1)}>
            GO {stepName(step)}
          </button>
          {ahead.length > 0 && (
            <section className="pb-call-ahead" aria-label="Coming up">
              <span className="pb-k">Coming up</span>
              {ahead.map((s, i) => (
                <div key={i} className="pb-call-ahead-row">
                  {s.cues.map((c) => (
                    <span key={c.cueId}>
                      <DeptTag dept={c.dept} /> <b>{c.number}</b>
                    </span>
                  ))}
                  <span className="pb-call-ahead-what">
                    {s.cues[0]?.page ? `p. ${s.cues[0].page} · ` : ""}
                    {s.cues[0]?.line ?? s.cues[0]?.action ?? ""}
                  </span>
                </div>
              ))}
            </section>
          )}
          <div className="pb-call-row">
            <button type="button" className="pb-call-ghost" onClick={() => goTo(index - 1)} disabled={index === 0}>
              ◀ Back
            </button>
            <button type="button" className="pb-call-ghost" onClick={() => setJumping(true)}>
              Jump to cue
            </button>
          </div>
        </div>
      )}

      {jumping && (
        <div className="pb-call-jump" role="dialog" aria-modal="true" aria-label="Jump to a cue">
          <div className="pb-call-jump-head">
            <span className="pb-k">Jump to a cue</span>
            <button type="button" className="pb-call-ghost" onClick={() => setJumping(false)}>
              Close
            </button>
          </div>
          <div className="pb-call-jump-list">
            {list.map((s, i) => (
              <button
                key={i}
                type="button"
                className={i === index ? "pb-call-jump-row now" : "pb-call-jump-row"}
                onClick={() => {
                  goTo(i);
                  setJumping(false);
                }}
              >
                <span className="pb-call-jump-page">{s.cues[0]?.page ? `p. ${s.cues[0].page}` : ""}</span>
                <span>
                  {s.cues.map((c) => (
                    <span key={c.cueId}>
                      <DeptTag dept={c.dept} /> <b>{c.number}</b>{" "}
                    </span>
                  ))}
                  <span className="pb-call-ahead-what">{s.cues[0]?.line ?? s.cues[0]?.action ?? ""}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
