import { SafetyCard, SafetyNudge } from "../../pages/SafetyCard";
import { Safety } from "../../pages/director/Safety";
import type { Feature } from "../registry";

const safety: Feature = {
  showPages: [{ page: "safety", render: (p) => <Safety {...p} /> }],
  staffTabs: [{ id: "safety", label: "Safety", icon: "shield", group: "shownight", order: 35, visible: (view) => view.show.status === "active" }],
  accountCards: [{ order: 20, render: (p) => <SafetyCard onSaved={p.onSaved} /> }],
  showHome: [{ order: 15, render: ({ view }) => (view.show.status === "archived" ? null : <SafetyNudge />) }],
};
export default safety;
