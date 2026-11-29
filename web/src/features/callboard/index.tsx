import { CallboardPage } from "../../pages/director/Callboard";
import type { Feature } from "../registry";

const callboard: Feature = {
  showPages: [{ page: "callboard", render: (p) => <CallboardPage {...p} /> }],
  staffTabs: [{ id: "callboard", label: "Callboard", icon: "megaphone", group: "company", order: 40 }],
};
export default callboard;
