import type { components } from "../../api-types";
import { e, request, show } from "../../http";

type Schemas = components["schemas"];
export type PromptBook = Schemas["PromptBook"];
export type PromptBookScene = Schemas["PromptBookScene"];
export type Cue = Schemas["Cue"];
export type CueDept = Cue["dept"];
export type CueBody = Schemas["CueBody"];
export type UpdateCueBody = Schemas["UpdateCueBody"];
export type ImportResult = Schemas["ImportResult"];

export const DEPTS: { id: CueDept; label: string; name: string }[] = [
  { id: "lx", label: "LX", name: "Lights" },
  { id: "sq", label: "SQ", name: "Sound" },
  { id: "fly", label: "FLY", name: "Rail" },
  { id: "deck", label: "DECK", name: "Deck and shifts" },
  { id: "spot", label: "SPOT", name: "Follow spots" },
  { id: "video", label: "VIDEO", name: "Video" },
  { id: "other", label: "OTHER", name: "Other" },
];
export const deptLabel = (d: CueDept) => DEPTS.find((x) => x.id === d)?.label ?? d.toUpperCase();

export const promptBookApi = {
  book: (showId: string) => request<PromptBook>("GET", `${show(showId)}/cues`),
  create: (showId: string, body: CueBody) => request<Cue>("POST", `${show(showId)}/cues`, body),
  update: (showId: string, cueId: string, body: UpdateCueBody) => request<Cue>("PATCH", `${show(showId)}/cues/${e(cueId)}`, body),
  remove: (showId: string, cueId: string) => request<void>("DELETE", `${show(showId)}/cues/${e(cueId)}`),
  move: (showId: string, cueId: string, direction: "up" | "down") =>
    request<Cue[]>("POST", `${show(showId)}/cues/${e(cueId)}/move`, { direction }),
  importCsv: (showId: string, csv: string, replace: boolean) =>
    request<ImportResult>("POST", `${show(showId)}/cues/import`, { csv, replace }),
};

/** One GO: neighbouring cues on the same page and line are called together. */
export interface Step {
  cues: Cue[];
}

export function steps(cues: Cue[]): Step[] {
  const out: Step[] = [];
  for (const c of cues) {
    const last = out[out.length - 1]?.cues[0];
    if (last && c.line && last.line === c.line && (last.page ?? "") === (c.page ?? "")) out[out.length - 1]!.cues.push(c);
    else out.push({ cues: [c] });
  }
  return out;
}

/** "LX 47 + SQ F" */
export const stepName = (s: Step) => s.cues.map((c) => `${deptLabel(c.dept)} ${c.number}`).join(" + ");
