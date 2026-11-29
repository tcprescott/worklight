import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import { App } from "./App";
import { restoreSession } from "./auth";
import { loadConfig } from "./config";
import { startAppLinks } from "./lib/appLinks";
import { startNativePush } from "./lib/nativePush";
import { registerServiceWorker } from "./lib/push";
import { startTelemetry } from "./lib/telemetry";
import { OfflineBanner } from "./ui";

startTelemetry();

const root = createRoot(document.getElementById("root")!);

Promise.all([loadConfig(), restoreSession()])
  .then(() => {
    root.render(
      <StrictMode>
        <OfflineBanner />
        <App />
      </StrictMode>,
    );
    // After the first render, so a link that launched the app lands on its page.
    startAppLinks();
    startNativePush();
  })
  .catch((err: Error) => root.render(<p className="page error">{err.message}</p>));

// Push notifications arrive through the service worker, so it is registered on every visit.
window.addEventListener("load", () => void registerServiceWorker()?.catch(() => undefined));
