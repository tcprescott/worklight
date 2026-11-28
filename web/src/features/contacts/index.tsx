import type { Feature } from "../registry";
import { ContactCard } from "./ContactCard";
import { ContactsLink, ContactsPage } from "./ContactsPage";

const contacts: Feature = {
  // Everyone in the show can open it; what they see depends on what each person shared.
  showPages: [{ page: "contacts", allowed: () => true, render: (p) => <ContactsPage {...p} /> }],
  accountCards: [{ order: 15, render: (p) => <ContactCard onSaved={p.onSaved} /> }],
  showHome: [{ order: 45, render: ({ view }) => <ContactsLink showId={view.show.showId} /> }],
};
export default contacts;
