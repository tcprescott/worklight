/**
 * "Add to calendar" in the iOS and Android apps: the call goes straight into the phone's own calendar
 * (@ebarooni/capacitor-calendar), after a one-time permission prompt. iOS 17 and later only ask to add events,
 * never to read them. If the person says no, the system's own "new event" sheet opens instead, filled in, which
 * needs no permission. The website downloads an .ics file (CalendarLinks.tsx).
 */
import { CapacitorCalendar } from "@ebarooni/capacitor-calendar";
import type { MyCall } from "../types";
import { time12 } from "./dates";
import { isIos } from "./native";

/** Milliseconds since 1970 for a wall-clock day and time (HH:MM) in a time zone, such as a show's. */
export function zonedEpoch(day: string, hhmm: string, timeZone: string): number {
  const [y, m, d] = day.split("-").map(Number) as [number, number, number];
  const [h, min] = hhmm.split(":").map(Number) as [number, number];
  const asUtc = Date.UTC(y, m - 1, d, h, min);
  // The zone's offset at that moment, read back from how Intl writes the UTC guess in that zone. Twice, so a
  // time near a daylight saving change uses the offset on its own side of it.
  const offset = (at: number) => {
    const parts = Object.fromEntries(
      new Intl.DateTimeFormat("en-US", {
        timeZone,
        hourCycle: "h23",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      })
        .formatToParts(at)
        .map((p) => [p.type, p.value]),
    );
    const shown = Date.UTC(+parts.year!, +parts.month! - 1, +parts.day!, +parts.hour!, +parts.minute!);
    return shown - at;
  };
  const first = asUtc - offset(asUtc);
  return asUtc - offset(first);
}

/** The event as the calendar feed writes it (backend services/notify.py _event), so both read the same. */
export function callEvent(call: MyCall) {
  const what = call.labels.join(", ") || call.title || call.type.charAt(0).toUpperCase() + call.type.slice(1);
  const details = [`Called ${time12(call.start)} to ${time12(call.end)}: ${what}`];
  if (call.start !== call.callStart || call.end !== call.callEnd)
    details.push(`Full call ${time12(call.callStart)} to ${time12(call.callEnd)}`);
  if (call.bring) details.push(`Bring: ${call.bring}`);
  if (call.note) details.push(call.note);
  return {
    title: `${call.showName}: ${what}`,
    startDate: zonedEpoch(call.date, call.start, call.timezone),
    endDate: zonedEpoch(call.date, call.end, call.timezone),
    location: [call.location, call.address].filter(Boolean).join(", ") || undefined,
    description: details.join("\n"),
  };
}

/** Adds one call. Returns "added" when it went straight in, "prompted" when the system sheet was shown. */
export async function addCallToPhoneCalendar(call: MyCall): Promise<"added" | "prompted"> {
  const event = callEvent(call);
  // Android has no add-only permission: its calendar permission is one prompt for reading and writing, and the
  // plugin reads which calendar is the default. iOS 17+ asks only to add.
  const ask = isIos() ? CapacitorCalendar.requestWriteOnlyCalendarAccess() : CapacitorCalendar.requestFullCalendarAccess();
  const { result } = await ask.catch(() => ({ result: "denied" }));
  if (result === "granted") {
    try {
      await CapacitorCalendar.createEvent(event);
      return "added";
    } catch {
      // No writable calendar, or the system refused: fall through to the sheet, where they can pick one.
    }
  }
  await CapacitorCalendar.createEventWithPrompt(event);
  return "prompted";
}
