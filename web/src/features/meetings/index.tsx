import type { Feature } from "../registry";
import { MeetingsCard, MeetingsPage } from "./Meetings";

const team = (view: { role: string }) => view.role === "staff" || view.role === "crew";

const meetings: Feature = {
  switch: "meetings",
  // Staff run every meeting; staff and crew who are invited read theirs. Cast never see them.
  showPages: [{ page: "meetings", allowed: (view) => team(view), render: (p) => <MeetingsPage {...p} /> }],
  staffTabs: [{ id: "meetings", label: "Meetings", icon: "table", group: "company", order: 47 }],
  myCalls: [{ order: 17, render: ({ showId }) => <MeetingsCard showId={showId} /> }],
};
export default meetings;
