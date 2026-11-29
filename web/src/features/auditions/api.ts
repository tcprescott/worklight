import type { components } from "../../api-types";
import { ApiError, e, request, show } from "../../http";
import { siteUrl } from "../../lib/native";

type S = components["schemas"];
export type AuditionBoard = S["AuditionBoard"];
export type AuditionerView = S["AuditionerView"];
export type AuditionRole = S["AuditionRole"];
export type AuditionDay = S["AuditionDay"];
export type AuditionQuestion = S["AuditionQuestion"];
export type QuestionKind = AuditionQuestion["kind"];
export type QuestionBody = S["QuestionBody"];
export type SlotView = S["SlotView"];
export type StaffNote = S["StaffNote"];
export type PublicAudition = S["PublicAudition"];
export type SignupBody = S["SignupBody"];
export type SignupPage = S["SignupPage"];
export type MySignup = S["MySignup"];
export type SignedUp = S["SignedUp"];
export type SetupBody = S["SetupBody"];
export type AddSlotsBody = S["AddSlotsBody"];
export type UpdatePersonBody = S["UpdatePersonBody"];
export type NoteBody = S["NoteBody"];
export type Sent = S["Sent"];

const base = (showId: string) => `${show(showId)}/auditions`;

/** Calls that need no sign-in: the public form and an auditioner's own link. */
async function open<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(siteUrl(`/api/public${path}`), {
    method,
    headers: body !== undefined ? { "content-type": "application/json" } : {},
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const data = (await res.json().catch(() => ({}))) as { error?: string };
  if (!res.ok) throw new ApiError(res.status, data.error ?? `Request failed (${res.status})`);
  return data as T;
}

export const auditionsApi = {
  board: (showId: string) => request<AuditionBoard>("GET", base(showId)),
  setup: (showId: string, body: SetupBody) => request<AuditionBoard>("PATCH", base(showId), body),
  newLink: (showId: string) => request<AuditionBoard>("POST", `${base(showId)}/link`),
  addSlots: (showId: string, body: AddSlotsBody) => request<AuditionBoard>("POST", `${base(showId)}/slots`, body),
  deleteSlot: (showId: string, slotId: string) => request<AuditionBoard>("DELETE", `${base(showId)}/slots/${e(slotId)}`),
  walkIn: (showId: string, body: SignupBody) => request<AuditionerView>("POST", `${base(showId)}/people`, body),
  update: (showId: string, personId: string, body: UpdatePersonBody) =>
    request<AuditionerView>("PATCH", `${base(showId)}/people/${e(personId)}`, body),
  remove: (showId: string, personId: string) => request<void>("DELETE", `${base(showId)}/people/${e(personId)}`),
  note: (showId: string, personId: string, body: NoteBody) =>
    request<AuditionerView>("PUT", `${base(showId)}/people/${e(personId)}/note`, body),
  sendCallbacks: (showId: string) => request<Sent>("POST", `${base(showId)}/callbacks/send`),
  postCast: (showId: string, thankOthers: boolean) => request<Sent>("POST", `${base(showId)}/cast`, { thankOthers }),

  publicForm: (token: string) => open<PublicAudition>("GET", `/auditions/${e(token)}`),
  signUp: (token: string, body: SignupBody) => open<SignedUp>("POST", `/auditions/${e(token)}`, body),
  mySignup: (token: string) => open<SignupPage>("GET", `/audition-signups/${e(token)}`),
  updateSignup: (token: string, body: SignupBody) => open<SignupPage>("PUT", `/audition-signups/${e(token)}`, body),
  cancelSignup: (token: string) => open<SignupPage>("DELETE", `/audition-signups/${e(token)}`),
};
