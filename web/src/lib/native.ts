/**
 * Whether this copy of the app is running inside the iOS or Android app (Capacitor) rather than a browser.
 * The one place that asks: everything that differs between the website and the apps checks this.
 */
import { Capacitor } from "@capacitor/core";

export function isNative(): boolean {
  return Capacitor.isNativePlatform();
}
