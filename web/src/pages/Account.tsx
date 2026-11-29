import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useSession } from "../session";
import { signOut } from "../auth";
import { Link, navigate } from "../router";
import { CompanyShell } from "../shell";
import { Dialog, FormError, useToast } from "../ui";
import type { NotifyPrefs, PushDevice } from "../types";
import { pushAvailable, pushBlocked, pushSupport, thisDeviceId, turnOffPush, turnOnPush } from "../lib/push";
import { CalendarLinks } from "./actor/CalendarLinks";
import { appLockOn, biometryName, turnOffAppLock, turnOnAppLock } from "../lib/appLock";
import { isNative } from "../lib/native";
import { withSlots } from "../features/registry";
import "./actor/actor.css";

export function Account() {
  const { me, reload } = useSession();
  const [name, setName] = useState(me.user.name ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string>();
  const [toast, showToast] = useToast();
  const changed = name.trim() !== (me.user.name ?? "").trim();

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const clean = name.trim();
    if (!clean) return setError("Your name can't be empty.");
    setSaving(true);
    setError(undefined);
    try {
      await api.updateName(clean);
      await reload();
      showToast("Name saved");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <CompanyShell>
      <main className="actor-plain">
        <div className="stack-sm">
          <h1 className="title-md">Name and email</h1>
          <p className="lede">Your name is how directors and cast mates see you on cast lists and call sheets.</p>
        </div>
        <form className="card stack" onSubmit={save}>
          <label className="field">
            Your name
            <input value={name} autoComplete="name" onChange={(e) => setName(e.target.value)} />
          </label>
          <FormError error={error} />
          <div className="actor-save-row">
            <button type="submit" className="btn btn-primary" disabled={saving || !changed}>
              {saving ? "Saving..." : "Save name"}
            </button>
          </div>
        </form>
        {withSlots("accountCards", { onSaved: showToast }, [
          // Feature cards fill in by order: safety info 20, connected apps 50.
          [
            10,
            <div className="card stack">
              <div className="field">
                Email
                <div className="actor-readonly">{me.user.email}</div>
                <span className="hint">
                  This is the address you sign in with and where invites and reminders go. To use another address, ask your director
                  to invite it.
                </span>
              </div>
            </div>,
          ],
          [30, <Notifications onSaved={showToast} />],
          [
            40,
            <div className="card stack">
              <div className="stack-sm">
                <h2 className="title-sm">Calendar</h2>
                <p className="small muted">Every call you're in, for every show, in your own calendar app. It updates on its own.</p>
              </div>
              <CalendarLinks />
            </div>,
          ],
          ...(isNative() ? [[60, <AppLockCard onSaved={showToast} />] as [number, React.ReactNode]] : []),
          [90, <DeleteAccountCard email={me.user.email} />],
        ], me.integrations ? ["integrations"] : [])}
        <p className="small muted legal-links">
          <Link to="/terms">Terms of Use</Link> · <Link to="/privacy">Privacy Policy</Link>
        </p>
      </main>
      {toast}
    </CompanyShell>
  );
}

type Channel = "email" | "push";
const PREF_ROWS: { label: string; hint: string; email: keyof NotifyPrefs; push: keyof NotifyPrefs }[] = [
  { label: "Day-before reminders", hint: "The time, the place, and what to bring", email: "emailReminders", push: "pushReminders" },
  { label: "Schedule changes", hint: "A call you're in moves, changes, or is cancelled", email: "changeEmails", push: "pushChanges" },
  { label: "Callboard notices", hint: "Stage management posts a notice for you", email: "noticeEmails", push: "pushNotices" },
  { label: "Rehearsal reports", hint: "Staff and crew: the nightly report, your department's notes first", email: "reportEmails", push: "pushReports" },
];

/** How each kind of message reaches the person: an Email and a Push column. Each box saves right away. */
function Notifications(props: { onSaved: (message: string) => void }) {
  const { me, reload } = useSession();
  const [prefs, setPrefs] = useState<NotifyPrefs>(me.user.prefs);
  const [error, setError] = useState<string>();
  const push = usePushDevices();
  const pushReady = push.devices.length > 0;

  async function toggle(id: keyof NotifyPrefs, channel: Channel) {
    const next = { ...prefs, [id]: !prefs[id] };
    setPrefs(next);
    setError(undefined);
    try {
      await api.updatePrefs(next);
      await reload();
      props.onSaved(`${channel === "email" ? "Email" : "Push"} ${next[id] ? "on" : "off"}`);
    } catch (err) {
      setPrefs(prefs);
      setError((err as Error).message);
    }
  }

  return (
    <div className="card stack">
      <div className="stack-sm">
        <h2 className="title-sm">Notifications</h2>
        <p className="small muted">
          Pick how each one reaches you. Email goes to {me.user.email}; push goes to the devices you turn it on for. Your calls are always in
          the app either way.
        </p>
      </div>
      <table className="acct-matrix">
        <thead>
          <tr>
            <th scope="col">
              <span className="sr-only">Notification</span>
            </th>
            <th scope="col">Email</th>
            <th scope="col">Push</th>
          </tr>
        </thead>
        <tbody>
          {PREF_ROWS.map((row) => (
            <tr key={row.email}>
              <th scope="row">
                <strong>{row.label}</strong>
                <span>{row.hint}</span>
              </th>
              <td>
                <input
                  type="checkbox"
                  aria-label={`${row.label} by email`}
                  checked={prefs[row.email]}
                  onChange={() => void toggle(row.email, "email")}
                />
              </td>
              <td>
                <input
                  type="checkbox"
                  aria-label={`${row.label} by push`}
                  checked={pushReady && prefs[row.push]}
                  disabled={!pushReady}
                  title={pushReady ? undefined : "Turn on push for a device first"}
                  onChange={() => void toggle(row.push, "push")}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <ThisDevice push={push} onSaved={props.onSaved} />
      <div className="acct-pref off">
        <span>
          <strong>
            Text messages <span className="tag tag-paid">PAID PLAN</span>
          </strong>
          <span>Only for urgent changes</span>
        </span>
        <input type="checkbox" disabled checked={false} aria-label="Text messages, paid plan" />
      </div>
      <FormError error={error} />
    </div>
  );
}

type PushDevices = {
  loaded: boolean;
  publicKey?: string | null;
  // The server can send to the iOS and Android apps.
  native?: boolean;
  devices: PushDevice[];
  // The server's id for this browser's subscription, when it has one.
  thisId?: string;
  refresh: () => Promise<void>;
};

function usePushDevices(): PushDevices {
  const [state, setState] = useState<Omit<PushDevices, "refresh">>({ loaded: false, devices: [] });
  const refresh = useCallback(async () => {
    const [status, thisId] = await Promise.all([api.pushStatus(), thisDeviceId().catch(() => undefined)]);
    setState({ loaded: true, publicKey: status.publicKey, native: status.native, devices: status.devices, thisId });
  }, []);
  useEffect(() => {
    refresh().catch(() => setState((s) => ({ ...s, loaded: true })));
  }, [refresh]);
  return { ...state, refresh };
}

/** Turning push on or off for the phone or computer in hand, plus the person's other devices. */
function ThisDevice(props: { push: PushDevices; onSaved: (message: string) => void }) {
  const { push } = props;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const support = pushSupport();
  const mine = push.devices.find((d) => d.deviceId === push.thisId);
  const others = push.devices.filter((d) => d !== mine);

  async function run(work: () => Promise<unknown>, done: string) {
    setBusy(true);
    setError(undefined);
    try {
      await work();
      props.onSaved(done);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      // Even after a failure: a test to an ended subscription removes the device on the server.
      await push.refresh().catch(() => undefined);
      setBusy(false);
    }
  }

  let body: React.ReactNode;
  if (!push.loaded) body = <span className="muted">Checking...</span>;
  else if (!pushAvailable(push)) body = <span className="muted">Push notifications aren't switched on for Places, Please yet.</span>;
  else if (support === "ios-needs-install")
    body = (
      <p className="acct-device-note">
        On iPhone and iPad, push works once Places, Please is on your Home Screen. In Safari, tap Share, then <strong>Add to Home Screen</strong>,
        open Places, Please from there, and come back to this page.
      </p>
    );
  else if (support === "unsupported") body = <span className="muted">This browser can't show push notifications. Try Chrome, Edge, Firefox, or Safari.</span>;
  else if (mine)
    body = (
      <>
        <span className="acct-device-on">Push is on for this device ({mine.label ?? "this browser"})</span>
        <div className="acct-device-actions">
          <button
            type="button"
            className="btn btn-outline btn-sm"
            disabled={busy}
            onClick={() => void run(async () => {
              const res = await api.testPush(mine.deviceId);
              if (!res.sent) throw new Error("The test didn't go through. Turn push on for this device again and retry.");
            }, "Test sent")}
          >
            Send a test
          </button>
          <button type="button" className="btn btn-outline btn-sm" disabled={busy} onClick={() => void run(() => turnOffPush(mine.deviceId), "Push off for this device")}>
            Turn off
          </button>
        </div>
      </>
    );
  else if (pushBlocked())
    body = <span className="muted">Notifications are blocked for Places, Please in this browser. Allow them in the site settings, then reload.</span>;
  else
    body = (
      <>
        <span className="muted">Not turned on for this device yet.</span>
        <button
          type="button"
          className="btn btn-primary btn-sm"
          disabled={busy}
          onClick={() => void run(() => turnOnPush(push), "Push on for this device")}
        >
          {busy ? "Turning on..." : "Turn on for this device"}
        </button>
      </>
    );

  return (
    <div className="acct-device">
      <span className="acct-device-k">This device</span>
      {body}
      {others.length > 0 && (
        <div className="acct-device-others">
          <span className="acct-device-k">Also getting push</span>
          {others.map((d) => (
            <div key={d.deviceId} className="acct-device-row">
              <span>{d.label ?? "A device"}</span>
              <button
                type="button"
                className="btn btn-outline btn-sm"
                disabled={busy}
                onClick={() => void run(() => api.removePushDevice(d.deviceId), "Device removed")}
              >
                Remove
              </button>
            </div>
          ))}
        </div>
      )}
      <FormError error={error} />
    </div>
  );
}

/** "Unlock with Face ID" in the apps (lib/appLock.ts). Hidden when the phone has no lock of its own. */
function AppLockCard(props: { onSaved: (message: string) => void }) {
  const [method, setMethod] = useState<string | null>();
  const [on, setOn] = useState(appLockOn);
  const [error, setError] = useState<string>();

  useEffect(() => {
    void biometryName().then((name) => setMethod(name ?? null));
  }, []);

  if (method === undefined || method === null) return null;
  const label = method === "passcode" ? "Unlock with your passcode" : `Unlock with ${method}`;

  async function toggle(next: boolean) {
    setError(undefined);
    if (!next) {
      turnOffAppLock();
      setOn(false);
      props.onSaved("App lock off");
    } else if (await turnOnAppLock()) {
      setOn(true);
      props.onSaved("App lock on");
    } else {
      setError("That didn't go through, so app lock is still off.");
    }
  }

  return (
    <div className="card stack">
      <div className="stack-sm">
        <h2 className="title-sm">App lock</h2>
        <p className="small muted">
          Asks for {method === "passcode" ? "your phone's passcode" : method} when you open Places, Please after a few minutes
          away, and hides your schedule in the app switcher. Only on this phone.
        </p>
      </div>
      <label className="check-row">
        <input type="checkbox" checked={on} onChange={(e) => void toggle(e.target.checked)} />
        {label}
      </label>
      <FormError error={error} />
    </div>
  );
}

/** "Delete my account", end to end: see services.accounts.delete_account and /delete-account. */
function DeleteAccountCard(props: { email: string }) {
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const matches = typed.trim().toLowerCase() === props.email.toLowerCase();

  async function remove(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      await api.deleteAccount(typed.trim());
      signOut();
      navigate("/", true);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="card stack">
      <div className="stack-sm">
        <h2 className="title-sm">Delete my account</h2>
        <p className="small muted">
          Deletes your sign-in and personal details and takes you out of every show. Show records the team kept stay,
          marked "Former member". <Link to="/delete-account">What's deleted</Link>
        </p>
      </div>
      <div>
        <button type="button" className="btn btn-danger" onClick={() => setOpen(true)}>
          Delete my account
        </button>
      </div>
      {open && (
        <Dialog title="Delete your account?" onClose={() => !busy && setOpen(false)}>
          <form className="stack" onSubmit={remove}>
            <p>
              This can't be undone. Your conflicts, sizes, safety info, notes and sign-ins are deleted, and you're
              removed from every show and company.
            </p>
            <label className="field">
              Type {props.email} to confirm
              <input
                value={typed}
                autoComplete="off"
                autoCapitalize="none"
                inputMode="email"
                onChange={(e) => setTyped(e.target.value)}
              />
            </label>
            <FormError error={error} />
            <div className="dialog-actions">
              <button type="button" className="btn" disabled={busy} onClick={() => setOpen(false)}>
                Keep my account
              </button>
              <button type="submit" className="btn btn-danger" disabled={busy || !matches}>
                {busy ? "Deleting..." : "Delete my account"}
              </button>
            </div>
          </form>
        </Dialog>
      )}
    </div>
  );
}
