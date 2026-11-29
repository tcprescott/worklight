/**
 * Stands in for the Firebase JS SDK ("firebase/messaging"), which @capacitor-firebase/messaging imports for its
 * browser version. The website uses its own web push (lib/push.ts) and only calls the plugin inside the apps,
 * so this keeps the SDK out of the bundle (vite.config.ts points the import here).
 */
const unavailable = () => {
  throw new Error("Firebase messaging is only used in the iOS and Android apps.");
};

export const getMessaging = unavailable;
export const getToken = unavailable;
export const deleteToken = unavailable;
export const onMessage = unavailable;
export const isSupported = async () => false;
