/**
 * Usage telemetry: which screens people open and which key actions they take.
 *
 * Events are batched and sent to POST /api/events about every 30 seconds, and when the tab is hidden.
 * The backend writes them to the API's log (kept 90 days) for the saved CloudWatch queries. Nothing goes to
 * a third party. People can turn this off under Account; the server also drops events for them.
 *
 * Only send ids, screen patterns and short fixed labels here. Never names, emails, notes or other text
 * people typed.
 */
import { getIdToken } from "../auth";
import { siteUrl } from "./native";
import type { Me } from "../types";

type PropValue = string | number | boolean;

interface UsageEvent {
  name: string;
  screen?: string;
  theaterId?: string;
  showId?: string;
  role?: string;
  at: string;
  props?: Record<string, PropValue>;
}

const FLUSH_MS = 30_000;
const MAX_BATCH = 50;
// Held while we don't yet know whether this person allows analytics.
const MAX_QUEUE = 200;

let me: Me | undefined;
let queue: UsageEvent[] = [];
let timer: number | undefined;
let lastKey: string | undefined;
let current: { screen: string; theaterId?: string; showId?: string } = { screen: "/" };
const session = typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : String(Math.random());

function enabled(): boolean | undefined {
  return me ? me.user.analytics !== false : undefined;
}

/** Called once /api/me has loaded, and again whenever it reloads (such as after the Account switch). */
export function setTelemetrySession(next: Me) {
  me = next;
  if (!enabled()) {
    queue = [];
    return;
  }
  // Screens seen before we knew who this was get their role filled in now.
  for (const e of queue) if (!e.role) e.role = roleFor(e.showId, e.theaterId);
  schedule();
}

function roleFor(showId?: string, theaterId?: string): string | undefined {
  if (!me) return undefined;
  if (showId) {
    const s = me.shows.find((x) => x.show.showId === showId);
    if (s) return s.role;
  }
  const tid = theaterId ?? (showId ? me.shows.find((x) => x.show.showId === showId)?.show.theaterId : undefined);
  if (tid && me.theaters.some((t) => t.theater.theaterId === tid)) return "admin";
  return undefined;
}

/** Records a key action, such as "calendar_link_copied", on the current screen. */
export function track(name: string, props?: Record<string, PropValue>) {
  push({ name, props, ...current });
}

function push(e: Omit<UsageEvent, "at" | "role">) {
  if (enabled() === false) return;
  const event: UsageEvent = { ...e, at: new Date().toISOString() };
  const role = roleFor(e.showId, e.theaterId);
  if (role) event.role = role;
  if (!event.props) delete event.props;
  queue.push(event);
  if (queue.length > MAX_QUEUE) queue.splice(0, queue.length - MAX_QUEUE);
  if (enabled() && queue.length >= MAX_BATCH) void flush();
  else schedule();
}

function schedule() {
  if (timer !== undefined || !enabled() || queue.length === 0) return;
  timer = window.setTimeout(() => {
    timer = undefined;
    void flush();
  }, FLUSH_MS);
}

async function flush() {
  if (!enabled() || queue.length === 0) return;
  if (timer !== undefined) {
    window.clearTimeout(timer);
    timer = undefined;
  }
  const batch = queue.splice(0, MAX_BATCH);
  try {
    const token = await getIdToken();
    if (!token) return;
    // keepalive lets the request finish when the tab is closing.
    await fetch(siteUrl("/api/events"), {
      method: "POST",
      keepalive: true,
      headers: { authorization: `Bearer ${token}`, "content-type": "application/json" },
      body: JSON.stringify({ session, events: batch }),
    });
  } catch {
    // Usage data is best effort: drop the batch rather than retry.
  }
  if (queue.length) schedule();
}

// ---- Screens ------------------------------------------------------------------------------------

/**
 * Turns a path into a screen pattern with the ids taken out: "/shows/abc123/schedule" becomes
 * "/shows/:show/schedule". Exported for tests and for anything that wants the current screen.
 */
export function screenFor(path: string): { screen: string; theaterId?: string; showId?: string } {
  const parts = path.split("/").filter(Boolean);
  if (parts[0] === "c" && parts[1]) {
    return { screen: ["/c/:company", ...parts.slice(2).map(word)].join("/"), theaterId: parts[1] };
  }
  if (parts[0] === "shows" && parts[1]) {
    return { screen: ["/shows/:show", ...parts.slice(2).map(word)].join("/"), showId: parts[1] };
  }
  if (parts[0] === "join") return { screen: "/join/:token" };
  return { screen: "/" + parts.map(word).join("/") };
}

/** Keeps fixed words such as "schedule"; replaces anything that looks like an id, date or token. */
function word(part: string): string {
  return /^[a-z][a-z-]{0,30}$/.test(part) ? part : ":id";
}

// Screens that redirect right away ("/" sending staff to their schedule) aren't counted as views.
const SETTLE_MS = 300;
let settle: number | undefined;

function onLocation() {
  const next = screenFor(location.pathname);
  current = next;
  window.clearTimeout(settle);
  settle = window.setTimeout(() => {
    const key = `${next.screen}|${next.showId ?? ""}|${next.theaterId ?? ""}`;
    if (key === lastKey) return;
    lastKey = key;
    push({ name: "screen", ...next });
  }, SETTLE_MS);
}

// ---- Key actions, recognised from the API calls the app makes --------------------------------------

/** [method, path pattern, event name]. Paths are as passed to request() in api.ts, without "/api". */
const ACTIONS: [string, RegExp, string][] = [
  ["POST", /^\/me\/conflicts$/, "conflicts_saved"],
  ["PUT", /^\/me\/conflicts\//, "conflict_edited"],
  ["DELETE", /^\/me\/conflicts\//, "conflict_edited"],
  ["POST", /^\/shows\/[^/]+\/schedule\/publish$/, "schedule_published"],
  ["POST", /^\/shows\/[^/]+\/schedule\/[^/]+\/scenes$/, "scenes_scheduled"],
  ["POST", /^\/shows\/[^/]+\/calls$/, "call_added"],
  ["PATCH", /^\/shows\/[^/]+\/calls\/[^/]+$/, "call_changed"],
  ["DELETE", /^\/shows\/[^/]+\/calls\/[^/]+$/, "call_deleted"],
  ["POST", /^\/shows\/[^/]+\/tech-calls$/, "tech_calls_added"],
  ["POST", /^\/shows\/[^/]+\/invites$/, "invite_sent"],
  ["POST", /^\/shows\/[^/]+\/remind$/, "reminders_sent"],
  ["POST", /^\/invites\/[^/]+\/accept$/, "invite_accepted"],
  ["POST", /^\/theaters$/, "company_created"],
  ["POST", /^\/theaters\/[^/]+\/shows$/, "show_created"],
  ["POST", /^\/shows\/[^/]+\/(acts|scenes|characters)$/, "breakdown_added"],
  ["POST", /^\/shows\/[^/]+\/notices$/, "notice_posted"],
  ["POST", /^\/shows\/[^/]+\/absences$/, "absence_reported"],
  ["POST", /^\/shows\/[^/]+\/check-in$/, "checked_in"],
  ["PUT", /^\/shows\/[^/]+\/attendance\//, "attendance_marked"],
  ["POST", /^\/shows\/[^/]+\/notes$/, "line_notes_started"],
  ["POST", /^\/shows\/[^/]+\/notes\/[^/]+\/notes$/, "line_note_added"],
  ["POST", /^\/shows\/[^/]+\/notes\/[^/]+\/release$/, "line_notes_released"],
  ["POST", /^\/shows\/[^/]+\/wardrobe\/items$/, "wardrobe_item_added"],
  ["POST", /^\/shows\/[^/]+\/wardrobe\/pull$/, "wardrobe_pulled_from_stock"],
  ["PATCH", /^\/shows\/[^/]+\/measurements\/[^/]+$/, "measurements_saved"],
  ["POST", /^\/theaters\/[^/]+\/stock$/, "stock_item_added"],
  ["POST", /^\/shows\/[^/]+\/strike\/tasks$/, "strike_task_added"],
  ["PATCH", /^\/shows\/[^/]+\/strike\/tasks\/[^/]+$/, "strike_task_updated"],
  ["POST", /^\/shows\/[^/]+\/strike\/copy-template$/, "strike_template_copied"],
  ["PUT", /^\/me\/push\/devices$/, "push_turned_on"],
  ["DELETE", /^\/me\/push\/devices\//, "push_turned_off"],
  ["POST", /^\/me\/calendar\/rotate$/, "calendar_link_reset"],
  ["PATCH", /^\/me$/, "account_updated"],
  ["POST", /^\/theaters\/[^/]+\/api-keys$/, "api_key_created"],
  ["POST", /^\/oauth\/authorize$/, "app_connected"],
];

/** api.ts calls this after each successful request; key actions become events. */
export function noteApiCall(method: string, path: string) {
  if (method === "GET") return;
  const clean = path.split("?")[0]!;
  const hit = ACTIONS.find(([m, re]) => m === method && re.test(clean));
  if (hit) track(hit[2]);
}

// ---- Start ----------------------------------------------------------------------------------------

/** Starts watching screens. Call once at startup. */
export function startTelemetry() {
  window.addEventListener("popstate", onLocation);
  onLocation();
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") void flush();
  });
}
