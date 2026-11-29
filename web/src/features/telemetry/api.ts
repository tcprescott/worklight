import { request } from "../../http";
import type { User } from "../../types";

export const telemetryApi = {
  updateAnalytics: (analytics: boolean) => request<User>("PATCH", "/me", { analytics }),
};
