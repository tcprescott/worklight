import { request, e, show } from "../../http";
import type {
  CreateLineNoteSetBody,
  LineNote,
  LineNoteSet,
  LineNoteSetDetail,
  LineNotesHome,
  NoteFields,
  ReleaseResult,
} from "../../types";

export const lineNotesApi = {
  lineNotes: (showId: string) => request<LineNotesHome>("GET", `${show(showId)}/notes`),
  createLineNoteSet: (showId: string, input: CreateLineNoteSetBody) =>
    request<LineNoteSet>("POST", `${show(showId)}/notes`, input),
  lineNoteSet: (showId: string, setId: string) => request<LineNoteSetDetail>("GET", `${show(showId)}/notes/${e(setId)}`),
  deleteLineNoteSet: (showId: string, setId: string) => request<void>("DELETE", `${show(showId)}/notes/${e(setId)}`),
  addLineNotes: (showId: string, setId: string, notes: NoteFields[]) =>
    request<LineNote[]>("POST", `${show(showId)}/notes/${e(setId)}/notes`, { notes }),
  deleteLineNote: (showId: string, setId: string, noteId: string) =>
    request<void>("DELETE", `${show(showId)}/notes/${e(setId)}/notes/${e(noteId)}`),
  releaseLineNotes: (showId: string, setId: string) =>
    request<ReleaseResult>("POST", `${show(showId)}/notes/${e(setId)}/release`),
};
