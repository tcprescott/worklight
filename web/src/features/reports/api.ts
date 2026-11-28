import type { components } from "../../api-types";
import { e, request, show } from "../../http";

type Schemas = components["schemas"];
export type ReportsHome = Schemas["ReportsHome"];
export type ReportSummary = Schemas["ReportSummary"];
export type ReportDetail = Schemas["ReportDetail"];
export type Report = Schemas["Report"];
export type ReportSection = Schemas["Section"];
export type CallOption = Schemas["CallOption"];
export type DeptNoteView = Schemas["DeptNoteView"];
export type DepartmentsView = Schemas["DepartmentsView"];
export type Department = Schemas["Department"];
export type NotesView = Schemas["NotesView"];
export type CreateReportBody = Schemas["CreateReportBody"];
export type UpdateReportBody = Schemas["UpdateReportBody"];
export type SendResult = Schemas["SendResult"];
export type DepartmentIn = Schemas["DepartmentIn"];

const reports = (showId: string) => `${show(showId)}/reports`;

export const reportsApi = {
  home: (showId: string) => request<ReportsHome>("GET", reports(showId)),
  create: (showId: string, body: CreateReportBody) => request<Report>("POST", reports(showId), body),
  get: (showId: string, id: string) => request<ReportDetail>("GET", `${reports(showId)}/${e(id)}`),
  update: (showId: string, id: string, body: UpdateReportBody) => request<Report>("PATCH", `${reports(showId)}/${e(id)}`, body),
  remove: (showId: string, id: string) => request<void>("DELETE", `${reports(showId)}/${e(id)}`),
  addNote: (showId: string, id: string, department: string, text: string) =>
    request<DeptNoteView[]>("POST", `${reports(showId)}/${e(id)}/notes`, { notes: [{ department, text }] }),
  removeNote: (showId: string, id: string, noteId: string) => request<void>("DELETE", `${reports(showId)}/${e(id)}/notes/${e(noteId)}`),
  send: (showId: string, id: string) => request<SendResult>("POST", `${reports(showId)}/${e(id)}/send`),
  setNoteStatus: (showId: string, noteId: string, status: "open" | "done") =>
    request<DeptNoteView>("PATCH", `${show(showId)}/dept-notes/${e(noteId)}`, { status }),
  openNotes: (showId: string, department?: string) =>
    request<NotesView>("GET", `${show(showId)}/dept-notes${department ? `?department=${e(department)}` : ""}`),
  departments: (showId: string) => request<DepartmentsView>("GET", `${show(showId)}/departments`),
  saveDepartments: (showId: string, departments: DepartmentIn[]) =>
    request<DepartmentsView>("PUT", `${show(showId)}/departments`, { departments }),
};
