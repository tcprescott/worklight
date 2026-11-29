import { useEffect, useState } from "react";
import { longDate, time12 } from "../../lib/dates";
import { Loading } from "../../ui";
import { auditionsApi, type PublicAudition, type SignedUp, type SignupPage } from "./api";
import { SignupForm } from "./SignupForm";
import "./auditions.css";

function Head(props: { a: PublicAudition }) {
  const { a } = props;
  return (
    <header className="aud-public-head">
      <span className="aud-kicker">Auditions{a.theaterName ? ` · ${a.theaterName}` : ""}</span>
      <h1>{a.showName}</h1>
      {(a.location || a.venue) && <span className="aud-where">{a.location || a.venue}</span>}
    </header>
  );
}

function Shell(props: { children: React.ReactNode }) {
  return (
    <div className="aud-public">
      <main className="aud-public-main">{props.children}</main>
      <footer className="aud-public-foot">Runs on Places, Please</footer>
    </div>
  );
}

/** /audition/{token}: the public sign-up form. No account needed. */
export function PublicSignup(props: { token: string }) {
  const [a, setA] = useState<PublicAudition>();
  const [error, setError] = useState<string>();
  const [done, setDone] = useState<SignedUp>();
  useEffect(() => {
    auditionsApi.publicForm(props.token).then(setA, (err: Error) => setError(err.message));
  }, [props.token]);

  if (error) return <Shell><p className="form-error">{error}</p></Shell>;
  if (!a) return <Shell><Loading /></Shell>;
  if (done)
    return (
      <Shell>
        <Head a={a} />
        <section className="aud-done">
          <h2>You're signed up, {done.name.split(" ")[0]}!</h2>
          {done.slot && (
            <p className="aud-done-when">
              {longDate(done.slot.date)} at {time12(done.slot.start)}
            </p>
          )}
          <p>
            We emailed <strong>{done.email}</strong> with your time and a link to change or cancel it.
          </p>
        </section>
      </Shell>
    );
  return (
    <Shell>
      <Head a={a} />
      {a.intro && <p className="aud-intro">{a.intro}</p>}
      {a.open ? (
        <SignupForm source={a} submitLabel="Sign up" onSubmit={async (body) => setDone(await auditionsApi.signUp(props.token, body))} />
      ) : (
        <p className="aud-closed">Sign-ups for these auditions are closed.</p>
      )}
    </Shell>
  );
}

/** /audition/edit/{token}: an auditioner's own sign-up, from the link in their email. */
export function EditSignup(props: { token: string }) {
  const [page, setPage] = useState<SignupPage>();
  const [error, setError] = useState<string>();
  const [saved, setSaved] = useState<string>();
  const [confirming, setConfirming] = useState(false);
  useEffect(() => {
    auditionsApi.mySignup(props.token).then(setPage, (err: Error) => setError(err.message));
  }, [props.token]);

  if (error) return <Shell><p className="form-error">{error}</p></Shell>;
  if (!page) return <Shell><Loading /></Shell>;
  const { audition: a, signup } = page;
  const slot = a.slots.find((s) => s.slotId === signup.slotId);
  const cancelled = signup.status === "cancelled";
  return (
    <Shell>
      <Head a={a} />
      <section className="aud-done">
        {cancelled ? (
          <h2>Your audition is cancelled</h2>
        ) : (
          <>
            <h2>Your audition</h2>
            {slot && (
              <p className="aud-done-when">
                {longDate(slot.date)} at {time12(slot.start)}
              </p>
            )}
          </>
        )}
        {saved && <p role="status">{saved}</p>}
      </section>
      <SignupForm
        key={JSON.stringify(signup)}
        source={a}
        initial={signup}
        submitLabel={cancelled ? "Sign up again" : "Save changes"}
        onSubmit={async (body) => {
          setPage(await auditionsApi.updateSignup(props.token, body));
          setSaved("Saved. See you there!");
          window.scrollTo({ top: 0, behavior: "smooth" });
        }}
      />
      {!cancelled &&
        (confirming ? (
          <div className="aud-cancel">
            <span>Cancel your audition?</span>
            <button
              type="button"
              className="btn btn-danger"
              onClick={async () => {
                setPage(await auditionsApi.cancelSignup(props.token));
                setConfirming(false);
                setSaved(undefined);
                window.scrollTo({ top: 0 });
              }}
            >
              Yes, cancel it
            </button>
            <button type="button" className="btn" onClick={() => setConfirming(false)}>
              Keep it
            </button>
          </div>
        ) : (
          <button type="button" className="btn btn-block aud-cancel-btn" onClick={() => setConfirming(true)}>
            Cancel my audition
          </button>
        ))}
    </Shell>
  );
}
