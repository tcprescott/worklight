import type { Feature } from "../registry";
import { CompanyIncidentsPage, IncidentsPanel } from "./Company";
import { MyReports } from "./MyReports";

/**
 * Incident log. Staff use it from the Safety tab (pages/director/Safety.tsx shows an Incidents view while
 * this is switched on); cast and crew get "Report a problem" on show home; company admins see every show's
 * reports, archived shows included, from company home.
 */
const incidents: Feature = {
  switch: "incidents",
  showHome: [
    {
      order: 90,
      render: ({ view }) => (view.role !== "staff" && view.show.status === "active" ? <MyReports view={view} /> : null),
    },
  ],
  companyPages: [{ page: "incidents", render: (theaterId) => <CompanyIncidentsPage theaterId={theaterId} /> }],
  companyPanels: [{ order: 30, render: ({ theaterId }) => <IncidentsPanel theaterId={theaterId} /> }],
};
export default incidents;
