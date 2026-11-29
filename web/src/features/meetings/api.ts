import type { components } from "../../api-types";
import { e, request, show } from "../../http";

type Schemas = components["schemas"];
export type MeetingsHome = Schemas["MeetingsHome"];
export type MeetingSummary = Schemas["MeetingSummary"];
export type MeetingDetail = Schemas["MeetingDetail"];
export type MeetingSection = Schemas["MeetingSection"];
export type MeetingPerson = Schemas["MeetingPerson"];
export type CreateMeetingBody = Schemas["CreateMeetingBody"];
export type UpdateMeetingBody = Schemas["UpdateMeetingBody"];
export type MeetingPublishResult = Schemas["MeetingPublishResult"];
export type DeptNoteView = Schemas["DeptNoteView"];

const meetings = (showId: string) => `${show(showId)}/meetings`;

export const meetingsApi = {
  home: (showId: string) => request<MeetingsHome>("GET", meetings(showId)),
  create: (showId: string, body: CreateMeetingBody) => request<MeetingDetail>("POST", meetings(showId), body),
  get: (showId: string, id: string) => request<MeetingDetail>("GET", `${meetings(showId)}/${e(id)}`),
  update: (showId: string, id: string, body: UpdateMeetingBody) => request<MeetingDetail>("PATCH", `${meetings(showId)}/${e(id)}`, body),
  addItem: (showId: string, id: string, department: string, text: string, ownerId?: string) =>
    request<DeptNoteView[]>("POST", `${meetings(showId)}/${e(id)}/items`, { items: [{ department, text, ownerId: ownerId || null }] }),
  removeItem: (showId: string, id: string, noteId: string) => request<void>("DELETE", `${meetings(showId)}/${e(id)}/items/${e(noteId)}`),
  publish: (showId: string, id: string) => request<MeetingPublishResult>("POST", `${meetings(showId)}/${e(id)}/publish`),
  // Marking an item done is the shared department-notes call, so it shows the same in reports.
  setItemStatus: (showId: string, noteId: string, status: "open" | "done") =>
    request<DeptNoteView>("PATCH", `${show(showId)}/dept-notes/${e(noteId)}`, { status }),
};
