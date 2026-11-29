import { addDays, todayIso } from "../../lib/dates";
import type { ShowView } from "../../types";
import type { Feature } from "../registry";
import { AuditionsPage } from "./AuditionsPage";
import { EditSignup, PublicSignup } from "./PublicPages";

/** The tab shows until a couple of weeks into rehearsals; auditions are over by then. */
const auditionSeason = (view: ShowView) => todayIso() <= addDays(view.show.startDate, 14);

const auditions: Feature = {
  switch: "auditions",
  publicPages: [
    { path: "/audition/edit/{token}", render: (p) => <EditSignup token={p.token!} /> },
    { path: "/audition/{token}", render: (p) => <PublicSignup token={p.token!} /> },
  ],
  showPages: [{ page: "auditions", render: (p) => <AuditionsPage {...p} /> }],
  staffTabs: [{ id: "auditions", label: "Auditions", icon: "star", group: "production", order: 85, visible: auditionSeason }],
};
export default auditions;
