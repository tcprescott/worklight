/** Calls to the Places, Please API: auth headers, one retry on 401, errors as ApiError. */
import { getIdToken } from "./auth";
import { noteApiCall } from "./lib/telemetry";
import { siteUrl } from "./lib/native";
import type { Photo } from "./types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function request<T>(method: string, path: string, body?: unknown, retried = false): Promise<T> {
  const token = await getIdToken(retried);
  if (!token) throw new ApiError(401, "Sign in required");
  const res = await fetch(siteUrl(`/api${path}`), {
    method,
    headers: { authorization: `Bearer ${token}`, ...(body !== undefined ? { "content-type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401 && !retried) return request<T>(method, path, body, true);
  if (res.ok) noteApiCall(method, path);
  if (res.status === 204) return undefined as T;
  const data = (await res.json().catch(() => ({}))) as { error?: string };
  if (!res.ok) throw new ApiError(res.status, data.error ?? `Request failed (${res.status})`);
  return data as T;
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
