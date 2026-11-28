import { useEffect, useState } from "react";
import { shortDate, todayIso } from "../../lib/dates";
import { Link } from "../../router";
import { readinessApi, type CallGoals, type ReadinessBoard } from "./api";
import "./readiness.css";

/** On My calls: the actor's off-book dates, and the goals for their next call that has some. */
export function MyReadinessCard(props: { showId: string }) {
  const [board, setBoard] = useState<ReadinessBoard>();
  const [goals, setGoals] = useState<CallGoals>();

  useEffect(() => {
    let live = true;
    readinessApi
      .board(props.showId)
      .then(async (b) => {
        if (!live) return;
        setBoard(b);
        const next = (b.calls ?? []).find((c) => c.date >= todayIso() && (c.goalCount ?? 0) > 0);
        if (next) {
          const g = await readinessApi.goals(props.showId, next.callId);
          if (live) setGoals(g);
        }
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [props.showId]);

  const mine = board?.myOffBook ?? [];
  if (!board || (mine.length === 0 && !goals)) return null;
  const call = goals && board.calls?.find((c) => c.callId === goals.callId);

  return (
    <>
      <div className="actor-section-head">
        <h2>Where we are</h2>
        <Link to={`/shows/${props.showId}/readiness`} className="small">
          Whole show
        </Link>
      </div>
      <div className="actor-section">
        {mine.length > 0 && (
          <div className="rd-mine">
            {mine.map((m, i) => (
              <div key={m.date} className="rd-mile">
                <span>
                  <strong>{i === 0 ? "Off-book for " : "Then "}</strong>
                  {m.labels.map((l) => l.split(" ")[0]).join(", ")}
                </span>
                <span className={`rd-pill rd-pill-${m.state}`}>{shortDate(m.date)}</span>
              </div>
            ))}
          </div>
        )}
        {goals && call && (
          <div className="rd-card">
            <div className="rd-sec">
              <span>{call.date === todayIso() ? "Tonight's goals" : `Goals for ${shortDate(call.date)}`}</span>
              <span>
                {goals.goals.filter((g) => g.doneAt).length} / {goals.goals.length}
              </span>
            </div>
            {goals.goals.map((g) => (
              <div key={g.goalId} className={g.doneAt ? "rd-goal done" : "rd-goal"}>
                <span className="rd-goal-mark" aria-hidden="true">
                  {g.doneAt ? "✓" : "·"}
                </span>
                <div className="rd-goal-body">
                  <span className="rd-goal-text">{g.text}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  );
}
