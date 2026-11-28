import { request, e, show } from "../../http";
import type {
  AddStrikeTaskBody,
  StrikeChecklist,
  StrikeTask,
  StrikeTemplate,
  StrikeTemplateLine,
  UpdateStrikeTaskBody,
} from "../../types";

export const strikeApi = {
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
};
