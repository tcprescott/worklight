import { addDays, todayIso } from "../../lib/dates";
import { MyStrikeTasks } from "../../pages/actor/StrikeTasks";
import { Strike } from "../../pages/director/Strike";
import { StrikeTemplatePage } from "../../pages/director/StrikeTemplate";
import { Link } from "../../router";
import type { ShowView } from "../../types";
import type { Feature } from "../registry";

/** Strike shows from a week before tech (or opening, or closing) on. */
function strikeSoon(view: ShowView): boolean {
  const from = view.show.techStart ?? view.show.openingDate ?? view.show.endDate;
  return todayIso() >= addDays(from, -7);
}

const strike: Feature = {
  switch: "strike",
  showPages: [{ page: "strike", render: (p) => <Strike {...p} /> }],
  myCalls: [{ order: 20, render: (p) => <MyStrikeTasks showId={p.showId} userId={p.userId} /> }],
  staffTabs: [{ id: "strike", label: "Strike", icon: "check", group: "production", order: 80, visible: strikeSoon }],
  companyPages: [{ page: "strike-template", render: (theaterId) => <StrikeTemplatePage theaterId={theaterId} /> }],
  companyPanels: [
    {
      order: 10,
      render: ({ theaterId }) => (
        <section className="co-panel" aria-label="Strike list">
          <h2 className="co-panel-title">Strike list</h2>
          <span className="co-panel-sub">The standard strike tasks every new show starts from.</span>
          <Link to={`/c/${theaterId}/strike-template`} className="btn btn-dashed">
            Edit the strike list
          </Link>
        </section>
      ),
    },
  ],
};
export default strike;
