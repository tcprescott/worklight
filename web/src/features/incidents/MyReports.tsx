import { useCallback, useEffect, useState } from "react";
import { useIsPhone } from "../../lib/useMedia";
import type { ShowView } from "../../types";
import { useToast } from "../../ui";
import { incidentsApi, kindLabel, type IncidentView } from "./api";
import { IncidentDetail, IncidentForm, when } from "./Incidents";
import "./incidents.css";

/** Cast and crew on show home: "Report a problem", privately to stage management, and their own reports. */
export function MyReports(props: { view: ShowView }) {
  const showId = props.view.show.showId;
  const phone = useIsPhone();
  const [mine, setMine] = useState<IncidentView[]>([]);
  const [filing, setFiling] = useState(false);
  const [openId, setOpenId] = useState<string>();
  const [toast, showToast] = useToast();

  const load = useCallback(async () => {
    try {
      setMine((await incidentsApi.list(showId)).incidents);
    } catch {
      setMine([]);
    }
  }, [showId]);
  useEffect(() => {
    void load();
  }, [load]);

  const current = mine.find((i) => i.incidentId === openId);
  return (
    <>
      <div className="actor-section-head">
        <h2>Something wrong?</h2>
      </div>
      <div className="actor-section">
        <button type="button" className="btn btn-block" onClick={() => setFiling(true)}>
          Report a problem
        </button>
        {mine.map((i) => (
          <button key={i.incidentId} type="button" className="in-mine" onClick={() => setOpenId(i.incidentId)}>
            <span className="grow stack-sm sf-gap">
              <strong className="in-clip">{i.whatHappened}</strong>
              <span className="muted small">
                {kindLabel(i.kind)} · sent {when(i.filedAt)} · {i.status === "resolved" ? "resolved" : "open"}
                {i.notes.length > 0 && ` · ${i.notes.length === 1 ? "1 reply" : `${i.notes.length} replies`}`}
              </span>
            </span>
          </button>
        ))}
        {filing && (
          <IncidentForm
            showId={showId}
            staff={false}
            phone={phone}
            onClose={() => setFiling(false)}
            onSaved={async () => {
              setFiling(false);
              showToast("Sent to the stage managers");
              await load();
            }}
          />
        )}
        {current && (
          <IncidentDetail showId={showId} incident={current} canFollowUp={false} phone={phone} onChanged={load} onClose={() => setOpenId(undefined)} />
        )}
        {toast}
      </div>
    </>
  );
}
