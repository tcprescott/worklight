import { request, requestText, publicGet, e, show } from "./http";
import type {
  Act,
  AddPushDeviceBody,
  Admin,
  FeatureSwitch,
  ApiKey,
  AuthorizeRequest,
  AuthorizeResult,
  Breakdown,
  CalendarLinks,
  Call,
  Character,
  ConnectInfo,
  CreateApiKeyBody,
  CreateCallBody,
  CreateCharacterBody,
  CreateInviteBody,
  CreateSceneBody,
  CreateShowBody,
  DateBody,
  DateConflict,
  InviteAccepted,
  InvitePreview,
  InviteSent,
  Me,
  Member,
  MemberConflicts,
  MyCall,
  MyConflicts,
  NewApiKey,
  NotifyPrefs,
  PublishResult,
  PushDevice,
  PushStatus,
  SaveConflictsBody,
  Scene,
  ScheduleView,
  Show,
  ShowDay,
  ShowView,
  Suggestions,
  TechCallsBody,
  Theater,
  TheaterView,
  UpdateCallBody,
  UpdateCharacterBody,
  UpdateMemberBody,
  UpdateSceneBody,
  UpdateShowBody,
  User,
  WeeklyBody,
  WeeklyConflict,
} from "./types";

export { ApiError } from "./http";

/** Core API calls. A feature's own calls live in src/features/<name>/api.ts. */
export const api = {
  // Account
  me: () => request<Me>("GET", "/me"),
  updateName: (name: string) => request<User>("PATCH", "/me", { name }),
  updatePrefs: (prefs: NotifyPrefs) => request<User>("PATCH", "/me", { prefs }),
  deleteAccount: (email: string) => request<void>("POST", "/me/delete", { email }),
  pushStatus: () => request<PushStatus>("GET", "/me/push"),
  addPushDevice: (body: AddPushDeviceBody) => request<PushDevice>("PUT", "/me/push/devices", body),
  removePushDevice: (deviceId: string) => request<void>("DELETE", `/me/push/devices/${e(deviceId)}`),
  testPush: (deviceId?: string) => request<{ sent: number }>("POST", "/me/push/test", { deviceId }),
  // Company
  createTheater: (name: string, title?: string) => request<Theater>("POST", "/theaters", { name, title }),
  theater: (theaterId: string) => request<TheaterView>("GET", `/theaters/${e(theaterId)}`),
  addAdmin: (theaterId: string, body: { email: string; name?: string; title?: string }) =>
    request<Admin[]>("POST", `/theaters/${e(theaterId)}/admins`, body),
  removeAdmin: (theaterId: string, userId: string) =>
    request<Admin[]>("DELETE", `/theaters/${e(theaterId)}/admins/${e(userId)}`),
  // Company feature switches (admins only).
  featureSwitches: (theaterId: string) => request<FeatureSwitch[]>("GET", `/theaters/${e(theaterId)}/features`),
  setFeatureSwitches: (theaterId: string, changes: Record<string, boolean>) =>
    request<FeatureSwitch[]>("PATCH", `/theaters/${e(theaterId)}/features`, changes),
  // Company API keys (admins only). The secret comes back once, when the key is made.
  myConnections: () => request<ApiKey[]>("GET", "/me/connections"),
  disconnect: (keyId: string) => request<void>("DELETE", `/me/connections/${e(keyId)}`),
  connectInfo: (req: AuthorizeRequest) => request<ConnectInfo>("POST", "/oauth/connect-info", req),
  authorizeApp: (req: AuthorizeRequest, approve: boolean) => request<AuthorizeResult>("POST", "/oauth/authorize", { ...req, approve }),
  apiKeys: (theaterId: string) => request<ApiKey[]>("GET", `/theaters/${e(theaterId)}/api-keys`),
  createApiKey: (theaterId: string, body: CreateApiKeyBody) =>
    request<NewApiKey>("POST", `/theaters/${e(theaterId)}/api-keys`, body),
  revokeApiKey: (theaterId: string, keyId: string) =>
    request<void>("DELETE", `/theaters/${e(theaterId)}/api-keys/${e(keyId)}`),
  createShow: (theaterId: string, input: CreateShowBody) => request<Show>("POST", `/theaters/${e(theaterId)}/shows`, input),
  // Show
  show: (showId: string) => request<ShowView>("GET", show(showId)),
  updateShow: (showId: string, input: UpdateShowBody) => request<Show>("PATCH", show(showId), input),
  archiveShow: (showId: string) => request<Show>("POST", `${show(showId)}/archive`),
  restoreShow: (showId: string) => request<Show>("POST", `${show(showId)}/restore`),
  // People
  members: (showId: string) => request<Member[]>("GET", `${show(showId)}/members`),
  updateMember: (showId: string, userId: string, input: UpdateMemberBody) =>
    request<Member>("PATCH", `${show(showId)}/members/${e(userId)}`, input),
  removeMember: (showId: string, userId: string) => request<void>("DELETE", `${show(showId)}/members/${e(userId)}`),
  invite: (showId: string, input: CreateInviteBody) => request<InviteSent>("POST", `${show(showId)}/invites`, input),
  remind: (showId: string, userIds?: string[]) =>
    request<{ invitesResent: number; conflictReminders: number }>("POST", `${show(showId)}/remind`, { userIds }),
  join: (showId: string) => request<InviteAccepted>("POST", `${show(showId)}/join`),
  acceptInvite: (token: string) => request<InviteAccepted>("POST", `/invites/${e(token)}/accept`),
  previewInvite: (token: string) => publicGet<InvitePreview>(`/invites/${e(token)}`),
  // Breakdown
  breakdown: (showId: string) => request<Breakdown>("GET", `${show(showId)}/breakdown`),
  createAct: (showId: string, name: string) => request<Act>("POST", `${show(showId)}/acts`, { name }),
  updateAct: (showId: string, actId: string, name: string) => request<Act>("PATCH", `${show(showId)}/acts/${e(actId)}`, { name }),
  deleteAct: (showId: string, actId: string) => request<void>("DELETE", `${show(showId)}/acts/${e(actId)}`),
  createScene: (showId: string, input: CreateSceneBody) => request<Scene>("POST", `${show(showId)}/scenes`, input),
  updateScene: (showId: string, sceneId: string, input: UpdateSceneBody) =>
    request<Scene>("PATCH", `${show(showId)}/scenes/${e(sceneId)}`, input),
  deleteScene: (showId: string, sceneId: string) => request<void>("DELETE", `${show(showId)}/scenes/${e(sceneId)}`),
  setAppearance: (showId: string, sceneId: string, charId: string, on: boolean) =>
    request<void>(on ? "PUT" : "DELETE", `${show(showId)}/scenes/${e(sceneId)}/characters/${e(charId)}`),
  createCharacter: (showId: string, input: CreateCharacterBody) => request<Character>("POST", `${show(showId)}/characters`, input),
  updateCharacter: (showId: string, charId: string, input: UpdateCharacterBody) =>
    request<Character>("PATCH", `${show(showId)}/characters/${e(charId)}`, input),
  deleteCharacter: (showId: string, charId: string) => request<void>("DELETE", `${show(showId)}/characters/${e(charId)}`),
  reorder: (showId: string, kind: "acts" | "scenes" | "characters", ids: string[]) =>
    request<Breakdown>("POST", `${show(showId)}/reorder/${kind}`, { ids }),
  // Conflicts
  myConflicts: () => request<MyConflicts>("GET", "/me/conflicts"),
  saveConflicts: (input: Partial<SaveConflictsBody>) => request<MyConflicts>("POST", "/me/conflicts", input),
  putWeekly: (weekday: number, input: WeeklyBody) => request<WeeklyConflict>("PUT", `/me/conflicts/weekly/${weekday}`, input),
  deleteWeekly: (weekday: number) => request<void>("DELETE", `/me/conflicts/weekly/${weekday}`),
  putDate: (date: string, input: DateBody) => request<DateConflict>("PUT", `/me/conflicts/dates/${e(date)}`, input),
  deleteDate: (date: string) => request<void>("DELETE", `/me/conflicts/dates/${e(date)}`),
  myDays: () => request<ShowDay[]>("GET", "/me/days"),
  showConflicts: (showId: string) => request<MemberConflicts[]>("GET", `${show(showId)}/conflicts`),
  // Schedule. Staff get working copies with warnings; everyone else gets the published schedule.
  /** Leave out from and to for the week holding today (the server's today). */
  schedule: (showId: string, from?: string, to?: string) =>
    request<ScheduleView>("GET", `${show(showId)}/schedule${from && to ? `?from=${e(from)}&to=${e(to)}` : ""}`),
  suggestions: (showId: string, date: string, from?: string, to?: string) =>
    request<Suggestions>(
      "GET",
      `${show(showId)}/schedule/suggestions?date=${e(date)}${from && to ? `&from=${e(from)}&to=${e(to)}` : ""}`,
    ),
  addSceneToNight: (showId: string, date: string, sceneId: string, callId?: string) =>
    request<Call>("POST", `${show(showId)}/schedule/${e(date)}/scenes`, { sceneId, callId }),
  publish: (showId: string, from: string, to: string) =>
    request<PublishResult>("POST", `${show(showId)}/schedule/publish`, { from, to }),
  createCall: (showId: string, input: CreateCallBody) => request<Call>("POST", `${show(showId)}/calls`, input),
  updateCall: (showId: string, callId: string, input: UpdateCallBody) =>
    request<Call>("PATCH", `${show(showId)}/calls/${e(callId)}`, input),
  deleteCall: (showId: string, callId: string) => request<void>("DELETE", `${show(showId)}/calls/${e(callId)}`),
  createTechCalls: (showId: string, input: TechCallsBody) => request<Call[]>("POST", `${show(showId)}/tech-calls`, input),
  myCalls: (showId?: string) => request<MyCall[]>("GET", `/me/calls${showId ? `?showId=${e(showId)}` : ""}`),
  // Calendar: a private feed of every call that needs me, and one call as a file.
  calendarLinks: () => request<CalendarLinks>("GET", "/me/calendar"),
  rotateCalendar: () => request<CalendarLinks>("POST", "/me/calendar/rotate"),
  callIcs: (callId: string) => requestText("GET", `/me/calls/${e(callId)}.ics`),
};
