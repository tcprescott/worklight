import { Link } from "../../router";
import { ContactEmail, LegalPage, OPERATOR, type LegalSection } from "./LegalPage";

/**
 * /privacy. Keep this in step with what the app actually collects: docs/mobile.md (the store privacy
 * answers), docs/usage-telemetry.md, services/accounts.py (what account deletion removes) and the retention
 * constants in services/auditions.py, incidents.py, safety.py and contacts.py.
 */
export function Privacy() {
  return (
    <LegalPage
      title="Privacy Policy"
      gist={[
        "Places, Please keeps your rehearsal schedule, conflicts and show notes so your theater company can run a production. That's what your information is for.",
        "We never sell your information, never show ads and never use it to track you around the web.",
        "Your show's staff decide who is in a show and see what they need to run it. Medical notes are seen only by staff your show trusts with them, and you can see every time someone looks at your safety info.",
        "Accounts are for people 13 and older. A child under 13 takes part through a parent's or guardian's account.",
        "You can delete your account yourself at any time, and turn off usage data under Account.",
      ]}
      sections={SECTIONS}
      other={<Link to="/terms">Terms of Use</Link>}
    />
  );
}

const SECTIONS: LegalSection[] = [
  {
    id: "who",
    title: "Who we are",
    body: (
      <>
        <p>
          Places, Please is a show management service for theater companies, run by {OPERATOR}, an individual based
          in Iowa, United States ("we", "us"). It is available as a website and as iOS and Android apps. This policy
          explains what information we collect, why, who can see it and the choices you have.
        </p>
        <p>
          Questions or requests about your privacy: <ContactEmail />.
        </p>
      </>
    ),
  },
  {
    id: "how-it-works",
    title: "How Places, Please is organized",
    body: (
      <>
        <p>
          Theater companies use Places, Please to run their shows. A company's admins create shows and invite
          staff (such as directors and stage managers) and cast and crew. The company and its show staff decide who
          is in a show and use the information in it to run rehearsals and performances. We provide and look after
          the service; we don't decide who your company invites or what it records about its productions.
        </p>
        <p>
          Some information belongs to you across every company and show you're in, such as your profile,
          conflicts and safety info. Other information belongs to a show, such as its schedule, rehearsal reports
          and line notes. The sections below say which is which.
        </p>
      </>
    ),
  },
  {
    id: "collect",
    title: "Information we collect",
    body: (
      <>
        <h3>Your account</h3>
        <ul>
          <li>Your email address, and your name as you want it shown on cast lists and call sheets.</li>
          <li>
            How you sign in. We email you a one-time sign-in link, or you can continue with Apple, Google or
            Facebook. Those services tell us your email address and that it's verified; we don't get your password
            for them. If you use Apple's "Hide My Email", we get the relay address Apple gives us.
          </li>
          <li>Optionally, your phone number, and whether you share your contact details with your whole show or only its staff.</li>
          <li>Your notification settings and a private link for adding your calls to your own calendar.</li>
        </ul>
        <h3>Your part in a show</h3>
        <ul>
          <li>Your role, part, department and title in each show.</li>
          <li>The dates and times you can't make (conflicts), and notes you add to them.</li>
          <li>Attendance and check-ins, and whether you were reached when places was called.</li>
          <li>Sizes and measurements, and costume or prop notes and pictures, if your show uses wardrobe.</li>
          <li>Private notes you write for yourself.</li>
        </ul>
        <h3>What show staff record</h3>
        <p>
          Staff use Places, Please to keep a production's records: schedules and calls, rehearsal and performance
          reports, line notes (lines missed or changed), blocking, the prompt book and its cues, production
          meeting notes, strike checklists, and costume and prop inventories. These can mention you by name.
        </p>
        <h3>Safety info</h3>
        <p>You choose to add this to your profile, and it's kept separately from everything else:</p>
        <ul>
          <li>Emergency contacts: names, how they're related to you, and phone numbers.</li>
          <li>Optional medical notes, such as allergies, conditions and medications.</li>
          <li>
            For people under 18: that they are a minor, their parents' or guardians' contact details, and the
            adults approved to pick them up.
          </li>
        </ul>
        <p>
          We also keep a log of each time someone looks at your safety info, which you can see under Account.
        </p>
        <h3>Incident reports</h3>
        <p>
          Staff, cast and crew can report injuries, illness, hazards and other problems at rehearsals and
          performances. A report can include health information and can involve a minor. Follow-up notes are added
          to the report; reports aren't edited after they're filed.
        </p>
        <h3>Auditions</h3>
        <p>
          You can sign up to audition for a show without an account. The sign-up form asks for your name, email and
          phone; whether you're under 18, your age and a parent's or guardian's name, phone and email if so; the
          parts you're interested in; the rehearsal dates you can't make; and answers to the director's questions.
          Show staff add check-in times, private notes and ratings while they run auditions.
        </p>
        <h3>Information about other people</h3>
        <p>
          When you add emergency contacts, guardians or approved pickup adults, you give us information about them.
          Please only add people who are happy for you to do so.
        </p>
        <h3>Devices and notifications</h3>
        <ul>
          <li>
            If you turn on notifications, we keep a push token or browser push subscription for each phone or
            computer, with the kind of device, so we can deliver them.
          </li>
          <li>
            In the apps, an optional offline copy of the pages you opened, and the app lock setting, are stored on
            your phone only. Face ID, Touch ID and fingerprint checks are done by your phone; we never receive them.
          </li>
        </ul>
        <h3>Usage data</h3>
        <ul>
          <li>
            Each request to our servers is logged with the page or action, whether it worked, how long it took,
            your user id and the company and show it was for. We use these logs to keep the service running and
            secure.
          </li>
          <li>
            The website and apps also record which screens you open and which main features you use (for example,
            publishing a schedule), with your user id and role. You can turn this off under Account &gt; Usage
            data.
          </li>
          <li>
            Usage data never includes your name, email address, anything you type, or your safety info. We don't
            use advertising or third-party analytics tools, and we don't use cookies to track you. The website keeps
            you signed in using your browser's local storage.
          </li>
        </ul>
        <h3>Ticket purchases</h3>
        <p>
          If a company sells tickets through Places, Please and you buy or reserve them, with or without an account,
          we collect your name and email address and the details of your order: the show, performance, tickets and
          amounts, and whether the tickets were checked in at the door. Card payments are handled by Stripe: you enter
          your card details with Stripe, and we never see or store your card number. Stripe tells us whether the
          payment went through. Companies that sell tickets give their payout and identity details to Stripe, not to
          us.
        </p>
        <h3>Apps you connect</h3>
        <p>
          You can connect another app, such as Claude, to your account, and company admins can create API keys
          for their company. A connected app can see and do what you can in Places, Please. What it does with that
          information is covered by that app's own privacy policy. You can disconnect apps under Account at any time.
        </p>
        <h3>Messages you send us</h3>
        <p>If you email us, we keep your message and our reply so we can help you.</p>
      </>
    ),
  },
  {
    id: "use",
    title: "How we use your information",
    body: (
      <>
        <ul>
          <li>To run the service: showing schedules and calls, collecting conflicts, sending invites, sign-in links, reminders and notices, and keeping show records.</li>
          <li>To process ticket orders: emailing tickets with a QR code for check-in at the door, handling refunds, and preventing fraud.</li>
          <li>To help your production keep people safe: emergency contacts, pickup lists and incident reports.</li>
          <li>To keep Places, Please secure, prevent abuse and fix problems.</li>
          <li>To understand which features are used so we can improve them.</li>
          <li>To answer your questions, and to meet our legal obligations.</li>
        </ul>
        <p>
          We do not sell your personal information, share it for advertising, or use it to build profiles of you
          for anyone else.
        </p>
      </>
    ),
  },
  {
    id: "see",
    title: "Who can see your information",
    body: (
      <>
        <h3>People in your shows</h3>
        <ul>
          <li>Everyone in a show sees the cast and crew list, the schedule and the calls they're part of.</li>
          <li>
            Show staff see each member's email and phone. Cast and crew see yours only if you choose to share it with
            the whole show. A minor's contact details are only ever shown to staff.
          </li>
          <li>
            Staff see your conflicts for their show. Other shows in the same company only see that you're "called
            elsewhere" at that time, without details.
          </li>
          <li>
            Staff of a show you're in can see your emergency contacts (and, for a minor, guardians and approved
            pickups) while that show is active. Medical notes are shown only to the staff members your show has given
            medical access. Every view is logged and shown to you.
          </li>
          <li>
            Incident reports are seen by the show's stage managers and director, staff given access to them, and the
            company's admins. If you send a report yourself, you see your own report and replies meant for you.
          </li>
          <li>Ticket orders are shared with the company running the show, which is the seller of the tickets.</li>
          <li>Audition sign-ups are seen only by the show's staff, and by you through the link we email you.</li>
          <li>Company admins can see their company's shows and their records.</li>
        </ul>
        <h3>Service providers</h3>
        <p>We use a small number of companies to run Places, Please. They handle information only to provide their service to us:</p>
        <ul>
          <li>
            Amazon Web Services (AWS), in the United States, for hosting, the database, file storage, sign-in, sending
            email and server logs.
          </li>
          <li>
            Google Firebase Cloud Messaging and Apple Push Notification service, to deliver notifications to the apps,
            and your browser maker's push service for notifications on the website.
          </li>
          <li>
            Stripe, to process ticket payments and pay companies. Stripe handles your payment details under its own{" "}
            <a href="https://stripe.com/privacy" target="_blank" rel="noreferrer">
              privacy policy
            </a>
            .
          </li>
          <li>Apple, Google and Facebook, only if you choose to sign in with them.</li>
        </ul>
        <h3>Other cases</h3>
        <p>
          We may share information if the law requires it, to protect someone's safety, or to protect Places, Please
          and its users from fraud or abuse. If Places, Please is ever transferred to someone else, your information
          would go with it under the protections in this policy, and we'd tell you first.
        </p>
      </>
    ),
  },
  {
    id: "children",
    title: "Children and minors",
    body: (
      <>
        <p>
          Places, Please accounts are for people 13 and older. Children under 13 often take part in youth
          productions; a parent or guardian should hold the account and fill in the child's details, and a parent or
          guardian should complete any audition sign-up for a child under 13. We don't knowingly collect personal
          information directly from children under 13. If you believe a child under 13 has given us information
          without a parent's or guardian's involvement, contact us at <ContactEmail /> and we'll delete it.
        </p>
        <p>
          For people under 18, Places, Please adds protections: their contact details are shown to staff only,
          staff can see their guardians and approved pickups at the end of rehearsal, and an incident report involving
          a minor can't be closed until someone records that a guardian was told.
        </p>
      </>
    ),
  },
  {
    id: "keep",
    title: "How long we keep information",
    body: (
      <>
        <table className="legal-table">
          <thead>
            <tr>
              <th>Information</th>
              <th>Kept</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Your account, profile, conflicts and settings</td>
              <td>Until you delete your account</td>
            </tr>
            <tr>
              <td>Safety info</td>
              <td>Until you remove it or delete your account. Staff can see it only while a show you're in is active.</td>
            </tr>
            <tr>
              <td>Log of who looked at your safety info</td>
              <td>One year</td>
            </tr>
            <tr>
              <td>Audition sign-ups and staff audition notes</td>
              <td>Until 30 days after the show's closing night</td>
            </tr>
            <tr>
              <td>Incident reports</td>
              <td>Seven years after they're filed, as a record of injuries and other incidents</td>
            </tr>
            <tr>
              <td>Show records (calls, reports, line notes, attendance)</td>
              <td>As long as the company uses Places, Please</td>
            </tr>
            <tr>
              <td>Ticket orders</td>
              <td>As long as needed for the company's and our accounting and tax records (usually seven years)</td>
            </tr>
            <tr>
              <td>Unused invitations</td>
              <td>30 days</td>
            </tr>
            <tr>
              <td>Usage data and server logs</td>
              <td>Up to 90 days</td>
            </tr>
          </tbody>
        </table>
        <p>
          When you delete your account, your email, sign-ins, profile, conflicts, sizes and measurements, safety
          info, costume notes and pictures, private notes, devices, calendar link and connected apps are deleted, and
          you're removed from every show and company. Records the production team kept for a show stay with the
          show, with your name replaced by "Former member". <Link to="/delete-account">More about deleting your account</Link>.
        </p>
        <p>
          A company's admins can ask us to delete their company's shows and records by contacting <ContactEmail />.
        </p>
      </>
    ),
  },
  {
    id: "choices",
    title: "Your choices and rights",
    body: (
      <>
        <ul>
          <li>See and correct your profile, conflicts, sizes and safety info in the app at any time.</li>
          <li>Choose whether your contact details are shared with your whole show or only its staff.</li>
          <li>See who has looked at your safety info, under Account.</li>
          <li>Turn notifications and reminder emails on or off, and remove devices, under Account.</li>
          <li>Turn off usage data under Account &gt; Usage data.</li>
          <li>Disconnect apps you've connected, under Account.</li>
          <li>Delete your account under Account &gt; Delete my account.</li>
        </ul>
        <p>
          You can also email <ContactEmail /> to ask for a copy of your information, or for us to correct or delete
          it. Depending on where you live, the law (for example, Iowa's and California's consumer privacy laws, or
          the GDPR in Europe) may give you these rights and others; we'll answer every request whether or not a law
          requires it. We may need to confirm your identity first. For a show's records, such as a rehearsal report
          that mentions you, we may ask the company that runs the show to help, since those records are theirs.
        </p>
        <p>
          Places, Please is run from the United States and your information is stored there. If you use it from
          elsewhere, your information is transferred to the United States.
        </p>
      </>
    ),
  },
  {
    id: "security",
    title: "How we protect information",
    body: (
      <p>
        Information is encrypted in transit (HTTPS) and at rest. Safety info is kept in a separate store that only
        the service itself can read, and access to it is logged. Sign-in links work once and expire after 15
        minutes, and API key secrets are stored only in a form that can't be turned back into the key. No system is
        perfectly secure; if a breach affects your information, we'll tell you as the law requires.
      </p>
    ),
  },
  {
    id: "changes",
    title: "Changes to this policy",
    body: (
      <p>
        We'll post any changes on this page and update the date at the top. If a change is significant, we'll also
        tell you in the app or by email before it takes effect.
      </p>
    ),
  },
  {
    id: "contact",
    title: "Contact us",
    body: (
      <p>
        {OPERATOR}, Places, Please, Iowa, United States. Email <ContactEmail />.
      </p>
    ),
  },
];
