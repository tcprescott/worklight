import type { components } from "../../api-types";
import { e, request, show } from "../../http";

type S = components["schemas"];
export type Notebook = S["Notebook"];
export type NotebookDay = S["NotebookDay"];
export type NotebookEntry = S["NotebookEntry"];
export type PersonalNote = S["PersonalNote"];
export type PersonalNoteBody = S["PersonalNoteBody"];
export type PersonalNoteKind = PersonalNote["kind"];

export const notebookApi = {
  notebook: (showId: string) => request<Notebook>("GET", `${show(showId)}/notebook`),
  add: (showId: string, body: PersonalNoteBody) => request<PersonalNote>("POST", `${show(showId)}/notebook`, body),
  remove: (showId: string, noteId: string) => request<void>("DELETE", `${show(showId)}/notebook/${e(noteId)}`),
};
