import type { ReactNode } from "react";
import { getConfig } from "../../config";
import { Link } from "../../router";
import { Wordmark } from "../../shell";
import "../actor/actor.css";
import "./legal.css";

/** Shown at the top of both documents. Change it whenever either document's text changes. */
export const LEGAL_UPDATED = "November 29, 2026";

/**
 * While true, both pages say they are a draft awaiting legal review. Set it to false once a lawyer has
 * reviewed the text and the operator details are final.
 */
export const LEGAL_DRAFT = true;

export interface LegalSection {
  id: string;
  title: string;
  body: ReactNode;
}

/**
 * /privacy and /terms: readable without signing in, since the App Store, Google Play and the sign-in
 * providers link to them. A plain-language summary first, then a jump list, then the full text.
 */
export function LegalPage(props: { title: string; gist: ReactNode[]; sections: LegalSection[]; other: ReactNode }) {
  return (
    <main className="actor-auth legal">
      <Wordmark />
      <div className="actor-plain stack legal-body">
        <div className="stack-sm">
          <h1 className="title-md">{props.title}</h1>
          <p className="small muted">Last updated {LEGAL_UPDATED}</p>
        </div>
        {LEGAL_DRAFT && (
          <p className="note legal-draft">
            Draft. This document hasn't had a legal review yet and may change before Places, Please launches.
          </p>
        )}
        <section className="legal-gist" aria-labelledby="legal-gist-title">
          <h2 id="legal-gist-title" className="caps">
            The short version
          </h2>
          <ul>
            {props.gist.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
          <p className="small">The full text below is what counts if the two ever seem to differ.</p>
        </section>
        <nav className="legal-toc" aria-label="Sections">
          <h2 className="caps">Sections</h2>
          <ol>
            {props.sections.map((s) => (
              <li key={s.id}>
                <a href={`#${s.id}`}>{s.title}</a>
              </li>
            ))}
          </ol>
        </nav>
        {props.sections.map((s, i) => (
          <section key={s.id} id={s.id} className="legal-section">
            <h2 className="title-sm">
              {i + 1}. {s.title}
            </h2>
            {s.body}
          </section>
        ))}
        <p className="legal-foot">
          {props.other} · <Link to="/delete-account">Deleting your account</Link> · <Link to="/">Back to Places, Please</Link>
        </p>
      </div>
    </main>
  );
}

/** The privacy and support address from the stack's contactEmail setting. */
export function ContactEmail() {
  const email = getConfig().contactEmail;
  if (!email) return <span>our contact address (not set up yet)</span>;
  return <a href={`mailto:${email}`}>{email}</a>;
}

/** The operator named in both documents. */
export const OPERATOR = "Thomas Prescott";
