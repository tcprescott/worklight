import { isNative, siteUrl } from "./lib/native";

// The apps keep the last config so they can open (and show their offline copy) with no connection.
const SAVED_CONFIG = "places-please.config";

export interface AppConfig {
  region: string;
  userPoolId: string;
  userPoolClientId: string;
  /** e.g. https://places_please.auth.us-east-1.amazoncognito.com, or null when Google and Facebook are off. */
  hostedUiUrl: string | null;
  googleEnabled: boolean;
  /** Missing from config.json written before Facebook sign-in existed. */
  facebookEnabled?: boolean;
  /** Privacy and support address for /privacy and /terms (stack setting contactEmail). Null until it's set. */
  contactEmail?: string | null;
  /** Local dev server only (dev/devserver.py): sign-in is simulated, no Cognito. */
  devAuth?: boolean;
}

let config: AppConfig | undefined;

/** Written by the CDK deploy next to index.html, so one build works for any stack. */
export async function loadConfig(): Promise<AppConfig> {
  let res: Response;
  try {
    res = await fetch(siteUrl("/config.json"), { cache: "no-store" });
  } catch (err) {
    const saved = isNative() ? localStorage.getItem(SAVED_CONFIG) : null;
    if (!saved) throw err;
    config = JSON.parse(saved) as AppConfig;
    return config;
  }
  if (!res.ok) throw new Error("Missing /config.json. Deploy the stack, or copy public/config.example.json for local dev.");
  config = (await res.json()) as AppConfig;
  if (isNative()) localStorage.setItem(SAVED_CONFIG, JSON.stringify(config));
  return config;
}

export function getConfig(): AppConfig {
  if (!config) throw new Error("Config not loaded");
  return config;
}
