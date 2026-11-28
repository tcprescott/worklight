import { useState } from "react";
import { useSession } from "../../session";
import { FormError } from "../../ui";
import { telemetryApi } from "./api";

/** The notice about usage telemetry, and the switch to turn it off (lib/telemetry.ts). */
export function UsageCard(props: { onSaved: (message: string) => void }) {
  const { me, reload } = useSession();
  const [on, setOn] = useState(me.user.analytics !== false);
  const [error, setError] = useState<string>();

  async function toggle() {
    const next = !on;
    setOn(next);
    setError(undefined);
    try {
      await telemetryApi.updateAnalytics(next);
      await reload();
      props.onSaved(next ? "Usage data on" : "Usage data off");
    } catch (err) {
      setOn(on);
      setError((err as Error).message);
    }
  }

  return (
    <div className="card stack">
      <div className="stack-sm">
        <h2 className="title-sm">Usage data</h2>
        <p className="small muted">
          To learn what to improve, Places, Please records which screens you open and which features you use, such as publishing a
          schedule or saving conflicts. It's tied to your account but never includes what you type, or your contact or safety
          details. It stays in Places, Please's own systems, isn't shared or sold, and is deleted after 90 days.
          Places, Please also keeps a basic log of requests to run and fix the service, even with this off.
        </p>
      </div>
      <label className="acct-pref">
        <span>
          <strong>Share usage data</strong>
          <span>Which screens and features you use</span>
        </span>
        <input type="checkbox" checked={on} onChange={() => void toggle()} aria-label="Share usage data" />
      </label>
      <FormError error={error} />
    </div>
  );
}
