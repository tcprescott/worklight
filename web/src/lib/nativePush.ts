/**
 * Push in the iOS and Android apps, through Firebase Cloud Messaging (@capacitor-firebase/messaging). The app
 * gets an FCM token from the system and saves it as a "native" device; the server sends to it through FCM,
 * which passes iPhone notifications on to Apple. lib/push.ts picks this or web push.
 */
import { FirebaseMessaging } from "@capacitor-firebase/messaging";
import { api } from "../api";
import { navigate } from "../router";
import { isIos, isNative, siteOrigin } from "./native";

async function sha20(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0"))
    .join("")
    .slice(0, 20);
}

/** Asks for permission (the system shows its prompt once), gets this phone's token and saves it. */
export async function turnOnNativePush(): Promise<string> {
  const { receive } = await FirebaseMessaging.requestPermissions();
  if (receive !== "granted") {
    throw new Error(
      receive === "denied"
        ? "Notifications are off for Places, Please. Turn them on in your phone's Settings, under Notifications, then try again."
        : "Notifications weren't allowed.",
    );
  }
  let token: string;
  try {
    ({ token } = await FirebaseMessaging.getToken());
  } catch {
    throw new Error("This phone couldn't set up notifications right now. Try again in a minute.");
  }
  const device = await api.addPushDevice({
    kind: "native",
    platform: isIos() ? "ios" : "android",
    token,
    label: `Places, Please on ${isIos() ? (/iPad/.test(navigator.userAgent) ? "iPad" : "iPhone") : "Android"}`,
  });
  return device.deviceId;
}

/** Stops push on this phone: the token is thrown away, so nothing sent to it arrives, and the row goes. */
export async function turnOffNativePush(deviceId: string | undefined): Promise<void> {
  await FirebaseMessaging.deleteToken().catch(() => undefined);
  if (deviceId) await api.removePushDevice(deviceId);
}

/** The server's id for this phone (derived from its token), once push permission has been given. */
export async function nativeDeviceId(): Promise<string | undefined> {
  const { receive } = await FirebaseMessaging.checkPermissions();
  if (receive !== "granted") return undefined;
  const { token } = await FirebaseMessaging.getToken();
  return token ? sha20(token) : undefined;
}

/** The in-app path for a notification's link: only pages of our own site. */
export function notificationPath(link: unknown, site: string): string | undefined {
  if (typeof link !== "string") return undefined;
  try {
    const url = new URL(link);
    return url.origin === new URL(site).origin ? `${url.pathname}${url.search}${url.hash}` : undefined;
  } catch {
    return undefined;
  }
}

/** Tapping a notification opens its page, as it does on the web. Does nothing on the website. */
export function startNativePush() {
  if (!isNative()) return;
  void FirebaseMessaging.addListener("notificationActionPerformed", ({ notification }) => {
    const path = notificationPath((notification.data as { url?: unknown } | undefined)?.url, siteOrigin());
    if (path) navigate(path);
  });
}
