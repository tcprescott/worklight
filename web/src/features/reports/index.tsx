import type { Feature } from "../registry";
import { ReportsCard, ReportsPage } from "./Reports";

const team = (view: { role: string }) => view.role === "staff" || view.role === "crew";

const reports: Feature = {
  // Staff and crew read reports; staff and ticked crew write them. Cast never see them.
  showPages: [{ page: "reports", allowed: (view) => team(view), render: (p) => <ReportsPage {...p} /> }],
  staffTabs: [{ id: "reports", label: "Reports", icon: "doc", group: "company", order: 45 }],
  myCalls: [{ order: 15, render: ({ showId }) => <ReportsCard showId={showId} /> }],
};
export default reports;
