import { useState } from "react";
import { longDate } from "../../lib/dates";
import { Link } from "../../router";
import { Dialog, FormError } from "../../ui";
import { auditionsApi, type AuditionerView, type AuditionRole } from "./api";
import { ConflictCount, Stars, type BoardProps } from "./AuditionsPage";

type Mode = "callbacks" | "cast";

/** Callbacks and casting, role by role: tap a name under a part to call them back for it, or cast them. */
export function CastingView(props: BoardProps) {
  const { board, showId } = props;
  const [mode, setMode] = useState<Mode>(board.people.some((p) => p.castCharIds?.length) ? "cast" : "callbacks");
  const [adding, setAdding] = useState<AuditionRole>();
  const [posting, setPosting] = useState(false);
  const people = board.people.filter((p) => !p.cancelled);
  const castOf = (charId: string) => people.filter((p) => p.castCharIds?.includes(charId));
  const filled = board.roles.filter((r) => castOf(r.charId).length > 0 || (r.castNames?.length ?? 0) > 0).length;
  const callbacks = people.filter((p) => p.callback);
  const unsent = callbacks.filter((p) => !p.callbackSentAt);
  const toPost = people.filter((p) => p.castCharIds?.length && !p.invitedUserId);
  const doubled = new Set(
    people.filter((p) => (p.castCharIds ?? []).filter((c) => !board.roles.find((r) => r.charId === c)?.ensemble).length > 1).map((p) => p.personId),
  );

  const change = async (p: AuditionerView, role: AuditionRole) => {
    try {
      if (mode === "cast") {
        const has = p.castCharIds?.includes(role.charId);
        const next = has ? (p.castCharIds ?? []).filter((c) => c !== role.charId) : [...(p.castCharIds ?? []), role.charId];
        props.replacePerson(await auditionsApi.update(showId, p.personId, { castCharIds: next }));
      } else {
        const reading = p.callback && (p.callbackCharIds?.length ? p.callbackCharIds : p.charIds ?? []).includes(role.charId);
        const base = p.callbackCharIds?.length ? p.callbackCharIds : p.callback ? (p.charIds ?? []) : [];
        const next = reading ? base.filter((c) => c !== role.charId) : [...base, role.charId];
        props.replacePerson(await auditionsApi.update(showId, p.personId, { callback: next.length > 0, callbackCharIds: next }));
      }
    } catch (err) {
      props.toast((err as Error).message);
    }
  };

  const sendCallbacks = async () => {
    try {
      const sent = await auditionsApi.sendCallbacks(showId);
      props.toast(sent.sent === 1 ? "Sent 1 callback email" : `Sent ${sent.sent} callback emails`);
      props.replace(await auditionsApi.board(showId));
    } catch (err) {
      props.toast((err as Error).message);
    }
  };

  return (
    <>
      <div className="aud-mode" role="group" aria-label="Building">
        <button type="button" className="chip chip-lg" aria-pressed={mode === "callbacks"} onClick={() => setMode("callbacks")}>
          Callback list · {callbacks.length}
        </button>
        <button type="button" className="chip chip-lg" aria-pressed={mode === "cast"} onClick={() => setMode("cast")}>
          Cast list · {filled} of {board.roles.length} parts
        </button>
      </div>

      {board.roles.length === 0 ? (
        <div className="empty">
          <strong>No parts yet</strong>
          <span>Add the show's characters on the Breakdown page; they're the parts people audition for.</span>
          <Link to={`/shows/${showId}/breakdown`} className="btn">
            Open Breakdown
          </Link>
        </div>
      ) : (
        <div className="aud-roles">
          {board.roles.map((role) => {
            const wants = people.filter(
              (p) =>
                p.charIds?.includes(role.charId) ||
                p.castCharIds?.includes(role.charId) ||
                p.callbackCharIds?.includes(role.charId),
            );
            wants.sort((a, b) => Number(b.callback) - Number(a.callback) || (b.stars ?? 0) - (a.stars ?? 0) || a.name.localeCompare(b.name));
            const cast = castOf(role.charId);
            const already = role.castNames ?? [];
            const state = cast.length || already.length ? (role.ensemble ? `${cast.length + already.length} cast` : "Cast") : "Open";
            return (
              <section key={role.charId} className="aud-role" aria-label={role.name}>
                <div className="aud-role-head">
                  <strong>{role.name}</strong>
                  <span className={`aud-pill${state === "Open" ? "" : " here"}`}>{state}</span>
                </div>
                {already.length > 0 && <div className="aud-hint">In the show: {already.join(", ")}</div>}
                <div className="chips">
                  {wants.map((p) => {
                    const on =
                      mode === "cast"
                        ? !!p.castCharIds?.includes(role.charId)
                        : !!p.callback && (p.callbackCharIds?.length ? p.callbackCharIds : p.charIds ?? []).includes(role.charId);
                    return (
                      <button
                        key={p.personId}
                        type="button"
                        className={`chip aud-cand${doubled.has(p.personId) && on && mode === "cast" ? " warn" : ""}`}
                        aria-pressed={on}
                        disabled={mode === "cast" && !!p.invitedUserId}
                        onClick={() => void change(p, role)}
                        title={p.invitedUserId ? "Already invited to the show" : undefined}
                      >
                        {p.name}
                        <Stars value={p.stars ?? 0} />
                        {mode === "cast" && p.callback && !on && <span className="aud-cb-tag">CB</span>}
                        {p.minor && <span className="aud-cb-tag">{p.age ?? "<18"}</span>}
                      </button>
                    );
                  })}
                  <button type="button" className="chip chip-dashed" onClick={() => setAdding(role)}>
                    + Someone else
                  </button>
                </div>
                {wants
                  .filter((p) => (mode === "cast" ? p.castCharIds?.includes(role.charId) : p.callback))
                  .filter((p) => (p.conflictDates?.length ?? 0) > 0)
                  .slice(0, 3)
                  .map((p) => (
                    <div key={p.personId} className="aud-hint">
                      {p.name}: <ConflictCount p={p} board={board} />
                    </div>
                  ))}
              </section>
            );
          })}
        </div>
      )}

      {mode === "callbacks" ? (
        <div className="aud-foot">
          <div>
            {board.callbackWhen ? (
              <span>
                Callbacks: <strong>{board.callbackWhen}</strong>
              </span>
            ) : (
              <span className="aud-warn">Say when callbacks are before sending.</span>
            )}{" "}
            <Link to={`/shows/${showId}/auditions/setup`}>Edit</Link>
          </div>
          <button type="button" className="btn btn-primary" disabled={!unsent.length || !board.callbackWhen} onClick={() => void sendCallbacks()}>
            {unsent.length ? `Email ${unsent.length} callback${unsent.length > 1 ? "s" : ""}` : callbacks.length ? "Callbacks sent" : "Email callbacks"}
          </button>
        </div>
      ) : (
        <div className="aud-foot">
          <span>
            {board.castPostedAt
              ? `Cast list posted ${longDate(board.castPostedAt.slice(0, 10))}.`
              : `${toPost.length} ${toPost.length === 1 ? "person" : "people"} cast.`}
            {doubled.size > 0 && <span className="aud-warn"> {doubled.size} cast in more than one part.</span>}
          </span>
          <button type="button" className="btn btn-primary" disabled={!toPost.length} onClick={() => setPosting(true)}>
            Post cast list
          </button>
        </div>
      )}

      {adding && (
        <Dialog title={`${mode === "cast" ? "Cast" : "Call back"} for ${adding.name}`} onClose={() => setAdding(undefined)}>
          <div className="aud-pick">
            {people
              .filter((p) => !p.charIds?.includes(adding.charId))
              .map((p) => (
                <button
                  key={p.personId}
                  type="button"
                  className="aud-pick-row"
                  onClick={() => {
                    void change(p, adding);
                    setAdding(undefined);
                  }}
                >
                  <strong>{p.name}</strong>
                  <span>{p.anyRole ? "Any part" : ""}</span>
                  <Stars value={p.stars ?? 0} />
                </button>
              ))}
          </div>
        </Dialog>
      )}
      {posting && <PostDialog {...props} toPost={toPost} onClose={() => setPosting(false)} />}
    </>
  );
}

function PostDialog(props: BoardProps & { toPost: AuditionerView[]; onClose: () => void }) {
  const { board } = props;
  const [thank, setThank] = useState(true);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const names = new Map(board.roles.map((r) => [r.charId, r.name]));
  const others = board.people.filter((p) => !p.cancelled && !p.castCharIds?.length && !p.invitedUserId && !p.thankedAt).length;
  return (
    <Dialog title="Post the cast list" onClose={props.onClose}>
      <p>Each person gets an invite to the show with their part, and the nights they said they can't make go into their conflicts.</p>
      <ul className="aud-post-list">
        {props.toPost.map((p) => (
          <li key={p.personId}>
            <strong>{p.name}</strong> as {(p.castCharIds ?? []).map((c) => names.get(c)).join(", ")}
          </li>
        ))}
      </ul>
      {others > 0 && (
        <label className="aud-check">
          <input type="checkbox" checked={thank} onChange={(e) => setThank(e.target.checked)} />
          <span>
            Email the other {others} a "thanks for auditioning"
          </span>
        </label>
      )}
      <FormError error={error} />
      <div className="row">
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              const sent = await auditionsApi.postCast(props.showId, thank && others > 0);
              props.replace(await auditionsApi.board(props.showId));
              props.toast(`Invited ${sent.sent} to the show`);
              for (const s of sent.skipped ?? []) props.toast(s);
              props.onClose();
            } catch (err) {
              setError((err as Error).message);
              setBusy(false);
            }
          }}
        >
          {busy ? "Sending..." : `Invite ${props.toPost.length}`}
        </button>
        <button type="button" className="btn" onClick={props.onClose}>
          Not yet
        </button>
      </div>
    </Dialog>
  );
}
