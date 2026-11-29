import type { CapacitorConfig } from "@capacitor/cli";

// The iOS and Android apps wrap the same build as the website (dist/). See docs/mobile.md.
const config: CapacitorConfig = {
  appId: "com.tcprescott.placesplease",
  appName: "Places, Please",
  webDir: "dist",
};

export default config;
