import { Link } from "../router";
import { Wordmark } from "../shell";
import "./actor/actor.css";

/**
 * /delete-account: how to delete an account and what it removes, readable without signing in. The address
 * the App Store, Google Play and Facebook ask for ("account deletion" and "data deletion instructions").
 */
export function DeleteAccountHelp() {
  return (
    <main className="actor-auth">
      <Wordmark />
      <div className="actor-plain stack">
        <h1 className="title-md">Deleting your Places, Please account</h1>
        <p>
          You can delete your account yourself, in the app or on the website: sign in, open <strong>Account and
          notifications</strong> from the menu, and choose <strong>Delete my account</strong> at the bottom. It takes
          effect right away and can't be undone.
        </p>
        <h2 className="title-sm">What's deleted</h2>
        <p>
          Your email address and sign-ins (including Apple, Google or Facebook), your name and phone, your conflicts,
          sizes and measurements, emergency contacts and medical notes, costume notes and pictures, private notes,
          notification settings and devices, your calendar link, and any apps you connected. You're removed from
          every show and company you were in.
        </p>
        <h2 className="title-sm">What stays with the show</h2>
        <p>
          Records the production team kept for a show, such as call times, rehearsal reports, line notes and
          attendance, stay with that show so it still makes sense. Where your name appeared, it says "Former
          member".
        </p>
        <p>
          If you're the only admin of a company, make someone else an admin first. If you can't sign in any more, ask
          the director or admin of your show to remove you, which removes your place in that show.
        </p>
        <p>
          <Link to="/">Back to Places, Please</Link>
        </p>
      </div>
    </main>
  );
}
