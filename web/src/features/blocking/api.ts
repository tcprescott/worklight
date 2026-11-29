import type { components } from "../../api-types";
import { e, request, show, upload } from "../../http";

type S = components["schemas"];
export type BlockingHome = S["BlockingHome"];
export type SceneSummary = S["SceneSummary"];
export type SceneBlocking = S["SceneBlocking"];
export type BeatView = S["BeatView"];
export type BlockingBeat = S["BlockingBeat"];
export type StageCharacter = S["StageCharacter"];
export type StageMark = S["StageMark"];
export type StageArrow = S["StageArrow"];
export type StagePiece = S["StagePiece"];
export type MyBlockingNote = S["MyBlockingNote"];
export type Suggestion = S["Suggestion"];
export type CreateBeatBody = S["CreateBeatBody"];
export type UpdateBeatBody = S["UpdateBeatBody"];
export type HandleResult = S["HandleResult"];

const b = (showId: string) => `${show(showId)}/blocking`;

export const blockingApi = {
  home: (showId: string) => request<BlockingHome>("GET", b(showId)),
  scene: (showId: string, sceneId: string) => request<SceneBlocking>("GET", `${b(showId)}/scenes/${e(sceneId)}`),
  markSeen: (showId: string, sceneId: string) => request<void>("POST", `${b(showId)}/scenes/${e(sceneId)}/seen`),
  createBeat: (showId: string, sceneId: string, body: CreateBeatBody) =>
    request<BlockingBeat>("POST", `${b(showId)}/scenes/${e(sceneId)}/beats`, body),
  updateBeat: (showId: string, beatId: string, body: UpdateBeatBody) =>
    request<BlockingBeat>("PATCH", `${b(showId)}/beats/${e(beatId)}`, body),
  moveBeat: (showId: string, beatId: string, direction: "up" | "down") =>
    request<BlockingBeat[]>("POST", `${b(showId)}/beats/${e(beatId)}/move`, { direction }),
  deleteBeat: (showId: string, beatId: string) => request<void>("DELETE", `${b(showId)}/beats/${e(beatId)}`),
  addMyNote: (showId: string, body: { sceneId: string; beatId?: string | null; page?: string | null; text: string }) =>
    request<MyBlockingNote>("POST", `${b(showId)}/my-notes`, body),
  updateMyNote: (showId: string, noteId: string, body: { text?: string; page?: string | null }) =>
    request<MyBlockingNote>("PATCH", `${b(showId)}/my-notes/${e(noteId)}`, body),
  deleteMyNote: (showId: string, noteId: string) => request<void>("DELETE", `${b(showId)}/my-notes/${e(noteId)}`),
  sendMyNote: (showId: string, noteId: string) => request<MyBlockingNote>("POST", `${b(showId)}/my-notes/${e(noteId)}/send`),
  unsendMyNote: (showId: string, noteId: string) => request<MyBlockingNote>("POST", `${b(showId)}/my-notes/${e(noteId)}/unsend`),
  handleSuggestion: (showId: string, noteId: string, action: "add" | "dismiss") =>
    request<HandleResult>("POST", `${b(showId)}/suggestions/${e(noteId)}`, { action }),
  uploadPhoto: (showId: string, blob: Blob) => upload(`${show(showId)}/photos`, blob),
};
