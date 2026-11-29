import { useCallback, useEffect, useState } from "react";
import { useIsPhone } from "../../lib/useMedia";
import { Link } from "../../router";
import { CompanyShell } from "../../shell";
import { ErrorView, Loading } from "../../ui";
import { incidentsApi, type CompanyIncidents } from "./api";
import { IncidentDetail, IncidentRow } from "./Incidents";
import "./incidents.css";

/** Company home panel for admins: how many reports are open across the company's shows. */
export function IncidentsPanel(props: { theaterId: string }) {
  const [data, setData] = useState<CompanyIncidents>();
  useEffect(() => {
    // Only company admins can read this; for anyone else the panel stays hidden.
    void incidentsApi.company(props.theaterId).then(setData, () => undefined);
  }, [props.theaterId]);
  if (!data) return null;
  return (
    <section className="co-panel" aria-label="Incident reports">
      <h2 className="co-panel-title">Incident reports</h2>
      <span className="co-panel-sub">
        {data.openCount ? `${data.openCount} open across your shows.` : "Nothing open."} Archived shows' reports are kept here for seven years.
      </span>
      <Link to={`/c/${props.theaterId}/incidents`} className="btn btn-dashed">
        See all reports
      </Link>
    </section>
  );
}

/** Every report in the company, including archived shows, for company admins. */
export function CompanyIncidentsPage(props: { theaterId: string }) {
  const phone = useIsPhone();
  const [data, setData] = useState<CompanyIncidents>();
  const [error, setError] = useState<string>();
  const [openId, setOpenId] = useState<string>();
  const load = useCallback(async () => {
    try {
      setData(await incidentsApi.company(props.theaterId));
      setError(undefined);
    } catch (err) {
      setError((err as Error).message);
    }
  }, [props.theaterId]);
  useEffect(() => {
    void load();
  }, [load]);

  const current = data?.incidents.find((i) => i.incidentId === openId);
  return (
    <CompanyShell context="Incident reports">
      <main className={phone ? "phone-body" : "page sf-page"}>
        <div className="stack-sm">
          <h1 className="title">Incident reports</h1>
          <p className="muted small">
            Every show's reports, including archived shows. While a show is active, its stage managers follow up from the show's Safety tab.
          </p>
        </div>
        {error && !data ? (
          <ErrorView message={error} onRetry={() => void load()} />
        ) : !data ? (
          <Loading />
        ) : data.incidents.length === 0 ? (
          <div className="empty">
            <strong>No incident reports yet</strong>
          </div>
        ) : (
          <div className="list">
            {data.incidents.map((i) => (
              <IncidentRow key={i.incidentId} incident={i} showName onOpen={() => setOpenId(i.incidentId)} />
            ))}
          </div>
        )}
        {current && (
          <IncidentDetail
            showId={current.showId}
            incident={current}
            canFollowUp
            phone={phone}
            onChanged={load}
            onClose={() => setOpenId(undefined)}
          />
        )}
      </main>
    </CompanyShell>
  );
}
