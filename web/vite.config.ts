import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

// `npm run dev` talks to a deployed stack: set VITE_API_PROXY to its CloudFront URL.
// `npm run dev:local` talks to dev/devserver.py on port 8787 and serves public/config.local.json.
const local = process.env.PLACES_PLEASE_LOCAL === "1";
const target = local ? `http://127.0.0.1:${process.env.PLACES_PLEASE_API_PORT ?? "8787"}` : process.env.VITE_API_PROXY;

export default defineConfig(({ mode }) => {
  // `npm run build:native` builds in "native" mode for the iOS and Android apps, which must be told the site
  // to call (VITE_SITE_URL, from the environment or web/.env.native). The website build never needs it.
  if (mode === "native" && !loadEnv(mode, process.cwd(), "VITE_").VITE_SITE_URL) {
    throw new Error("Set VITE_SITE_URL to the deployed site (e.g. its CloudFront URL) to build the apps.");
  }
  return {
    resolve: {
      // The push plugin's browser version wants the Firebase JS SDK; the site never uses it (src/lib/firebaseWebStub.ts).
      alias: { "firebase/messaging": fileURLToPath(new URL("./src/lib/firebaseWebStub.ts", import.meta.url)) },
    },
    plugins: [
      react(),
      {
        name: "places-please-local-config",
        configureServer(server) {
          if (!local) return;
          server.middlewares.use("/config.json", (_req, res) => {
            res.setHeader("content-type", "application/json");
            res.end(JSON.stringify({ region: "us-east-1", userPoolId: "local", userPoolClientId: "local", hostedUiUrl: null, googleEnabled: false, devAuth: true }));
          });
        },
      },
    ],
    server: {
      proxy: target
        ? Object.fromEntries(["/api", "/mcp", "/oauth", "/.well-known"].map((p) => [p, { target, changeOrigin: true }]))
        : undefined,
    },
  };
});
