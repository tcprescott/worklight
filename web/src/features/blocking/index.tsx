import type { Feature } from "../registry";
import { BlockingCard, BlockingPage } from "./BlockingPage";

const blocking: Feature = {
  switch: "blocking",
  // Staff write it; the whole company reads it and keeps their own notes on it.
  showPages: [{ page: "blocking", allowed: () => true, render: (p) => <BlockingPage {...p} /> }],
  staffTabs: [{ id: "blocking", label: "Blocking", icon: "marks", group: "rehearsals", order: 25 }],
  showHome: [{ order: 35, render: ({ view }) => <BlockingCard showId={view.show.showId} /> }],
};
export default blocking;
