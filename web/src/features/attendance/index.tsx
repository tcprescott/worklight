import { AttendancePage } from "../../pages/director/AttendancePage";
import type { Feature } from "../registry";

const attendance: Feature = {
  // "tech" is the old address of this page.
  showPages: [{ page: ["attendance", "tech"], render: (p) => <AttendancePage {...p} /> }],
  staffTabs: [{ id: "attendance", label: "Attendance", icon: "clipboard", group: "shownight", order: 70 }],
};
export default attendance;
