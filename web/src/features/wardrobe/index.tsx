import { Link } from "../../router";
import { MeasurementForm } from "../../pages/wardrobe/MeasurementForm";
import { MyCostumes } from "../../pages/wardrobe/MyCostumes";
import { StockPage } from "../../pages/wardrobe/StockPage";
import { WardrobePage } from "../../pages/wardrobe/Tracker";
import type { Feature } from "../registry";

const wardrobe: Feature = {
  switch: "wardrobe",
  showPages: [
    {
      page: "costumes",
      allowed: (view, staff) => staff || view.access.includes("costumes") || view.access.includes("props"),
      render: (p) => <WardrobePage {...p} />,
    },
    { page: "measurements", allowed: () => true, render: (p) => <MeasurementForm {...p} /> },
  ],
  staffTabs: [{ id: "costumes", label: "Costumes", icon: "hanger", group: "production", order: 60 }],
  companyPages: [{ page: "stock", render: (theaterId) => <StockPage theaterId={theaterId} /> }],
  companyPanels: [
    {
      order: 20,
      render: ({ theaterId }) => (
        <section className="co-panel" aria-label="Costume and props stock">
          <h2 className="co-panel-title">Costume and props stock</h2>
          <span className="co-panel-sub">What the company owns, with photos and where it's kept. Shows pull from it.</span>
          <Link to={`/c/${theaterId}/stock`} className="btn btn-dashed">
            Open the stock
          </Link>
        </section>
      ),
    },
  ],
  showHome: [{ order: 40, render: ({ view }) => <MyCostumes view={view} /> }],
};
export default wardrobe;
