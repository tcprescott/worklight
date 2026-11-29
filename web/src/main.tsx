import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import { App } from "./App";
import { isSignedIn, restoreSession, signOut } from "./auth";
import { loadConfig } from "./config";
import { startAppLinks } from "./lib/appLinks";
import { startAppLock } from "./lib/appLock";
import { startNativePush } from "./lib/nativePush";
import { startNativeShell } from "./lib/nativeShell";
import { registerServiceWorker } from "./lib/push";
import { startTelemetry } from "./lib/telemetry";
import { AppLockScreen, OfflineBanner } from "./ui";
import { navigate } from "./router";

startTelemetry();

const root = createRoot(document.getElementById("root")!);

Promise.all([loadConfig(), restoreSession()])
  .then(() => {
    // Before the first render, so a locked app never shows a page underneath.
    startAppLock(isSignedIn());
    root.render(
      <StrictMode>
        <OfflineBanner />
        <App />
        <AppLockScreen
          onSignOut={() => {
            signOut();
            navigate("/", true);
          }}
        />
      </StrictMode>,
    );
    // After the first render, so a link that launched the app lands on its page.
    startAppLinks();
    startNativePush();
  })
  .catch((err: Error) => root.render(<p className="page error">{err.message}</p>))
  // Hides the splash screen either way, so an error is shown rather than hidden behind it.
  .finally(startNativeShell);

// Push notifications arrive through the service worker, so it is registered on every visit.
window.addEventListener("load", () => void registerServiceWorker()?.catch(() => undefined));
