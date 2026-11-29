/**
 * Whether this copy of the app is running inside the iOS or Android app (Capacitor) rather than a browser,
 * and the addresses that differ because of it. The one place that asks: everything that differs between the
 * website and the apps goes through here.
 */
import { Capacitor } from "@capacitor/core";

/** The apps' own URL scheme (Google sign-in returns through it). Matches the iOS Info.plist and Android strings. */
export const APP_URL_SCHEME = "placesplease";

export function isNative(): boolean {
  return Capacitor.isNativePlatform();
}

/** The iPhone and iPad app (Sign in with Apple is offered there only). */
export function isIos(): boolean {
  return Capacitor.getPlatform() === "ios";
}

/**
 * The deployed site the apps talk to, such as https://places-please.example. Set at build time with
 * VITE_SITE_URL (see `npm run build:native`). Unused on the web, where the site is the page's own origin.
 */
function nativeSiteUrl(): string {
  const url = (import.meta.env.VITE_SITE_URL as string | undefined)?.replace(/\/+$/, "");
  if (!url) throw new Error("This app was built without VITE_SITE_URL, so it doesn't know which server to use.");
  return url;
}

/**
 * Where API and config requests go. Empty on the web, so requests stay same-origin exactly as before; the
 * site's URL inside the apps, which are served from capacitor://localhost or https://localhost.
 */
export function apiBase(): string {
  return isNative() ? nativeSiteUrl() : "";
}

/** A path on the site (such as "/api/shows" or "/config.json") as a URL this copy of the app can fetch. */
export function siteUrl(path: string): string {
  return `${apiBase()}${path}`;
}

/** The site's public address, for showing to people (connector and API addresses). */
export function siteOrigin(): string {
  return isNative() ? nativeSiteUrl() : window.location.origin;
}
