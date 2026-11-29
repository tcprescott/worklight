import type { components } from "../../api-types";
import { e, request, show } from "../../http";

type Schemas = components["schemas"];
export type IncidentsPage = Schemas["IncidentsPage"];
export type IncidentView = Schemas["IncidentView"];
export type IncidentBody = Schemas["IncidentBody"];
export type CompanyIncidents = Schemas["CompanyIncidents"];
export type IncidentKind = IncidentView["kind"];

const one = (showId: string, id: string) => `${show(showId)}/incidents/${e(id)}`;

export const incidentsApi = {
  list: (showId: string) => request<IncidentsPage>("GET", `${show(showId)}/incidents`),
  file: (showId: string, body: IncidentBody) => request<IncidentView>("POST", `${show(showId)}/incidents`, body),
  get: (showId: string, id: string) => request<IncidentView>("GET", one(showId, id)),
  addNote: (showId: string, id: string, text: string, toReporter: boolean) =>
    request<IncidentView>("POST", `${one(showId, id)}/notes`, { text, toReporter }),
  guardianTold: (showId: string, id: string, userId: string, told: string, toldAt: string) =>
    request<IncidentView>("POST", `${one(showId, id)}/guardian`, { userId, told, toldAt }),
  setStatus: (showId: string, id: string, status: "open" | "resolved") =>
    request<IncidentView>("PUT", `${one(showId, id)}/status`, { status }),
  company: (theaterId: string) => request<CompanyIncidents>("GET", `/theaters/${e(theaterId)}/incidents`),
};

export const KINDS: { id: IncidentKind; label: string }[] = [
  { id: "injury", label: "Injury" },
  { id: "illness", label: "Illness" },
  { id: "hazard", label: "Hazard" },
  { id: "behavior", label: "Behavior" },
  { id: "property", label: "Property" },
  { id: "other", label: "Other" },
];

export const kindLabel = (k: IncidentKind) => KINDS.find((x) => x.id === k)?.label ?? k;
