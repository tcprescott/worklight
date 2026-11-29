import { Link } from "../../router";
import { ContactEmail, LegalPage, OPERATOR, type LegalSection } from "./LegalPage";

/** /terms. Signing in counts as agreeing (see the line under the sign-in buttons in pages/SignIn.tsx). */
export function Terms() {
  return (
    <LegalPage
      title="Terms of Use"
      gist={[
        "Places, Please is a tool for running theater productions. Use it for that, and treat the people in your shows and their information with care.",
        "You must be 13 or older to have an account. Under 18, you need a parent's or guardian's OK.",
        "What you add stays yours. You let us store and show it so the service works.",
        "Apps and scripts may only use Places, Please through our supported API and MCP connections, not by scraping or automating the website or apps.",
        "If a company sells tickets here, the company is the seller. Paying online may add a convenience fee, always shown before you buy, and there's always a way to get tickets without one.",
        "It's free for companies for now and provided as is, with no warranties except where the law requires them. It doesn't replace calling emergency services.",
        "These terms are governed by Iowa law.",
      ]}
      sections={SECTIONS}
      other={<Link to="/privacy">Privacy Policy</Link>}
    />
  );
}

const SECTIONS: LegalSection[] = [
  {
    id: "agreement",
    title: "Agreeing to these terms",
    body: (
      <>
        <p>
          Places, Please is a show management service run by {OPERATOR}, an individual based in Iowa, United States
          ("we", "us"). These terms are an agreement between you and us about using the Places, Please website and
          its iOS and Android apps (together, the "service").
        </p>
        <p>
          By signing in or otherwise using the service, you agree to these terms and to our{" "}
          <Link to="/privacy">Privacy Policy</Link>. If you use Places, Please for a theater company, school or other
          group, you confirm you're allowed to agree on its behalf, and "you" includes that group. If you don't agree,
          don't use the service.
        </p>
      </>
    ),
  },
  {
    id: "eligibility",
    title: "Who can use Places, Please",
    body: (
      <ul>
        <li>You must be at least 13 years old to have an account.</li>
        <li>If you're under 18, a parent or guardian must agree to these terms for you and is responsible for your use.</li>
        <li>
          A child under 13 may take part in a production only through a parent's or guardian's account, and a parent
          or guardian must complete any audition sign-up for them.
        </li>
        <li>You can't use the service if we've previously closed your account for breaking these terms.</li>
      </ul>
    ),
  },
  {
    id: "account",
    title: "Your account",
    body: (
      <p>
        You sign in with a link we email you, or with Apple, Google or Facebook. Keep access to your email and those
        accounts secure, since anyone who can open your sign-in emails can sign in as you. You're responsible for
        what happens under your account. Give us accurate information, and tell us at <ContactEmail /> if you think
        someone else has used your account.
      </p>
    ),
  },
  {
    id: "companies",
    title: "Companies, shows and staff",
    body: (
      <>
        <p>If you're an admin or staff member of a company or show, you also agree that:</p>
        <ul>
          <li>
            Your company has legally licensed the rights to produce each show it runs in Places, Please, and has paid,
            or will pay, the royalties and fees that license requires.
          </li>
          <li>
            Any script material you upload (such as script pages, lines, lyrics or scores in line notes, the prompt
            book or elsewhere) is made available only to people who hold licensed copies of that script under your
            production's license.
          </li>
          <li>You'll invite only people who are part of your production, and give access only to people who need it.</li>
          <li>
            You have permission, and any consent the law requires (including a parent's or guardian's for minors), for
            the information about other people that you add, such as emergency contacts, guardians, pickups, audition
            details and incident reports.
          </li>
          <li>
            You'll use safety info, medical notes and incident reports only to keep your production safe, and grant
            medical access only to people who need it.
          </li>
          <li>
            Your company remains responsible for its own safety procedures, supervision of minors, record-keeping and
            legal duties, such as reporting injuries or suspected abuse. Places, Please helps you keep records; it
            doesn't take on those responsibilities.
          </li>
        </ul>
      </>
    ),
  },
  {
    id: "emergencies",
    title: "Not for emergencies",
    body: (
      <p>
        Places, Please is not an emergency service. In an emergency, call 911 or your local emergency number. Don't
        rely on notifications, reminders or the app being available to keep anyone safe: messages can be delayed or
        fail, and the service can be unavailable.
      </p>
    ),
  },
  {
    id: "content",
    title: "Your content",
    body: (
      <>
        <p>
          You keep ownership of what you add to Places, Please, such as conflicts, notes, reports, scripts, cues and
          pictures ("your content"). You give us a worldwide, non-exclusive, royalty-free license to store, copy,
          display and process your content only as needed to run the service for you and the people you share it
          with, and to keep it as described in the Privacy Policy. This license ends when your content is deleted,
          except for copies other people in your shows still rely on, which stay as the Privacy Policy describes.
        </p>
        <p>
          You're responsible for your content and must have the right to add it. In particular, scripts, scores and
          other material for a production are usually protected by copyright: only add what your license for the show
          allows.
        </p>
      </>
    ),
  },
  {
    id: "acceptable-use",
    title: "Acceptable use",
    body: (
      <>
        <p>Don't use Places, Please to:</p>
        <ul>
          <li>Break the law, or help anyone else break it.</li>
          <li>Harass, threaten, bully or discriminate against anyone, or post sexual content involving minors.</li>
          <li>Add other people's information without permission, or use information from the service for anything other than your production.</li>
          <li>Send spam, including invitations or messages to people who aren't part of your production.</li>
          <li>Get into accounts, shows or data you weren't given access to, or get around limits or security measures.</li>
          <li>Upload viruses or harmful code, or disrupt or overload the service.</li>
          <li>Copy, sell or resell the service, or reverse-engineer it except where the law allows.</li>
        </ul>
        <h3>Programmatic access</h3>
        <p>
          Programmatic access to Places, Please is permitted only through our supported API and MCP access: the
          public API with an API key a company admin creates, and apps you connect to your account through the
          supported sign-in for connected apps (such as Claude). Don't access the service with bots, scrapers,
          crawlers, scripts that drive the website or apps, unofficial clients, or by calling the service's internal
          interfaces directly. When you use the supported API or MCP access, stay within its rate limits, keep keys
          and tokens secret, and remember that any app you connect acts as you and is your responsibility. We may
          revoke a key or connection that's misused.
        </p>
      </>
    ),
  },
  {
    id: "third-party",
    title: "Other services",
    body: (
      <p>
        Payments through Stripe, signing in with Apple, Google or Facebook, notifications delivered through Apple and Google, calendar apps you
        subscribe from, and apps you connect are provided by other companies under their own terms. We aren't
        responsible for them.
      </p>
    ),
  },
  {
    id: "fees",
    title: "Fees",
    body: (
      <p>
        Places, Please is free for companies and their members to use for now. Online ticket sales carry a convenience
        fee, paid by the buyer or by the company, described under Ticket sales. We may introduce paid plans or paid features later. If we
        do, we'll tell you in advance, and we'll never charge you without your agreement.
      </p>
    ),
  },
  {
    id: "tickets",
    title: "Ticket sales",
    body: (
      <>
        <p>
          A company can choose to sell tickets for its performances through Places, Please. It's optional: a company
          never has to, and may also sell tickets elsewhere or at the door.
        </p>
        <h3>Who you're buying from</h3>
        <p>
          The company putting on the show is the seller and merchant of record for its tickets. Places, Please is a
          technology provider that runs the box office for the company; we aren't a party to the sale of a ticket.
          The company is responsible for its performances, including the event itself, the venue and the accuracy of
          what it lists.
        </p>
        <h3>Payments</h3>
        <p>
          Card payments are processed by Stripe. Companies that sell tickets connect a Stripe account through Stripe
          Connect and must accept Stripe's{" "}
          <a href="https://stripe.com/connect-account/legal" target="_blank" rel="noreferrer">
            Connected Account Agreement
          </a>{" "}
          (which includes the Stripe Services Agreement). Stripe pays ticket money out to the company.
        </p>
        <h3>Convenience fee</h3>
        <ul>
          <li>
            If you choose to pay online, you pay us a convenience fee on top of the ticket price, unless the company
            includes it in its prices. Unless a different amount is shown, it's US$1.00 per ticket plus 3% of the
            order. The fee is always shown before you pay.
          </li>
          <li>
            A company may choose to include the convenience fee in its online ticket prices. Then you pay nothing extra
            for buying online, and the company pays the fee out of its proceeds from each online sale.
          </li>
          <li>Each company sets its own prices, and may charge a different price at the door than online.</li>
          <li>
            Where the fee is charged to you, there's always a way to get tickets without it: reserve online and pay at the door, or buy at the box
            office, at the company's door price.
          </li>
          <li>
            We set the fee. We may set different rates for different companies, and may change it with notice; a
            change never affects an order already placed. We pay the card processing fees out of the convenience fee.
          </li>
        </ul>
        <h3>Refunds and cancellations</h3>
        <ul>
          <li>Each company sets its own refund policy and refunds the ticket price under it.</li>
          <li>
            A convenience fee you paid isn't refundable, except that if a performance is canceled, you get everything
            back, including the fee.
          </li>
        </ul>
        <h3>Companies that sell tickets also agree that</h3>
        <ul>
          <li>
            They're responsible for disputed payments (chargebacks), including the disputed amount and Stripe's dispute
            fees, and we may recover those from the company's payouts.
          </li>
          <li>
            If they include the convenience fee in their prices, we deduct it from their proceeds on each online sale,
            and they can see what they'll receive per ticket before they publish their prices.
          </li>
          <li>
            If they cancel a performance, they're responsible for the costs of refunding it, including the
            convenience fees refunded to buyers and any card processing fees that aren't returned, and we may recover
            those from the company's payouts.
          </li>
          <li>
            They're responsible for any sales, amusement, admissions or similar taxes on their tickets, and for
            complying with the laws that apply to their events.
          </li>
        </ul>
        <h3>Your tickets</h3>
        <p>
          Tickets are emailed with a QR code that's scanned at the door. Anyone with the code can use it, so keep it
          like cash.
        </p>
      </>
    ),
  },
  {
    id: "changes-to-service",
    title: "Changes to the service",
    body: (
      <p>
        We may add, change or remove features, or stop offering the service. If we plan to shut Places, Please down,
        we'll give reasonable notice so companies can save what they need.
      </p>
    ),
  },
  {
    id: "ending",
    title: "Ending your use",
    body: (
      <p>
        You can stop using Places, Please and delete your account at any time under Account &gt; Delete my account (
        <Link to="/delete-account">what's deleted</Link>). We may suspend or close an account, company or connection
        that breaks these terms or puts other people or the service at risk; where it's reasonable, we'll tell you
        first and give you a chance to fix the problem. The sections on your content, no warranty, limit of liability,
        claims, governing law and general terms continue after your use ends.
      </p>
    ),
  },
  {
    id: "app-stores",
    title: "The iOS and Android apps",
    body: (
      <>
        <p>
          If you got the app from Apple's App Store or Google Play, these terms are between you and us, not Apple or
          Google, and we, not they, are responsible for the app and its support. You may use the app on devices you
          own or control as the store's rules allow.
        </p>
        <p>
          For the iOS app: Apple has no obligation to provide maintenance or support for it; if the app fails to meet
          any warranty that applies, you may notify Apple, which may refund the purchase price (if any), and Apple has
          no other warranty obligation for it; Apple isn't responsible for any claims about the app, including product
          liability, legal or regulatory claims, or claims that the app infringes someone's intellectual property;
          and Apple and its subsidiaries are third-party beneficiaries of these terms and may enforce them against
          you. You confirm you're not in a country under a US government embargo, or on a US government list of
          prohibited or restricted parties.
        </p>
      </>
    ),
  },
  {
    id: "warranty",
    title: "No warranty",
    body: (
      <p className="legal-caps">
        Places, Please is provided "as is" and "as available". We make no warranties, express or implied, including
        any warranty of merchantability, fitness for a particular purpose, title, non-infringement, accuracy or
        uninterrupted or error-free operation, except to the extent the law requires. Some places don't allow
        excluding certain warranties, so some of this may not apply to you.
      </p>
    ),
  },
  {
    id: "liability",
    title: "Limit of liability",
    body: (
      <p className="legal-caps">
        To the fullest extent the law allows, we aren't liable for any indirect, incidental, special, consequential or
        punitive damages, or for lost data, profits or goodwill, arising from or related to the service or these
        terms, even if we were told they were possible. Our total liability for all claims about the service is
        limited to the greater of the amount you paid us for it in the 12 months before the claim, or US$50. Nothing
        in these terms limits liability that the law doesn't allow to be limited.
      </p>
    ),
  },
  {
    id: "indemnity",
    title: "Your responsibility for claims",
    body: (
      <p>
        If someone makes a claim against us because of your content, your use of the service, or your breaking these
        terms or the law, you agree to cover our reasonable costs and losses from that claim, to the extent the law
        allows.
      </p>
    ),
  },
  {
    id: "law",
    title: "Governing law and disputes",
    body: (
      <p>
        These terms are governed by the laws of the State of Iowa, United States, without regard to its conflict of
        laws rules. Any dispute about the service or these terms will be heard only in the state or federal courts
        located in Iowa, and you and we agree to those courts' jurisdiction. Either of us may still bring a claim in
        small claims court where it qualifies. Before going to court, please contact us at <ContactEmail /> so we can
        try to sort it out.
      </p>
    ),
  },
  {
    id: "changes",
    title: "Changes to these terms",
    body: (
      <p>
        We may update these terms. We'll post changes on this page and update the date at the top, and tell you in the
        app or by email before a significant change takes effect. If you keep using Places, Please after a change
        takes effect, you accept the updated terms.
      </p>
    ),
  },
  {
    id: "general",
    title: "General",
    body: (
      <p>
        These terms and the Privacy Policy are the whole agreement between you and us about the service. If any part
        is found unenforceable, the rest still applies. If we don't enforce a part right away, we haven't given up the
        right to later. You may not transfer these terms to someone else; we may transfer them if Places, Please is
        transferred, and we'll tell you if that happens.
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
