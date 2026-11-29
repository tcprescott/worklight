import type { components } from "../../api-types";
import { request, show } from "../../http";

type Schemas = components["schemas"];
export type MyContact = Schemas["MyContact"];
export type MyContactBody = Schemas["MyContactBody"];
export type ContactSheet = Schemas["ContactSheet"];
export type ContactRow = Schemas["ContactRow"];
export type Audiences = Schemas["Audiences"];
export type AudienceGroup = Schemas["AudienceGroup"];

export const contactsApi = {
  myContact: () => request<MyContact>("GET", "/me/contact"),
  saveMyContact: (body: MyContactBody) => request<MyContact>("PUT", "/me/contact", body),
  sheet: (showId: string) => request<ContactSheet>("GET", `${show(showId)}/contacts`),
  audiences: (showId: string) => request<Audiences>("GET", `${show(showId)}/notices/audiences`),
};
