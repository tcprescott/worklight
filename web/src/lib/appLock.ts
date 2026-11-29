/**
 * Optional "Unlock with Face ID" for the iOS and Android apps (@aparajita/capacitor-biometric-auth). It is a
 * setting on this phone only, off until the person turns it on under Account. When on, the app covers itself
 * while it's in the background (so the app switcher shows no names or schedules) and asks for Face ID, Touch
 * ID, a fingerprint or the phone's passcode when it opens again after a few minutes away. Signing out turns it
 * off. Nothing is sent to the server: the phone keeps the biometrics, and this only gates what's on screen.
 */
import { useSyncExternalStore } from "react";
import { App } from "@capacitor/app";
import { BiometricAuth, BiometryType } from "@aparajita/capacitor-biometric-auth";
import { isNative } from "./native";

const SETTING = "places-please.app-lock";
/** Back within this long (a quick look at a text message) and the app opens without asking. */
export const GRACE_MS = 5 * 60 * 1000;

export type LockState = "open" | "covered" | "locked";

let state: LockState = "open";
let hiddenAt: number | undefined;
const listeners = new Set<() => void>();

function set(next: LockState) {
  if (next === state) return;
  state = next;
  for (const l of listeners) l();
}

export function useLockState(): LockState {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => state,
  );
}

export function appLockOn(): boolean {
  try {
    return isNative() && localStorage.getItem(SETTING) === "on";
  } catch {
    return false;
  }
}

/** What the phone offers, for the setting's label: "Face ID", "Touch ID", "fingerprint", or undefined for none. */
export async function biometryName(): Promise<string | undefined> {
  if (!isNative()) return undefined;
  const check = await BiometricAuth.checkBiometry().catch(() => undefined);
  if (!check) return undefined;
  if (!check.isAvailable) return check.deviceIsSecure ? "passcode" : undefined;
  switch (check.biometryType) {
    case BiometryType.faceId:
      return "Face ID";
    case BiometryType.touchId:
      return "Touch ID";
    case BiometryType.fingerprintAuthentication:
      return "fingerprint";
    default:
      return "face or fingerprint";
  }
}

/** Shows the system prompt. True if the person got through; false if they cancelled or it failed. */
async function prompt(reason: string): Promise<boolean> {
  try {
    await BiometricAuth.authenticate({
      reason,
      cancelTitle: "Cancel",
      allowDeviceCredential: true,
      androidTitle: "Unlock Places, Please",
    });
    return true;
  } catch {
    return false;
  }
}

/** Turns the lock on after one successful check, so nobody turns it on and then can't get back in. */
export async function turnOnAppLock(): Promise<boolean> {
  if (!(await prompt("Turn on app lock for Places, Please"))) return false;
  localStorage.setItem(SETTING, "on");
  return true;
}

export function turnOffAppLock() {
  try {
    localStorage.removeItem(SETTING);
  } catch {
    // Storage blocked: nothing was saved to remove.
  }
  set("open");
}

export async function unlock(): Promise<void> {
  if (await prompt("Unlock Places, Please")) set("open");
}

/** Decides what to show when the app comes back to the front, given when it went away. */
export function lockOnReturn(lockOn: boolean, awayFor: number | undefined): LockState {
  if (!lockOn) return "open";
  return awayFor === undefined || awayFor >= GRACE_MS ? "locked" : "open";
}

/** Locks on a cold start if the setting is on, and listens for the app going away and coming back. */
export function startAppLock(signedIn: boolean) {
  if (!isNative()) return;
  if (signedIn && appLockOn()) {
    set("locked");
    void unlock();
  }
  void App.addListener("appStateChange", ({ isActive }) => {
    if (!appLockOn()) return;
    if (!isActive) {
      hiddenAt ??= Date.now();
      if (state === "open") set("covered");
      return;
    }
    const awayFor = hiddenAt === undefined ? undefined : Date.now() - hiddenAt;
    hiddenAt = undefined;
    if (state === "locked") return;
    const next = lockOnReturn(true, awayFor);
    set(next);
    if (next === "locked") void unlock();
  });
}
