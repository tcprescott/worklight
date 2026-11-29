import type { Feature } from "../registry";
import { UsageCard } from "./UsageCard";

/**
 * Usage telemetry's Account card: the notice and the opt-out switch. The tracking itself is in
 * lib/telemetry.ts, started from main.tsx and fed by session.tsx and http.ts.
 */
const telemetry: Feature = {
  accountCards: [{ order: 60, render: (p) => <UsageCard onSaved={p.onSaved} /> }],
};
export default telemetry;
