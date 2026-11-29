/**
 * Calls to the Places, Please API: auth headers, one retry on 401, errors as ApiError. In the apps, reads are
 * also saved for offline use and served from that copy when the server can't be reached (lib/offline.ts).
 */
import { getIdToken, signedInEmail } from "./auth";
import { noteApiCall } from "./lib/telemetry";
import { siteUrl } from "./lib/native";
import { backOnline, isNetworkError, noConnection, saveResponse, savedResponse, showingSaved } from "./lib/offline";
import type { Photo } from "./types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Status of an ApiError when the request never reached the server. */
export const OFFLINE = 0;

export async function request<T>(method: string, path: string, body?: unknown, retried = false): Promise<T> {
  const token = await getIdToken(retried);
  if (!token) throw new ApiError(401, "Sign in required");
  let res: Response;
  try {
    res = await fetch(siteUrl(`/api${path}`), {
      method,
      headers: { authorization: `Bearer ${token}`, ...(body !== undefined ? { "content-type": "application/json" } : {}) },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    if (!isNetworkError(err)) throw err;
    return offlineAnswer<T>(method, path);
  }
  backOnline();
  if (res.status === 401 && !retried) return request<T>(method, path, body, true);
  if (res.ok) noteApiCall(method, path);
  if (res.status === 204) return undefined as T;
  const data = (await res.json().catch(() => ({}))) as { error?: string };
  if (!res.ok) throw new ApiError(res.status, data.error ?? `Request failed (${res.status})`);
  const who = signedInEmail();
  if (method === "GET" && who) void saveResponse(who, path, data);
  return data as T;
}

/** The server can't be reached: a read gets the copy saved on this phone, if there is one; a change waits. */
async function offlineAnswer<T>(method: string, path: string): Promise<T> {
  const who = signedInEmail();
  const saved = method === "GET" && who ? await savedResponse(who, path) : undefined;
  if (saved) {
    showingSaved(saved.savedAt);
    return saved.data as T;
  }
  noConnection();
  throw new ApiError(
    OFFLINE,
    method === "GET"
      ? "You're offline, and this page hasn't been saved on this device yet. It will be once you open it online."
      : "You're offline. Changes can't be saved until you're back online.",
  );
}

/** Sends a picture as the raw body (the API stores it and returns its id and a link). */
export async function upload(path: string, blob: Blob, retried = false): Promise<Photo> {
  const token = await getIdToken(retried);
  if (!token) throw new ApiError(401, "Sign in required");
  const res = await fetch(siteUrl(`/api${path}`), {
    method: "POST",
    headers: { authorization: `Bearer ${token}`, "content-type": blob.type || "image/jpeg" },
    body: blob,
  });
  if (res.status === 401 && !retried) return upload(path, blob, true);
  const data = (await res.json().catch(() => ({}))) as { error?: string };
  if (!res.ok) throw new ApiError(res.status, data.error ?? `Upload failed (${res.status})`);
  return data as Photo;
}

export async function requestText(method: string, path: string): Promise<string> {
  const token = await getIdToken();
  if (!token) throw new ApiError(401, "Sign in required");
  const res = await fetch(siteUrl(`/api${path}`), { method, headers: { authorization: `Bearer ${token}` } });
  if (!res.ok) throw new ApiError(res.status, `Request failed (${res.status})`);
  return res.text();
}

export async function publicGet<T>(path: string): Promise<T> {
  const res = await fetch(siteUrl(`/api/public${path}`));
  const data = (await res.json().catch(() => ({}))) as { error?: string };
  if (!res.ok) throw new ApiError(res.status, data.error ?? `Request failed (${res.status})`);
  return data as T;
}

export const e = encodeURIComponent;
export const show = (id: string) => `/shows/${e(id)}`;
