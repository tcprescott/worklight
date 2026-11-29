import { LineNotesCard, LineNotesPage } from "../../pages/LineNotes";
import type { Feature } from "../registry";

const lineNotes: Feature = {
  switch: "line_notes",
  // Staff and note-takers take notes; cast read their own. The page asks the server which.
  showPages: [{ page: "notes", allowed: () => true, render: (p) => <LineNotesPage {...p} /> }],
  staffTabs: [{ id: "notes", label: "Line notes", icon: "edit", group: "rehearsals", order: 50 }],
  myCalls: [{ order: 10, render: ({ showId }) => <LineNotesCard showId={showId} /> }],
};
export default lineNotes;
