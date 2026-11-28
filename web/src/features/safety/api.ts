import { request, e, show } from "../../http";
import type {
  MemberMedical,
  SafetyAccessView,
  SafetyBody,
  SafetyInfo,
  ShowSafetyPage,
} from "../../types";

export const safetyApi = {
  mySafety: () => request<SafetyInfo>("GET", "/me/safety"),
  saveMySafety: (body: SafetyBody) => request<SafetyInfo>("PUT", "/me/safety", body),
  deleteMySafety: () => request<void>("DELETE", "/me/safety"),
  mySafetyViews: () => request<SafetyAccessView[]>("GET", "/me/safety/views"),
  showSafety: (showId: string) => request<ShowSafetyPage>("GET", `${show(showId)}/safety`),
  memberMedical: (showId: string, userId: string) =>
    request<MemberMedical>("GET", `${show(showId)}/safety/${e(userId)}/medical`),
};
