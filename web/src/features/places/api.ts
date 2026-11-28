import type { components } from "../../api-types";
import { request, e, show } from "../../http";

type Schemas = components["schemas"];
export type PlacesView = Schemas["PlacesView"];
export type PlacesMarkView = Schemas["PlacesMarkView"];
export type PlacesMark = PlacesMarkView["mark"];
export type NudgeResult = Schemas["NudgeResult"];

export const placesApi = {
  night: (showId: string, date: string) => request<PlacesView>("GET", `${show(showId)}/places/${e(date)}`),
  setCurtain: (showId: string, date: string, curtain: string | null) =>
    request<PlacesView>("PUT", `${show(showId)}/places/${e(date)}/curtain`, { curtain }),
  sendCall: (showId: string, date: string, mark: PlacesMark) =>
    request<PlacesView>("POST", `${show(showId)}/places/${e(date)}/calls/${e(mark)}`),
  /** Leave userIds out to nudge everyone who isn't in yet. */
  nudge: (showId: string, date: string, userIds?: string[]) =>
    request<NudgeResult>("POST", `${show(showId)}/places/${e(date)}/nudge`, userIds ? { userIds } : {}),
};
