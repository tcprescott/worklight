import type {
  AuthorizeRequest,
  AuthorizeResult,
  ConnectInfo,
  CreateLineNoteSetBody,
  LineNote,
  LineNoteSet,
  LineNoteSetDetail,
  LineNotesHome,
  NoteFields,
  ReleaseResult,
  CreateItemBody,
  CreateStockBody,
  ItemView,
  KeeperView,
  MeasurementSheet,
  MyItems,
  Photo,
  PullBody,
  PutKeeperBody,
  SaveSheetBody,
  SheetRow,
  Stock,
  StockItemView,
  Tracker,
  UpdateItemBody,
  UpdateStockBody,
  AddStrikeTaskBody,
  StrikeChecklist,
  StrikeTask,
  StrikeTemplate,
  StrikeTemplateLine,
  UpdateStrikeTaskBody,
  Act,
  Admin,
  ApiKey,
  CreateApiKeyBody,
  NewApiKey,
  AbsenceBody,
  Attendance,
  MyAttendance,
  Breakdown,
  CalendarLinks,
  Callboard,
  Notice,
  NotifyPrefs,
  PushStatus,
  PushDevice,
  AddPushDeviceBody,
  PostNoticeBody,
  UpdateNoticeBody,
  Call,
  CheckIn,
  CheckInResult,
  CheckInStatus,
  CreateCallBody,
  MyCall,
  PublishResult,
  ScheduleView,
  Suggestions,
  TechCallsBody,
  UpdateCallBody,
  Character,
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
  MyConflicts,
  SaveConflictsBody,
  Scene,
  Show,
  ShowDay,
  ShowView,
  Theater,
  TheaterView,
  UpdateCharacterBody,
  UpdateMemberBody,
  UpdateSceneBody,
  UpdateShowBody,
  User,
  WeeklyBody,
  WeeklyConflict,
  SafetyInfo,
  SafetyBody,
  SafetyAccessView,
  ShowSafetyPage,
  MemberMedical,
} from "./types";
import { getIdToken } from "./auth";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown, retried = false): Promise<T> {
  const token = await getIdToken(retried);
  if (!token) throw new ApiError(401, "Sign in required");
  const res = await fetch(`/api${path}`, {
    method,
    headers: { authorization: `Bearer ${token}`, ...(body !== undefined ? { "content-type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401 && !retried) return request<T>(method, path, body, true);
  if (res.status === 204) return undefined as T;
  const data = (await res.json().catch(() => ({}))) as { error?: string };
  if (!res.ok) throw new ApiError(res.status, data.error ?? `Request failed (${res.status})`);
  return data as T;
}

/** Sends a picture as the raw body (the API stores it and returns its id and a link). */
async function upload(path: string, blob: Blob, retried = false): Promise<Photo> {
  const token = await getIdToken(retried);
  if (!token) throw new ApiError(401, "Sign in required");
  const res = await fetch(`/api${path}`, {
    method: "POST",
    headers: { authorization: `Bearer ${token}`, "content-type": blob.type || "image/jpeg" },
    body: blob,
  });
  if (res.status === 401 && !retried) return upload(path, blob, true);
  const data = (await res.json().catch(() => ({}))) as { error?: string };
  if (!res.ok) throw new ApiError(res.status, data.error ?? `Upload failed (${res.status})`);
  return data as Photo;
}

async function requestText(method: string, path: string): Promise<string> {
  const token = await getIdToken();
  if (!token) throw new ApiError(401, "Sign in required");
  const res = await fetch(`/api${path}`, { method, headers: { authorization: `Bearer ${token}` } });
  if (!res.ok) throw new ApiError(res.status, `Request failed (${res.status})`);
  return res.text();
}

async function publicGet<T>(path: string): Promise<T> {
  const res = await fetch(`/api/public${path}`);
  const data = (await res.json().catch(() => ({}))) as { error?: string };
  if (!res.ok) throw new ApiError(res.status, data.error ?? `Request failed (${res.status})`);
  return data as T;
}

const e = encodeURIComponent;
const show = (id: string) => `/shows/${e(id)}`;

export const api = {
  // Costumes and props
  tracker: (showId: string) => request<Tracker>("GET", `${show(showId)}/wardrobe`),
  createItem: (showId: string, body: CreateItemBody) => request<ItemView>("POST", `${show(showId)}/wardrobe/items`, body),
  updateItem: (showId: string, itemId: string, body: UpdateItemBody) =>
    request<ItemView>("PATCH", `${show(showId)}/wardrobe/items/${e(itemId)}`, body),
  deleteItem: (showId: string, itemId: string) => request<void>("DELETE", `${show(showId)}/wardrobe/items/${e(itemId)}`),
  pullFromStock: (showId: string, body: PullBody) => request<ItemView>("POST", `${show(showId)}/wardrobe/pull`, body),
  myItems: (showId: string) => request<MyItems>("GET", `${show(showId)}/wardrobe/mine`),
  uploadShowPhoto: (showId: string, blob: Blob) => upload(`${show(showId)}/photos`, blob),
  measurementSheets: (showId: string) => request<SheetRow[]>("GET", `${show(showId)}/measurements`),
  measurements: (showId: string, userId: string) => request<MeasurementSheet>("GET", `${show(showId)}/measurements/${e(userId)}`),
  saveMeasurements: (showId: string, userId: string, body: SaveSheetBody) =>
    request<MeasurementSheet>("PATCH", `${show(showId)}/measurements/${e(userId)}`, body),
  stock: (theaterId: string) => request<Stock>("GET", `/theaters/${e(theaterId)}/stock`),
  createStock: (theaterId: string, body: CreateStockBody) => request<StockItemView>("POST", `/theaters/${e(theaterId)}/stock`, body),
  updateStock: (theaterId: string, itemId: string, body: UpdateStockBody) =>
    request<StockItemView>("PATCH", `/theaters/${e(theaterId)}/stock/${e(itemId)}`, body),
  deleteStock: (theaterId: string, itemId: string) => request<void>("DELETE", `/theaters/${e(theaterId)}/stock/${e(itemId)}`),
  uploadStockPhoto: (theaterId: string, blob: Blob) => upload(`/theaters/${e(theaterId)}/photos`, blob),
  keepers: (theaterId: string) => request<KeeperView[]>("GET", `/theaters/${e(theaterId)}/keepers`),
  putKeeper: (theaterId: string, body: PutKeeperBody) => request<KeeperView[]>("PUT", `/theaters/${e(theaterId)}/keepers`, body),
  removeKeeper: (theaterId: string, userId: string) => request<KeeperView[]>("DELETE", `/theaters/${e(theaterId)}/keepers/${e(userId)}`),

  // Account
  me: () => request<Me>("GET", "/me"),
  updateName: (name: string) => request<User>("PATCH", "/me", { name }),
  updatePrefs: (prefs: NotifyPrefs) => request<User>("PATCH", "/me", { prefs }),
  pushStatus: () => request<PushStatus>("GET", "/me/push"),
  addPushDevice: (body: AddPushDeviceBody) => request<PushDevice>("PUT", "/me/push/devices", body),
  removePushDevice: (deviceId: string) => request<void>("DELETE", `/me/push/devices/${e(deviceId)}`),
  testPush: (deviceId?: string) => request<{ sent: number }>("POST", "/me/push/test", { deviceId }),

  // Safety info: the person's own, and who has looked at it
  mySafety: () => request<SafetyInfo>("GET", "/me/safety"),
  saveMySafety: (body: SafetyBody) => request<SafetyInfo>("PUT", "/me/safety", body),
  deleteMySafety: () => request<void>("DELETE", "/me/safety"),
  mySafetyViews: () => request<SafetyAccessView[]>("GET", "/me/safety/views"),

  // Company
  createTheater: (name: string, title?: string) => request<Theater>("POST", "/theaters", { name, title }),
  theater: (theaterId: string) => request<TheaterView>("GET", `/theaters/${e(theaterId)}`),
  addAdmin: (theaterId: string, body: { email: string; name?: string; title?: string }) =>
    request<Admin[]>("POST", `/theaters/${e(theaterId)}/admins`, body),
  removeAdmin: (theaterId: string, userId: string) =>
    request<Admin[]>("DELETE", `/theaters/${e(theaterId)}/admins/${e(userId)}`),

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
  showSafety: (showId: string) => request<ShowSafetyPage>("GET", `${show(showId)}/safety`),
  memberMedical: (showId: string, userId: string) =>
    request<MemberMedical>("GET", `${show(showId)}/safety/${e(userId)}/medical`),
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

  // Attendance
  attendance: (showId: string) => request<Attendance>("GET", `${show(showId)}/attendance`),
  mark: (showId: string, date: string, userId: string, status: CheckInStatus | null) =>
    request<CheckIn | null>("PUT", `${show(showId)}/attendance/${e(date)}/${e(userId)}`, { status }),
  markSeen: (showId: string, date: string, userId: string) =>
    request<CheckIn>("POST", `${show(showId)}/attendance/${e(date)}/${e(userId)}/seen`),
  setVenueLocation: (showId: string, lat: number, lng: number) =>
    request<void>("PUT", `${show(showId)}/venue-location`, { lat, lng }),
  clearVenueLocation: (showId: string) => request<void>("DELETE", `${show(showId)}/venue-location`),
  myAttendance: (showId: string) => request<MyAttendance>("GET", `${show(showId)}/my-attendance`),
  reportAbsence: (showId: string, input: AbsenceBody) => request<CheckIn[]>("POST", `${show(showId)}/absences`, input),
  takeBack: (showId: string, date: string) => request<void>("DELETE", `${show(showId)}/absences/${e(date)}`),
  // Calendar: a private feed of every call that needs me, and one call as a file.
  calendarLinks: () => request<CalendarLinks>("GET", "/me/calendar"),
  rotateCalendar: () => request<CalendarLinks>("POST", "/me/calendar/rotate"),
  callIcs: (callId: string) => requestText("GET", `/me/calls/${e(callId)}.ics`),

  // Callboard
  callboard: (showId: string) => request<Callboard>("GET", `${show(showId)}/notices`),
  postNotice: (showId: string, input: PostNoticeBody) => request<Notice>("POST", `${show(showId)}/notices`, input),
  updateNotice: (showId: string, noticeId: string, input: UpdateNoticeBody) =>
    request<Notice>("PATCH", `${show(showId)}/notices/${e(noticeId)}`, input),
  deleteNotice: (showId: string, noticeId: string) => request<void>("DELETE", `${show(showId)}/notices/${e(noticeId)}`),
  markNoticesRead: (showId: string, noticeIds: string[]) =>
    request<void>("POST", `${show(showId)}/notices/read`, { noticeIds }),

  // Line notes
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

  // Strike
  strike: (showId: string) => request<StrikeChecklist>("GET", `${show(showId)}/strike`),
  addStrikeTask: (showId: string, input: AddStrikeTaskBody) =>
    request<StrikeTask>("POST", `${show(showId)}/strike/tasks`, input),
  updateStrikeTask: (showId: string, taskId: string, input: UpdateStrikeTaskBody) =>
    request<StrikeTask>("PATCH", `${show(showId)}/strike/tasks/${e(taskId)}`, input),
  deleteStrikeTask: (showId: string, taskId: string) => request<void>("DELETE", `${show(showId)}/strike/tasks/${e(taskId)}`),
  copyStrikeTemplate: (showId: string) => request<StrikeChecklist>("POST", `${show(showId)}/strike/copy-template`),
  strikeTemplate: (theaterId: string) => request<StrikeTemplate>("GET", `/theaters/${e(theaterId)}/strike-template`),
  saveStrikeTemplate: (theaterId: string, tasks: StrikeTemplateLine[]) =>
    request<StrikeTemplate>("PUT", `/theaters/${e(theaterId)}/strike-template`, { tasks }),

  /** "I'm here". Coordinates are left out when the phone wouldn't say where it is. */
  checkIn: (showId: string, where: { lat?: number; lng?: number; accuracy?: number }) =>
    request<CheckInResult>("POST", `${show(showId)}/check-in`, where),
};
