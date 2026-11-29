import { KeychainAccess, SecureStorage } from "@aparajita/capacitor-secure-storage";
import { Browser } from "@capacitor/browser";
import { FirebaseMessaging } from "@capacitor-firebase/messaging";
import { AppleSignIn, SignInScope } from "@capawesome/capacitor-apple-sign-in";
import { getConfig } from "./config";
import { APP_URL_SCHEME, isIos, isNative, siteUrl } from "./lib/native";
import { clearOfflineCopy } from "./lib/offline";
import { turnOffAppLock } from "./lib/appLock";

interface Session {
  idToken: string;
  refreshToken: string;
  /** Epoch ms. */
  expiresAt: number;
}

const SESSION_KEY = "places-please.session";
const PKCE_KEY = "places-please.pkce";

// Where the session lives. The website keeps it in localStorage, as it always has. The iOS and Android apps
// keep it in the iOS Keychain or Android Keystore: encrypted, out of the WebView, and not cleared when the
// phone runs short of space (iOS may clear a WebView's localStorage). On iOS it stays on this device: it isn't
// synced to iCloud or restored onto a new phone from a backup. That storage is asynchronous, so the apps read
// it once at start-up (restoreSession) and keep a copy here; writes go to both.
let nativeCopy: string | null = null;

/** Loads the saved session in the apps. Call once before the first render; does nothing on the web. */
export async function restoreSession(): Promise<void> {
  if (!isNative()) return;
  await SecureStorage.setDefaultKeychainAccess(KeychainAccess.whenUnlockedThisDeviceOnly);
  try {
    nativeCopy = await SecureStorage.getItem(SESSION_KEY);
  } catch {
    // Unreadable (for example after the phone's passcode was removed): start signed out.
    nativeCopy = null;
  }
}

function readStored(): string | null {
  return isNative() ? nativeCopy : localStorage.getItem(SESSION_KEY);
}

function writeStored(value: string | null) {
  if (isNative()) {
    nativeCopy = value;
    void (value === null ? SecureStorage.removeItem(SESSION_KEY) : SecureStorage.setItem(SESSION_KEY, value)).catch(() => undefined);
  } else if (value === null) {
    localStorage.removeItem(SESSION_KEY);
  } else {
    localStorage.setItem(SESSION_KEY, value);
  }
}

function readSession(): Session | undefined {
  try {
    const raw = readStored();
    return raw ? (JSON.parse(raw) as Session) : undefined;
  } catch {
    return undefined;
  }
}

function saveSession(idToken: string, refreshToken: string, expiresInSeconds: number) {
  const session: Session = { idToken, refreshToken, expiresAt: Date.now() + expiresInSeconds * 1000 };
  writeStored(JSON.stringify(session));
}

export function signOut() {
  writeStored(null);
  void clearOfflineCopy();
  turnOffAppLock();
  // In the apps, drop this phone's push token so the next person to sign in doesn't get these notifications.
  if (isNative()) void FirebaseMessaging.deleteToken().catch(() => undefined);
}

export function isSignedIn(): boolean {
  return readSession() !== undefined;
}

class CognitoError extends Error {
  constructor(
    readonly type: string,
    message: string,
  ) {
    super(message);
  }
}

async function cognito<T>(target: string, body: unknown): Promise<T> {
  const { region } = getConfig();
  const res = await fetch(`https://cognito-idp.${region}.amazonaws.com/`, {
    method: "POST",
    headers: {
      "content-type": "application/x-amz-json-1.1",
      "x-amz-target": `AWSCognitoIdentityProviderService.${target}`,
    },
    body: JSON.stringify(body),
  });
  const data = (await res.json()) as Record<string, unknown>;
  if (!res.ok) {
    const type = String(data.__type ?? "Error").split("#").at(-1) ?? "Error";
    throw new CognitoError(type, String(data.message ?? data.Message ?? "Sign-in failed"));
  }
  return data as T;
}

interface ChallengeResponse {
  ChallengeName?: string;
  Session?: string;
  ChallengeParameters?: Record<string, string>;
  AuthenticationResult?: { IdToken: string; RefreshToken?: string; ExpiresIn: number };
}

function throwawayPassword(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(24));
  // Never used to sign in; only satisfies the pool's password policy at sign-up.
  return `${btoa(String.fromCharCode(...bytes))}aA1!`;
}

async function ensureUser(email: string) {
  try {
    await cognito("SignUp", {
      ClientId: getConfig().userPoolClientId,
      Username: email,
      Password: throwawayPassword(),
      UserAttributes: [{ Name: "email", Value: email }],
    });
  } catch (err) {
    if (!(err instanceof CognitoError && err.type === "UsernameExistsException")) throw err;
  }
}

async function startCustomAuth(email: string): Promise<ChallengeResponse> {
  return cognito<ChallengeResponse>("InitiateAuth", {
    AuthFlow: "CUSTOM_AUTH",
    ClientId: getConfig().userPoolClientId,
    AuthParameters: { USERNAME: email },
  });
}

// The local dev server stands in for Cognito: a "token" is just the email, which it trusts.
const devToken = (email: string) => `dev.${btoa(email).replace(/=+$/, "")}`;

async function devPost<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(siteUrl(`/api/dev/${path}`), {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = (await res.json()) as T & { error?: string };
  if (!res.ok) throw new Error(data.error ?? "Sign-in failed");
  return data;
}

/** Emails a sign-in link. Resolves to "throttled" if one was sent in the last minute. */
export async function requestMagicLink(email: string, next = "/"): Promise<"sent" | "throttled"> {
  if (getConfig().devAuth) {
    await devPost("magic-link", { email, next });
    return "sent";
  }
  await ensureUser(email);
  const first = await startCustomAuth(email);
  const res = await cognito<ChallengeResponse>("RespondToAuthChallenge", {
    ClientId: getConfig().userPoolClientId,
    ChallengeName: "CUSTOM_CHALLENGE",
    Session: first.Session,
    ChallengeResponses: { USERNAME: email, ANSWER: "-" },
    ClientMetadata: { mode: "request", next },
  });
  return res.ChallengeParameters?.step === "email-throttled" ? "throttled" : "sent";
}

/** Exchanges the code from an emailed link for a session. Works on any device. */
export async function redeemMagicLink(email: string, code: string): Promise<void> {
  if (getConfig().devAuth) {
    saveSession(devToken(email), "dev", 30 * 24 * 3600);
    return;
  }
  const first = await startCustomAuth(email);
  try {
    const res = await cognito<ChallengeResponse>("RespondToAuthChallenge", {
      ClientId: getConfig().userPoolClientId,
      ChallengeName: "CUSTOM_CHALLENGE",
      Session: first.Session,
      ChallengeResponses: { USERNAME: email, ANSWER: code },
      ClientMetadata: { mode: "redeem" },
    });
    const result = res.AuthenticationResult;
    if (!result?.RefreshToken) throw new Error("expired");
    saveSession(result.IdToken, result.RefreshToken, result.ExpiresIn);
  } catch {
    throw new Error("This sign-in link has expired or was already used. Request a new one.");
  }
}

/**
 * App Store and Google Play review: one demo address can sign in with a passcode instead of an emailed link,
 * only while the stack has one set (backend reviewer_sign_in.py). Fails like a wrong code for everyone else.
 */
export async function signInWithPasscode(email: string, passcode: string): Promise<void> {
  if (getConfig().devAuth) {
    saveSession(devToken(email), "dev", 30 * 24 * 3600);
    return;
  }
  await ensureUser(email);
  const first = await startCustomAuth(email);
  try {
    const res = await cognito<ChallengeResponse>("RespondToAuthChallenge", {
      ClientId: getConfig().userPoolClientId,
      ChallengeName: "CUSTOM_CHALLENGE",
      Session: first.Session,
      ChallengeResponses: { USERNAME: email, ANSWER: passcode },
      ClientMetadata: { mode: "passcode" },
    });
    const result = res.AuthenticationResult;
    if (!result?.RefreshToken) throw new Error("refused");
    saveSession(result.IdToken, result.RefreshToken, result.ExpiresIn);
  } catch {
    throw new Error("That passcode didn't work for this email.");
  }
}

/**
 * Signs in with an invite link: the invite token proves the invited address, so the person lands in the
 * show without a second email. Throws if the invite has expired or was already used.
 */
export async function signInWithInvite(email: string, token: string): Promise<void> {
  if (getConfig().devAuth) {
    const { email: invited } = await devPost<{ email: string }>("invite-sign-in", { token });
    saveSession(devToken(invited), "dev", 30 * 24 * 3600);
    return;
  }
  await ensureUser(email);
  const first = await startCustomAuth(email);
  try {
    const res = await cognito<ChallengeResponse>("RespondToAuthChallenge", {
      ClientId: getConfig().userPoolClientId,
      ChallengeName: "CUSTOM_CHALLENGE",
      Session: first.Session,
      ChallengeResponses: { USERNAME: email, ANSWER: token },
      ClientMetadata: { mode: "invite" },
    });
    const result = res.AuthenticationResult;
    if (!result?.RefreshToken) throw new Error("expired");
    saveSession(result.IdToken, result.RefreshToken, result.ExpiresIn);
  } catch {
    throw new Error("This invite link has expired or was already used.");
  }
}

/** Whether to offer Sign in with Apple: in the iOS app, where Apple's own sheet is available. */
export function appleSignInAvailable(): boolean {
  return isIos();
}

const hex = (bytes: ArrayBuffer) => [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("");

/**
 * Signs in with Apple's own sheet (Face ID, no email round trip). Apple returns an identity token naming the
 * person's email, which may be a private relay address if they chose Hide My Email; that address is then
 * their account, like any other. The token is checked by the sign-in Lambda (apple_sign_in.py), and only
 * counts together with the nonce picked here, whose hash Apple copies into it.
 * Resolves false if the person closed the sheet.
 */
export async function signInWithApple(): Promise<boolean> {
  const nonce = base64Url(crypto.getRandomValues(new Uint8Array(32)));
  let idToken: string;
  try {
    ({ idToken } = await AppleSignIn.signIn({
      scopes: [SignInScope.Email],
      nonce: hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(nonce))),
    }));
  } catch (err) {
    // 1001 is ASAuthorizationError.canceled: they closed the sheet.
    if ((err as { code?: string }).code === "1001") return false;
    throw new Error("Sign in with Apple didn't finish. Try again, or use your email.");
  }
  const email = jwtClaims<{ email?: string }>(idToken)?.email?.trim().toLowerCase();
  if (!email) throw new Error("Apple didn't share an email address, so we can't sign you in this way.");
  if (getConfig().devAuth) {
    saveSession(devToken(email), "dev", 30 * 24 * 3600);
    return true;
  }
  await ensureUser(email);
  const first = await startCustomAuth(email);
  try {
    const res = await cognito<ChallengeResponse>("RespondToAuthChallenge", {
      ClientId: getConfig().userPoolClientId,
      ChallengeName: "CUSTOM_CHALLENGE",
      Session: first.Session,
      ChallengeResponses: { USERNAME: email, ANSWER: idToken },
      ClientMetadata: { mode: "apple", nonce },
    });
    const result = res.AuthenticationResult;
    if (!result?.RefreshToken) throw new Error("rejected");
    saveSession(result.IdToken, result.RefreshToken, result.ExpiresIn);
    return true;
  } catch {
    throw new Error("Sign in with Apple didn't work this time. Try again, or use your email.");
  }
}

function jwtClaims<T>(token: string): T | undefined {
  try {
    return JSON.parse(atob(token.split(".")[1]!.replace(/-/g, "+").replace(/_/g, "/"))) as T;
  } catch {
    return undefined;
  }
}

/** The signed-in email, read from the ID token (or the dev token). */
export function signedInEmail(): string | undefined {
  const token = readSession()?.idToken;
  if (!token) return undefined;
  try {
    if (token.startsWith("dev.")) return atob(token.slice(4));
    return jwtClaims<{ email?: string }>(token)?.email;
  } catch {
    return undefined;
  }
}

const base64Url = (bytes: Uint8Array) =>
  btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

/** The sign-in providers Cognito's hosted page can hand off to (each switched on in the stack). */
export type Provider = "Google" | "Facebook";

/**
 * Where Google and Facebook sign-in return to. The website: its own /auth/callback page. The apps: their URL
 * scheme, which the system hands straight back to the app (an https link reached by a redirect often isn't
 * on iOS). Both are registered with Cognito (infra stack.py).
 */
function providerRedirectUri(): string {
  return isNative() ? `${APP_URL_SCHEME}://auth/callback` : `${location.origin}/auth/callback`;
}

export async function startProviderSignIn(provider: Provider, next = "/") {
  const { hostedUiUrl, userPoolClientId } = getConfig();
  if (!hostedUiUrl) throw new Error(`${provider} sign-in is not configured`);
  const verifier = base64Url(crypto.getRandomValues(new Uint8Array(32)));
  const challenge = base64Url(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier))));
  const state = base64Url(crypto.getRandomValues(new Uint8Array(16)));
  sessionStorage.setItem(PKCE_KEY, JSON.stringify({ verifier, state, next, provider }));
  const url = new URL("/oauth2/authorize", hostedUiUrl);
  url.search = new URLSearchParams({
    identity_provider: provider,
    response_type: "code",
    client_id: userPoolClientId,
    redirect_uri: providerRedirectUri(),
    scope: "openid email profile",
    code_challenge: challenge,
    code_challenge_method: "S256",
    state,
  }).toString();
  // In the apps, the provider's page opens in the system browser (Google refuses embedded WebViews, and
  // people are already signed in there); the app gets the result back through its URL scheme
  // (lib/appLinks.ts). The website just goes there.
  if (isNative()) await Browser.open({ url: url.toString() });
  else location.assign(url.toString());
}

/** Finishes the Google or Facebook redirect. Returns the path to continue to. */
export async function finishProviderSignIn(params: URLSearchParams): Promise<string> {
  const { hostedUiUrl, userPoolClientId } = getConfig();
  const saved = JSON.parse(sessionStorage.getItem(PKCE_KEY) ?? "null") as
    | { verifier: string; state: string; next: string; provider?: Provider }
    | null;
  sessionStorage.removeItem(PKCE_KEY);
  const failed = `${saved?.provider ?? "That"} sign-in didn't complete. Please try again.`;
  const code = params.get("code");
  if (!hostedUiUrl || !saved || !code || params.get("state") !== saved.state) throw new Error(failed);
  const res = await fetch(new URL("/oauth2/token", hostedUiUrl), {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "authorization_code",
      client_id: userPoolClientId,
      code,
      redirect_uri: providerRedirectUri(),
      code_verifier: saved.verifier,
    }),
  });
  if (!res.ok) throw new Error(failed);
  const tokens = (await res.json()) as { id_token: string; refresh_token: string; expires_in: number };
  // Facebook accounts made with a phone number have no email to share, and a person is their email here.
  if (!jwtClaims<{ email?: string }>(tokens.id_token)?.email) {
    throw new Error(`${saved.provider ?? "That account"} didn't share an email address. Sign in with your email instead.`);
  }
  saveSession(tokens.id_token, tokens.refresh_token, tokens.expires_in);
  return saved.next;
}

let refreshing: Promise<string | undefined> | undefined;

/** A valid ID token, refreshed when it is within a minute of expiry. Undefined when signed out. */
export async function getIdToken(forceRefresh = false): Promise<string | undefined> {
  const session = readSession();
  if (!session) return undefined;
  if (session.idToken.startsWith("dev.")) return session.idToken;
  if (!forceRefresh && session.expiresAt - Date.now() > 60_000) return session.idToken;
  refreshing ??= (async () => {
    try {
      const res = await cognito<ChallengeResponse>("InitiateAuth", {
        AuthFlow: "REFRESH_TOKEN_AUTH",
        ClientId: getConfig().userPoolClientId,
        AuthParameters: { REFRESH_TOKEN: session.refreshToken },
      });
      const result = res.AuthenticationResult;
      if (!result) throw new Error("No tokens");
      saveSession(result.IdToken, result.RefreshToken ?? session.refreshToken, result.ExpiresIn);
      return result.IdToken;
    } catch (err) {
      // Only Cognito refusing the refresh token signs the person out. No connection (or a Wi-Fi sign-in page
      // answering instead) hands back the expired token, so the request fails as offline and the apps show
      // their saved copy.
      if (!(err instanceof CognitoError)) return session.idToken;
      signOut();
      return undefined;
    } finally {
      refreshing = undefined;
    }
  })();
  return refreshing;
}
