import type { CapacitorConfig } from "@capacitor/cli";

// The iOS and Android apps wrap the same build as the website (dist/). See docs/mobile.md.
const config: CapacitorConfig = {
  appId: "com.tcprescott.placesplease",
  appName: "Places, Please",
  webDir: "dist",
  plugins: {
    // lib/nativeShell.ts hides it once the first page has drawn.
    SplashScreen: { launchAutoHide: false, backgroundColor: "#FAF7F2" },
    // Show notifications that arrive while the app is open, too.
    FirebaseMessaging: { presentationOptions: ["alert", "badge", "sound"] },
  },
  experimental: {
    // Avoids a Swift Package Manager name clash between this plugin and the Firebase SDK it pulls in.
    ios: { spm: { packageOptions: { "@capacitor-firebase/messaging": { symlink: true } } } },
  },
};

export default config;
