import type { components } from "../../api-types";
import { e, request, show } from "../../http";

type Schemas = components["schemas"];
export type ReadinessBoard = Schemas["ReadinessBoard"];
export type ReadinessItem = Schemas["ReadinessItem"];
export type BoardScene = Schemas["BoardScene"];
export type BoardAct = Schemas["BoardAct"];
export type MilestoneView = Schemas["MilestoneView"];
export type Milestone = Schemas["Milestone"];
export type GoalCall = Schemas["GoalCall"];
export type GoalView = Schemas["GoalView"];
export type CallGoals = Schemas["CallGoals"];
export type MarkState = Schemas["ReadinessMarkBody"]["state"];
export type MilestoneBody = Schemas["MilestoneBody"];
export type UpdateMilestoneBody = Schemas["UpdateMilestoneBody"];
export type GoalBody = Schemas["GoalBody"];
export type UpdateGoalBody = Schemas["UpdateGoalBody"];
export type PutChecklistBody = Schemas["PutChecklistBody"];
export type DeadlineState = NonNullable<BoardScene["offBookState"]>;

/** Off-book deadlines hang off this checklist item. */
export const OFF_BOOK = "offbook";

export const readinessApi = {
  board: (showId: string) => request<ReadinessBoard>("GET", `${show(showId)}/readiness`),
  putChecklist: (showId: string, body: PutChecklistBody) =>
    request<ReadinessBoard>("PUT", `${show(showId)}/readiness/checklist`, body),
  mark: (showId: string, sceneId: string, itemId: string, state: MarkState) =>
    request<BoardScene>("PUT", `${show(showId)}/readiness/scenes/${e(sceneId)}/${e(itemId)}`, { state }),
  createMilestone: (showId: string, body: MilestoneBody) => request<Milestone>("POST", `${show(showId)}/milestones`, body),
  updateMilestone: (showId: string, id: string, body: UpdateMilestoneBody) =>
    request<Milestone>("PATCH", `${show(showId)}/milestones/${e(id)}`, body),
  deleteMilestone: (showId: string, id: string) => request<void>("DELETE", `${show(showId)}/milestones/${e(id)}`),
  goals: (showId: string, callId: string) => request<CallGoals>("GET", `${show(showId)}/calls/${e(callId)}/goals`),
  addGoal: (showId: string, callId: string, body: GoalBody) =>
    request<GoalView>("POST", `${show(showId)}/calls/${e(callId)}/goals`, body),
  updateGoal: (showId: string, callId: string, goalId: string, body: UpdateGoalBody) =>
    request<GoalView>("PATCH", `${show(showId)}/calls/${e(callId)}/goals/${e(goalId)}`, body),
  deleteGoal: (showId: string, callId: string, goalId: string) =>
    request<void>("DELETE", `${show(showId)}/calls/${e(callId)}/goals/${e(goalId)}`),
};
