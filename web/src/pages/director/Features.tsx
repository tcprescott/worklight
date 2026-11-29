import { useState } from "react";
import { api } from "../../api";
import { Link } from "../../router";
import { useSession } from "../../session";
import { CompanyShell } from "../../shell";
import type { FeatureSwitch } from "../../types";
import { ErrorView, FormError, Loading, useToast } from "../../ui";
import { useAsync } from "../../useAsync";
import "./features.css";

/**
 * Company admins pick which optional features the company uses. Scheduling, conflicts, the breakdown,
 * reminders, the callboard, contacts, attendance, reports, sign-in and safety are always on.
 */
export function Features(props: { theaterId: string }) {
  const theater = useAsync(() => api.theater(props.theaterId), [props.theaterId]);
  const switches = useAsync(() => api.featureSwitches(props.theaterId), [props.theaterId]);
  const { reload: reloadSession } = useSession();
  const [busy, setBusy] = useState<string>();
  const [error, setError] = useState<string>();
  const [toast, showToast] = useToast();

  const failed = theater.error ?? switches.error;
  if (failed)
    return (
      <CompanyShell>
        <ErrorView message={failed} />
      </CompanyShell>
    );
  if (!switches.data || !theater.data)
    return (
      <CompanyShell>
        <Loading />
      </CompanyShell>
    );

  const flip = async (s: FeatureSwitch) => {
    setError(undefined);
    setBusy(s.name);
    try {
      switches.setData(await api.setFeatureSwitches(props.theaterId, { [s.name]: !s.on }));
      // Tabs and cards across the app follow the company's switches, which come with the session.
      await reloadSession();
      showToast(s.on ? `${s.label} switched off. Its data is kept for when you turn it back on.` : `${s.label} switched on.`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(undefined);
    }
  };

  const features = switches.data.filter((s) => s.group === "feature");
  const advanced = switches.data.filter((s) => s.group === "advanced");

  return (
    <CompanyShell context={theater.data.theater.name}>
      <main className="page feat-page">
        <div className="feat-head">
          <Link to={`/c/${props.theaterId}`} className="small">
            ← Company home
          </Link>
          <span className="kicker">Features</span>
          <h1 className="title-md">What your company uses</h1>
          <p className="lede">
            Scheduling, conflicts, the breakdown, reminders, the callboard, contacts, attendance, reports, sign-in and safety info are
            always on. Turn on the extras your shows need. Switching one off hides it for every show in the company; nothing is
            deleted, and it all comes back when you switch it on again.
          </p>
        </div>

        <SwitchList title="Features" items={features} busy={busy} onFlip={flip} />
        <SwitchList
          title="Advanced"
          sub="For companies with someone technical. Leave these off if you're not sure."
          items={advanced}
          busy={busy}
          onFlip={flip}
        />
        <FormError error={error} />
      </main>
      {toast}
    </CompanyShell>
  );
}

function SwitchList(props: {
  title: string;
  sub?: string;
  items: FeatureSwitch[];
  busy?: string;
  onFlip: (s: FeatureSwitch) => void;
}) {
  if (props.items.length === 0) return null;
  return (
    <section className="feat-group" aria-label={props.title}>
      <h2 className="caps feat-group-title">{props.title}</h2>
      {props.sub && <p className="small muted feat-group-sub">{props.sub}</p>}
      <div className="feat-list">
        {props.items.map((s) => {
          const locked = !s.available;
          return (
            <label key={s.name} className={`feat-row${locked ? " locked" : ""}`}>
              <span className="feat-text">
                <strong>
                  {s.label}
                  {locked && <span className="feat-badge">Not in your plan</span>}
                </strong>
                <span>{s.hint}</span>
              </span>
              <span className={`feat-state${s.on ? " on" : ""}`} aria-hidden="true">
                {s.on ? "On" : "Off"}
              </span>
              <input
                type="checkbox"
                role="switch"
                className="feat-switch"
                checked={s.on}
                disabled={locked || props.busy === s.name}
                aria-label={s.label}
                onChange={() => props.onFlip(s)}
              />
            </label>
          );
        })}
      </div>
    </section>
  );
}
