/**
 * The parts of the iOS and Android apps that the website gets from the browser: the status bar, the splash
 * screen, the Android back button, links to other sites, and a light tap of haptics on the main buttons.
 * Safe areas are CSS (styles.css, env(safe-area-inset-*)); Capacitor fills them in on Android too.
 */
import { App } from "@capacitor/app";
import { Browser } from "@capacitor/browser";
import { Haptics, ImpactStyle } from "@capacitor/haptics";
import { SplashScreen } from "@capacitor/splash-screen";
import { StatusBar, Style } from "@capacitor/status-bar";
import { navigate } from "../router";
import { isNative, siteOrigin } from "./native";

/**
 * What tapping a link should do in the apps: "app" for a page of our own site (open it in place), "browser" for
 * any other web page (the in-app browser, so the person can come straight back), or undefined to leave it be
 * (mailto:, tel:, webcal: and same-page links, which the system already handles).
 */
export function linkTarget(href: string, here: string, site: string): { kind: "app" | "browser"; to: string } | undefined {
  let url: URL;
  try {
    url = new URL(href, here);
  } catch {
    return undefined;
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") return undefined;
  if (url.origin === new URL(here).origin) return undefined;
  if (url.origin === new URL(site).origin) return { kind: "app", to: `${url.pathname}${url.search}${url.hash}` };
  return { kind: "browser", to: url.toString() };
}

function onLinkClick(e: MouseEvent) {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const a = (e.target as Element | null)?.closest?.("a[href]");
  if (!(a instanceof HTMLAnchorElement) || a.hasAttribute("download")) return;
  const target = linkTarget(a.href, location.href, siteOrigin());
  if (!target) return;
  e.preventDefault();
  if (target.kind === "app") navigate(target.to);
  else void Browser.open({ url: target.to });
}

/** A light tap when a main button or a tab is pressed. Haptics are free and fail quietly where there are none. */
function onPress(e: MouseEvent) {
  const el = (e.target as Element | null)?.closest?.(".btn-primary, .tabs a, button[type='submit']");
  if (!el || (el as HTMLButtonElement).disabled) return;
  void Haptics.impact({ style: ImpactStyle.Light }).catch(() => undefined);
}

/**
 * Android's back button: close an open dialog or sheet first (they close on Escape, see ui/), then go back a
 * page, and leave the app from the first page rather than doing nothing.
 */
function onBack({ canGoBack }: { canGoBack: boolean }) {
  if (document.querySelector(".scrim")) {
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
  } else if (canGoBack) {
    history.back();
  } else {
    void App.exitApp();
  }
}

/** Starts the native shell after the first render. Does nothing on the website. */
export function startNativeShell() {
  if (!isNative()) return;
  // Dark text and icons on the paper-coloured top bar; the page draws under the bar (viewport-fit=cover).
  void StatusBar.setStyle({ style: Style.Light }).catch(() => undefined);
  void StatusBar.setOverlaysWebView({ overlay: true }).catch(() => undefined);
  // Kept up until now (capacitor.config.ts) so the person never sees an empty page while it loads.
  void SplashScreen.hide({ fadeOutDuration: 200 }).catch(() => undefined);
  void App.addListener("backButton", onBack);
  document.addEventListener("click", onLinkClick);
  document.addEventListener("click", onPress, { capture: true });
}
