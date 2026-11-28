import { useEffect, useState } from "react";
import { FormError } from "../../ui";
import { contactsApi, type MyContact } from "./api";

type Share = MyContact["share"];

/** The person's phone, and whether the cast and crew of their shows see it and their email. */
export function ContactCard(props: { onSaved: (message: string) => void }) {
  const [mine, setMine] = useState<MyContact>();
  const [phone, setPhone] = useState("");
  const [share, setShare] = useState<Share>("staff");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string>();

  useEffect(() => {
    contactsApi
      .myContact()
      .then((m) => {
        setMine(m);
        setPhone(m.phone ?? "");
        setShare(m.share);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    if (mine && location.hash === "#contact") document.getElementById("contact")?.scrollIntoView({ block: "start" });
  }, [mine]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(undefined);
    try {
      const saved = await contactsApi.saveMyContact({ phone: phone.trim() || null, share });
      setMine(saved);
      setPhone(saved.phone ?? "");
      setShare(saved.share);
      props.onSaved("Contact details saved");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  if (!mine && !error) return null;
  const minor = Boolean(mine?.minor);
  const changed = mine !== undefined && ((mine.phone ?? "") !== phone.trim() || mine.share !== share);

  return (
    <form id="contact" className="card stack" onSubmit={save}>
      <div className="stack-sm">
        <h2 className="title-sm">Contact details</h2>
        <p className="small muted">For your shows' contact sheets. Staff can always see your email and phone.</p>
      </div>
      <label className="field">
        Phone
        <input type="tel" value={phone} maxLength={40} autoComplete="tel" onChange={(e) => setPhone(e.target.value)} />
      </label>
      <div className="stack-sm">
        <span className="caps">Who in my shows can see my email and phone</span>
        <div className="segmented segmented-block" role="group" aria-label="Who can see my email and phone">
          <button type="button" aria-pressed={minor || share === "staff"} disabled={minor} onClick={() => setShare("staff")}>
            Staff only
          </button>
          <button type="button" aria-pressed={!minor && share === "show"} disabled={minor} onClick={() => setShare("show")}>
            Whole show
          </button>
        </div>
        {minor ? (
          <div className="note">You're marked as under 18 in your safety info, so only staff see your details. Staff call your guardian's number.</div>
        ) : (
          <span className="hint">{share === "show" ? "The cast and crew of your shows see them on the contact sheet." : "The cast and crew see your name and role only."}</span>
        )}
      </div>
      <FormError error={error} />
      <div className="actor-save-row">
        <button type="submit" className="btn btn-primary" disabled={saving || !changed}>
          {saving ? "Saving..." : "Save contact details"}
        </button>
      </div>
    </form>
  );
}
