import { useEffect, useRef, useState, type ReactNode } from "react";
import { dayOfMonth, shortWeekday } from "../lib/dates";
import { initials } from "../lib/people";
import { useOffline } from "../lib/offline";
import { unlock, useLockState } from "../lib/appLock";

export { Icon, type IconName } from "./icons";

export function Avatar(props: { name?: string | null; email?: string | null; size?: "md" | "lg" | "xl" }) {
  const cls = props.size === "lg" ? "avatar avatar-lg" : props.size === "xl" ? "avatar avatar-xl" : "avatar";
  return (
    <span className={cls} aria-hidden="true">
      {initials(props.name, props.email)}
    </span>
  );
}

/** The weekday in small plum caps over a large condensed day number. Never a colored square. */
export function DateMark(props: { date: string; muted?: boolean }) {
  return (
    <span className="datemark">
      <span className="wd" style={props.muted ? { color: "var(--muted-2)" } : undefined}>
        {shortWeekday(props.date)}
      </span>
      <span className="n">{dayOfMonth(props.date)}</span>
    </span>
  );
}

export function Progress(props: { parts: { value: number; tone?: "soft" }[]; total: number; large?: boolean; label?: string }) {
  return (
    <div
      className={props.large ? "progress progress-lg" : "progress"}
      role="progressbar"
      aria-label={props.label}
      aria-valuemin={0}
      aria-valuemax={props.total}
      aria-valuenow={props.parts[0]?.value ?? 0}
    >
      {props.parts.map((p, i) => (
        <span key={i} className={p.tone} style={{ width: `${props.total ? (100 * p.value) / props.total : 0}%` }} />
      ))}
    </div>
  );
}

export function Loading(props: { label?: string }) {
  return (
    <p className="loading" role="status">
      {props.label ?? "Loading..."}
    </p>
  );
}

export function ErrorView(props: { message: string; onRetry?: () => void }) {
  return (
    <div className="page page-narrow stack">
      <p className="form-error">{props.message}</p>
      {props.onRetry && (
        <button className="btn" onClick={props.onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

function useEscape(onClose: () => void) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
}

/** Centered dialog on web; full screen on phone. */
export function Dialog(props: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  useEscape(props.onClose);
  return (
    <div className="scrim" onMouseDown={(e) => e.target === e.currentTarget && props.onClose()}>
      <div className="dialog" role="dialog" aria-modal="true" aria-label={props.title} style={props.wide ? { maxWidth: 720 } : undefined}>
        <h2 className="title-md">{props.title}</h2>
        {props.children}
      </div>
    </div>
  );
}

/** Bottom sheet for phone layouts. */
export function Sheet(props: { title?: string; onClose: () => void; children: ReactNode }) {
  useEscape(props.onClose);
  return (
    <div className="scrim scrim-sheet" onMouseDown={(e) => e.target === e.currentTarget && props.onClose()}>
      <div className="sheet" role="dialog" aria-modal="true" aria-label={props.title}>
        <div className="sheet-grip" />
        {props.title && <h2 className="title-sm">{props.title}</h2>}
        {props.children}
      </div>
    </div>
  );
}

/** A short confirmation that fades on its own. */
export function useToast(): [ReactNode, (message: string) => void] {
  const [message, setMessage] = useState<string>();
  const timer = useRef<number>(undefined);
  const show = (m: string) => {
    setMessage(m);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setMessage(undefined), 3200);
  };
  useEffect(() => () => window.clearTimeout(timer.current), []);
  return [
    message ? (
      <div className="toast" role="status">
        {message}
      </div>
    ) : null,
    show,
  ];
}

export function FormError(props: { error?: string }) {
  return props.error ? (
    <p className="form-error" role="alert">
      {props.error}
    </p>
  ) : null;
}

/** "Offline. Showing what was saved at 7:42 PM." across the top while the apps show their saved copy. */
export function OfflineBanner() {
  const { offline, lastUpdated } = useOffline();
  if (!offline) return null;
  return (
    <div className="offline-banner" role="status">
      <span>
        <strong>Offline.</strong>{" "}
        {lastUpdated ? `Showing what was saved ${savedWhen(lastUpdated)}. ` : ""}
        Changes are off until you're back online.
      </span>
      <button type="button" className="offline-retry" onClick={() => location.reload()}>
        Retry
      </button>
    </div>
  );
}

/**
 * Covers the app while app lock is on (lib/appLock.ts): a blank page while it's in the background, and the
 * unlock button when it needs Face ID or the passcode again.
 */
export function AppLockScreen(props: { onSignOut: () => void }) {
  const lock = useLockState();
  if (lock === "open") return null;
  return (
    <div className="app-lock" role={lock === "locked" ? "dialog" : undefined} aria-modal={lock === "locked" || undefined} aria-label="Locked">
      <img src="/brand/places-please-logo.svg" alt="Places, Please" className="app-lock-logo" />
      {lock === "locked" && (
        <div className="stack-sm app-lock-actions">
          <button type="button" className="btn btn-primary btn-lg btn-block" onClick={() => void unlock()}>
            Unlock
          </button>
          <button type="button" className="link-btn" onClick={props.onSignOut}>
            Sign out instead
          </button>
        </div>
      )}
    </div>
  );
}

function savedWhen(at: number): string {
  const d = new Date(at);
  const time = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  if (d.toDateString() === new Date().toDateString()) return `at ${time}`;
  return `${d.toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" })} at ${time}`;
}
