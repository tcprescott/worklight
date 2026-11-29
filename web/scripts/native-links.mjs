// Points the iOS and Android projects at the site whose sign-in links should open the app (Universal Links
// and App Links), taken from VITE_SITE_URL (environment or .env.native) like the rest of the native build.
// Writes two small files that aren't kept in git:
//   ios/App/app-links.xcconfig            APP_LINK_HOST, used by ios/App/App/App.entitlements
//   android/app/app-links.properties      appLinkHost, used by android/app/build.gradle
import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { loadEnv } from "vite";

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const site = loadEnv("native", web, "VITE_").VITE_SITE_URL;
if (!site) throw new Error("Set VITE_SITE_URL to the deployed site (e.g. its CloudFront URL) to build the apps.");
const { host, protocol } = new URL(site);
if (protocol !== "https:") throw new Error(`VITE_SITE_URL must be https (app links require it), got ${site}`);

writeFileSync(join(web, "ios/App/app-links.xcconfig"), `// Written by scripts/native-links.mjs.\nAPP_LINK_HOST = ${host}\n`);
writeFileSync(join(web, "android/app/app-links.properties"), `# Written by scripts/native-links.mjs.\nappLinkHost=${host}\n`);
console.log(`App links: https://${host}/auth/*`);
