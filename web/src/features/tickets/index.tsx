import { Link } from "../../router";
import type { ShowView } from "../../types";
import type { Feature } from "../registry";
import { BoxOffice } from "./BoxOffice";
import { CompanyTickets } from "./CompanyTickets";
import { OrderPage, PublicTicketPage } from "./PublicPages";

/** Company admins, and members with the box office tick, work the box office. */
const boxOffice = (view: ShowView) => view.role === "staff" || view.viaAdmin || view.access.includes("box_office");

const tickets: Feature = {
  switch: "tickets",
  publicPages: [
    { path: "/tickets/order/{token}", render: (p) => <OrderPage token={p.token!} /> },
    { path: "/tickets/{token}", render: (p) => <PublicTicketPage token={p.token!} /> },
  ],
  showPages: [{ page: "tickets", allowed: (view) => boxOffice(view), render: (p) => <BoxOffice {...p} /> }],
  staffTabs: [{ id: "tickets", label: "Tickets", icon: "star", order: 85 }],
  // Box office volunteers (cast or crew with the tick) get there from their show page.
  showHome: [
    {
      order: 15,
      render: ({ view }) =>
        view.role !== "staff" && view.access.includes("box_office") ? (
          <section className="card" aria-label="Box office">
            <h2 className="title-sm">Box office</h2>
            <p className="small muted">Check people in and record door sales.</p>
            <Link to={`/shows/${view.show.showId}/tickets`} className="btn btn-primary">
              Open the box office
            </Link>
          </section>
        ) : null,
    },
  ],
  companyPages: [{ page: "tickets", render: (theaterId) => <CompanyTickets theaterId={theaterId} /> }],
  companyPanels: [
    {
      order: 30,
      render: ({ theaterId }) => (
        <section className="co-panel" aria-label="Ticket sales">
          <h2 className="co-panel-title">Ticket sales</h2>
          <span className="co-panel-sub">Your Stripe account and how the online fee works.</span>
          <Link to={`/c/${theaterId}/tickets`} className="btn btn-dashed">
            Ticket settings
          </Link>
        </section>
      ),
    },
  ],
};
export default tickets;
