import { Link } from "../../router";
import type { Feature } from "../registry";
import { CallingPage } from "./Calling";
import { PromptBookPage } from "./PromptBook";

const promptBook: Feature = {
  switch: "prompt_book",
  // Staff edit the cue sheet and call the show; crew (board ops, rail, deck) read it.
  showPages: [
    {
      page: "cues",
      allowed: (view) => view.role === "staff" || view.role === "crew",
      render: (p) => (p.sub === "call" ? <CallingPage {...p} /> : <PromptBookPage {...p} />),
    },
  ],
  staffTabs: [{ id: "cues", label: "Cues", icon: "cue", group: "production", order: 75 }],
  showHome: [
    {
      order: 30,
      render: ({ view }) =>
        view.role === "crew" ? (
          <div className="actor-section">
            <Link to={`/shows/${view.show.showId}/cues`} className="btn btn-block">
              Prompt book and cues
            </Link>
          </div>
        ) : null,
    },
  ],
};
export default promptBook;
