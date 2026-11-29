/**
 * Links that open the iOS and Android apps: a sign-in link from an email (an https link to the site, through
 * Universal Links / App Links) and the end of Google sign-in (the app's own URL scheme). Each is turned into
 * the same in-app page the website would show, so MagicLink and AuthCallback finish the sign-in unchanged.
 */
import { App } from "@capacitor/app";
import { Browser } from "@capacitor/browser";
import { navigate } from "../router";
import { APP_URL_SCHEME, isNative, siteOrigin } from "./native";

/** The in-app path for a link, or undefined for anything the app shouldn't open. Only sign-in pages. */
export function appPathFor(link: string, site: string): string | undefined {
  let url: URL;
  try {
    url = new URL(link);
  } catch {
    return undefined;
  }
  let path: string;
  if (url.protocol === `${APP_URL_SCHEME}:`) {
    // placesplease://auth/callback?... parses with "auth" as the host.
    path = `/${url.host}${url.pathname}`;
  } else if (url.origin === new URL(site).origin) {
    path = url.pathname;
  } else {
    return undefined;
  }
  return path === "/auth/magic" || path === "/auth/callback" ? `${path}${url.search}` : undefined;
}

let lastHandled: string | undefined;

function open(link: string) {
  // On a cold start the system can report the same link twice (launch URL and the open event).
  if (link === lastHandled) return;
  const path = appPathFor(link, siteOrigin());
  if (!path) return;
  lastHandled = link;
  // Google's page was in the system browser: put it away (iOS; Android returns to the app on its own).
  if (link.startsWith(`${APP_URL_SCHEME}:`)) void Browser.close().catch(() => undefined);
  navigate(path, true);
}

/** Starts listening for links in the apps. Does nothing on the website. */
export function startAppLinks() {
  if (!isNative()) return;
  void App.addListener("appUrlOpen", ({ url }) => open(url));
  void App.getLaunchUrl().then((launch) => {
    if (launch?.url) open(launch.url);
  });
}
