import { useEffect, useState } from "react";
import type { ShowPageProps } from "../../App";
import { useIsPhone } from "../../lib/useMedia";
import { Link } from "../../router";
import { ActorShell, StaffShell } from "../../shell";
import { ErrorView, Loading } from "../../ui";
import { contactsApi, type ContactRow, type ContactSheet } from "./api";
import "./contacts.css";

const GROUPS: [ContactRow["role"], string][] = [
  ["cast", "Cast"],
  ["crew", "Crew"],
  ["staff", "Staff"],
];

/** "Hermia" for the cast, "Stage manager · Stage management" for everyone else. */
function roleLine(r: ContactRow): string {
  if (r.role === "cast" && r.characters?.length) return r.characters.join(", ");
  const dept = r.role !== "cast" && r.department !== r.title ? r.department : null;
  return [r.title, dept].filter(Boolean).join(" · ");
}

const telHref = (phone: string) => `tel:${phone.replace(/[^\d+]/g, "")}`;

function csvCell(v: string | null | undefined): string {
  const s = v ?? "";
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

/** Staff only: the whole sheet as a spreadsheet, made in the browser from what's already on screen. */
function downloadCsv(sheet: ContactSheet) {
  const head = ["Name", "Group", "Part or job", "Department", "Phone", "Email", "Under 18", "Guardian", "Guardian phone"];
  const lines = sheet.rows.map((r) => {
    const g = r.guardians?.[0];
    return [
      r.name ?? "",
      r.role,
      r.role === "cast" ? (r.characters ?? []).join(", ") : (r.title ?? ""),
      r.department ?? "",
      r.phone ?? "",
      r.email ?? "",
      r.minor ? "Yes" : "",
      g ? `${g.name}${g.relationship ? ` (${g.relationship})` : ""}` : "",
      g?.phone ?? "",
    ]
      .map(csvCell)
      .join(",");
  });
  const blob = new Blob([[head.join(","), ...lines].join("\r\n") + "\r\n"], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${sheet.showName.replace(/[^\w -]/g, "").trim() || "show"} contact sheet.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Their own phone, and for a minor (staff only) their guardians' numbers too. */
function Phone(props: { r: ContactRow; staff: boolean }) {
  const { r } = props;
  const guardians = props.staff && r.minor ? (r.guardians ?? []) : [];
  if (!r.phone && !guardians.length) return <span className="ct-hidden">{props.staff ? "No phone yet" : "Not shared"}</span>;
  return (
    <span className="ct-guardian">
      {r.phone && <a href={telHref(r.phone)}>{r.phone}</a>}
      {guardians.map((g) => (
        <span key={g.phone}>
          {g.relationship || "Guardian"}: <a href={telHref(g.phone)}>{g.phone}</a>
        </span>
      ))}
    </span>
  );
}

function Email(props: { r: ContactRow; staff: boolean }) {
  const { r } = props;
  if (r.email) return <a href={`mailto:${r.email}`}>{r.email}</a>;
  return <span className="ct-hidden">{props.staff ? "" : "Not shared"}</span>;
}

function Tags(props: { r: ContactRow }) {
  return (
    <>
      {props.r.minor && <span className="tag ct-tag">Under 18</span>}
      {props.r.invited && <span className="tag ct-tag">Invited</span>}
    </>
  );
}

function Nudge(props: { sheet: ContactSheet }) {
  const { sheet } = props;
  if (sheet.staff ? !sheet.myPhoneMissing : sheet.myShare === "show" && !sheet.myPhoneMissing) return null;
  const text = sheet.myPhoneMissing
    ? "Add your phone number so the company can reach you."
    : "Your email and phone are shared with staff only. You can share them with the whole show.";
  return (
    <div className="note ct-nudge ct-noprint">
      {text} <Link to="/account#contact">Contact details</Link>
    </div>
  );
}

function Sheet(props: { sheet: ContactSheet; phone: boolean }) {
  const { sheet, phone } = props;
  const groups = GROUPS.map(([role, label]) => [label, sheet.rows.filter((r) => r.role === role)] as const).filter(([, rows]) => rows.length);
  return (
    <div className="ct-print">
      <h1 className="ct-print-title">{sheet.showName}: contact sheet</h1>
      {groups.map(([label, rows]) => (
        <section key={label} className="ct-group">
          <h2 className="ct-group-title">{label}</h2>
          {phone ? (
            <ul className="ct-list">
              {rows.map((r) => (
                <li key={r.userId} className="ct-item">
                  <span className="ct-name">
                    {r.name ?? r.email ?? "Invited"} <Tags r={r} />
                  </span>
                  <span className="ct-role">{roleLine(r)}</span>
                  <span className="ct-ways">
                    <Phone r={r} staff={sheet.staff} />
                    {r.email && <Email r={r} staff={sheet.staff} />}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <table className="ct-table">
              <thead>
                <tr>
                  <th scope="col">Name</th>
                  <th scope="col">{label === "Cast" ? "Part" : "Job"}</th>
                  <th scope="col">Phone</th>
                  <th scope="col">Email</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.userId}>
                    <td>
                      {r.name ?? "Invited"} <Tags r={r} />
                    </td>
                    <td>{roleLine(r)}</td>
                    <td>
                      <Phone r={r} staff={sheet.staff} />
                    </td>
                    <td>
                      <Email r={r} staff={sheet.staff} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      ))}
      <p className="ct-print-foot">Private to the company. Please don't share it outside the show.</p>
    </div>
  );
}

export function ContactsPage(props: ShowPageProps) {
  const { show } = props.view;
  const showId = show.showId;
  const staff = props.view.role === "staff";
  const phone = useIsPhone();
  const [sheet, setSheet] = useState<ContactSheet>();
  const [error, setError] = useState<string>();

  const load = () =>
    contactsApi
      .sheet(showId)
      .then((s) => {
        setSheet(s);
        setError(undefined);
      })
      .catch((err: Error) => setError(err.message));
  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [showId]);

  const body = error ? (
    <ErrorView message={error} onRetry={() => void load()} />
  ) : !sheet ? (
    <Loading />
  ) : (
    <main className={phone ? "ct-page ct-page-phone" : "page ct-page"}>
      <div className="page-head ct-noprint">
        <div>
          {staff && (
            <Link to={`/shows/${showId}/people`} className="link-btn ct-back">
              ← People
            </Link>
          )}
          <h1 className="title">Contact sheet</h1>
          <p className="lede">
            {sheet.staff
              ? "Everyone's details, including what they keep to staff. Minors show their guardian's number."
              : "People who chose to share their details with the show. Minors' details are kept to staff."}
          </p>
        </div>
        <div className="row">
          <button type="button" className="btn btn-outline" onClick={() => window.print()}>
            Print or save as PDF
          </button>
          {sheet.staff && (
            <button type="button" className="btn btn-outline" onClick={() => downloadCsv(sheet)}>
              Download CSV
            </button>
          )}
        </div>
      </div>
      <Nudge sheet={sheet} />
      <Sheet sheet={sheet} phone={phone} />
    </main>
  );

  return staff ? (
    <StaffShell view={props.view} current="people">
      {body}
    </StaffShell>
  ) : (
    <ActorShell showId={showId} current="show" archived={show.status === "archived"}>
      {body}
    </ActorShell>
  );
}

/** On an actor's show home: a way in to the contact sheet. */
export function ContactsLink(props: { showId: string }) {
  return (
    <div className="actor-section" style={{ paddingTop: 18, paddingBottom: 4 }}>
      <Link to={`/shows/${props.showId}/contacts`} className="actor-todo">
        <span className="actor-todo-text">
          <strong>Contact sheet</strong>
          <span>Phone numbers and emails people shared with the company</span>
        </span>
      </Link>
    </div>
  );
}
