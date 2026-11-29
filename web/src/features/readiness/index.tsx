import type { Feature } from "../registry";
import { MyReadinessCard } from "./MyReadiness";
import { ReadinessPage } from "./Readiness";

const readiness: Feature = {
  switch: "readiness",
  // Everyone in the show sees the board; only staff change it. The page asks the server which.
  showPages: [{ page: "readiness", allowed: () => true, render: (p) => <ReadinessPage {...p} /> }],
  staffTabs: [{ id: "readiness", label: "Readiness", icon: "gauge", group: "rehearsals", order: 27 }],
  myCalls: [{ order: 5, render: ({ showId }) => <MyReadinessCard showId={showId} /> }],
};
export default readiness;
