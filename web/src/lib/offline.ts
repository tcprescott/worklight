/**
 * Read-only offline mode for the iOS and Android apps. Every page the person opens saves its data on the
 * phone (IndexedDB, one row per API path). When the network is gone, the app shows that saved copy instead of
 * an error, with a banner saying when it was last updated, and changes are refused until it's back. Signing
 * out clears it. The website doesn't do this: it's often a shared computer, and a browser tab is online anyway.
 *
 * Network first, then the saved copy: a rehearsal schedule that has changed matters more than a fast first
 * paint, so the app only falls back when the request can't reach the server at all.
 */
import { useSyncExternalStore } from "react";
import { isNative } from "./native";

const DB_NAME = "places-please-offline";
const STORE = "responses";

interface Saved {
  data: unknown;
  /** Epoch ms. */
  savedAt: number;
}

export function offlineCacheEnabled(): boolean {
  return isNative() && typeof indexedDB !== "undefined";
}

let db: Promise<IDBDatabase> | undefined;

function open(): Promise<IDBDatabase> {
  db ??= new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(STORE);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error ?? new Error("Couldn't open the offline copy"));
  });
  return db;
}

function run<T>(mode: IDBTransactionMode, work: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return open().then(
    (conn) =>
      new Promise<T>((resolve, reject) => {
        const req = work(conn.transaction(STORE, mode).objectStore(STORE));
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => reject(req.error ?? new Error("Offline copy failed"));
      }),
  );
}

/** Rows are per person, so a phone shared by two people never shows one the other's saved data. */
const key = (who: string, path: string) => `${who}\n${path}`;

export async function saveResponse(who: string, path: string, data: unknown): Promise<void> {
  if (!offlineCacheEnabled()) return;
  const row: Saved = { data, savedAt: Date.now() };
  // Saving is best effort: a full disk shouldn't break the page that just loaded.
  await run("readwrite", (s) => s.put(row, key(who, path))).catch(() => undefined);
}

export async function savedResponse(who: string, path: string): Promise<Saved | undefined> {
  if (!offlineCacheEnabled()) return undefined;
  return run<Saved | undefined>("readonly", (s) => s.get(key(who, path)) as IDBRequest<Saved | undefined>).catch(
    () => undefined,
  );
}

/** Everything saved, for everyone. Called on sign-out. */
export async function clearOfflineCopy(): Promise<void> {
  if (!offlineCacheEnabled()) return;
  await run("readwrite", (s) => s.clear()).catch(() => undefined);
}

// ---- Whether the app is showing saved data right now ------------------------------------------------

export interface OfflineState {
  offline: boolean;
  /** When the oldest saved copy on screen was saved (epoch ms). */
  lastUpdated?: number;
}

let state: OfflineState = { offline: false };
const listeners = new Set<() => void>();

function set(next: OfflineState) {
  if (next.offline === state.offline && next.lastUpdated === state.lastUpdated) return;
  state = next;
  // Greys out save buttons app-wide (styles.css) rather than in each page; the API refuses changes anyway.
  document.documentElement.classList.toggle("is-offline", next.offline);
  for (const l of listeners) l();
}

/** A request fell back to a copy saved at savedAt. */
export function showingSaved(savedAt: number) {
  set({ offline: true, lastUpdated: state.offline ? Math.min(state.lastUpdated ?? savedAt, savedAt) : savedAt });
}

/** The request couldn't reach the server and there was nothing saved for it. */
export function noConnection() {
  set({ offline: true, lastUpdated: state.lastUpdated });
}

/** A request reached the server. */
export function backOnline() {
  set({ offline: false });
}

export function isOffline(): boolean {
  return state.offline;
}

export function useOffline(): OfflineState {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => state,
  );
}

/** fetch() rejects (rather than answering) only when it couldn't reach the server. */
export function isNetworkError(err: unknown): boolean {
  return err instanceof TypeError;
}
