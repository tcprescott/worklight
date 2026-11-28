import { request, e, show } from "../../http";
import type {
  AbsenceBody,
  Attendance,
  CheckIn,
  CheckInResult,
  CheckInStatus,
  MyAttendance,
} from "../../types";

export const attendanceApi = {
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
  /** "I'm here". Coordinates are left out when the phone wouldn't say where it is. */
  checkIn: (showId: string, where: { lat?: number; lng?: number; accuracy?: number }) =>
    request<CheckInResult>("POST", `${show(showId)}/check-in`, where),
};
