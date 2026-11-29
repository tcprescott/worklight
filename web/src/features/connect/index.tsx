import { ConnectClaude } from "../../pages/ConnectClaude";
import type { Feature } from "../registry";

/** Signing apps such as Claude in with a Places, Please account. The /connect page itself is in App. */
const connect: Feature = {
  switch: "integrations",
  accountCards: [{ order: 50, render: (p) => <ConnectClaude onSaved={p.onSaved} /> }],
};
export default connect;
