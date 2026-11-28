import { request, e, show } from "../../http";
import type {
  Callboard,
  Notice,
  PostNoticeBody,
  UpdateNoticeBody,
} from "../../types";

export const callboardApi = {
  callboard: (showId: string) => request<Callboard>("GET", `${show(showId)}/notices`),
  postNotice: (showId: string, input: PostNoticeBody) => request<Notice>("POST", `${show(showId)}/notices`, input),
  updateNotice: (showId: string, noticeId: string, input: UpdateNoticeBody) =>
    request<Notice>("PATCH", `${show(showId)}/notices/${e(noticeId)}`, input),
  deleteNotice: (showId: string, noticeId: string) => request<void>("DELETE", `${show(showId)}/notices/${e(noticeId)}`),
  markNoticesRead: (showId: string, noticeIds: string[]) =>
    request<void>("POST", `${show(showId)}/notices/read`, { noticeIds }),
};
