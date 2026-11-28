import { ConnectClaude } from "../../pages/ConnectClaude";
import type { Feature } from "../registry";

/** Signing apps such as Claude in with a Worklight account. The /connect page itself is in App. */
const connect: Feature = {
  accountCards: [{ order: 50, render: (p) => <ConnectClaude onSaved={p.onSaved} /> }],
};
export default connect;
