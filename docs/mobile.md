# The iOS and Android apps

`web/ios` and `web/android` wrap the website build (`web/dist`) with [Capacitor](https://capacitorjs.com) 8. The
app ID is `com.tcprescott.placesplease` on both (URL scheme `placesplease`). Everything that behaves differently
in the apps goes through `web/src/lib/native.ts` (`isNative()`), so the website is unchanged.

## Build and run

You need Node 22 and `uv` (the API types are generated from the backend), plus Xcode 16 or later on a Mac for
iOS and Android Studio (with JDK 21) for Android.

```sh
cd web
npm ci
VITE_SITE_URL=https://<SiteUrl from the stack outputs> npm run build:native   # or put it in web/.env.native
npx cap open ios        # then Run in Xcode, on a simulator or a plugged-in iPhone
npx cap open android    # then Run in Android Studio
```

`build:native` builds the web app with the site's address baked in, writes the app link host for both projects
(`scripts/native-links.mjs`) and copies everything into the native projects (`cap sync`). Run it again after any
web change. `npm run native:assets` redraws the icons and splash screens from `web/public/brand/`.

Push needs the Firebase files (`GoogleService-Info.plist`, `google-services.json`), and sign-in links opening the
app needs `appleTeamId` / `androidCertSha256` on the stack. Both are in the README under "iOS and Android apps".
Without them the apps still run: push says it isn't switched on, and sign-in links open in the browser.

## What the apps add

| | Where |
| --- | --- |
| Status bar with dark icons on the paper background, content kept clear of the notch and home bar | `lib/nativeShell.ts`, `styles.css` (`--safe-top`, `--safe-bottom`) |
| Splash screen held until the first page draws | `capacitor.config.ts`, `lib/nativeShell.ts` |
| Android back button: closes a dialog, then goes back, then leaves the app | `lib/nativeShell.ts` |
| Links to other sites open in the in-app browser; links to our own site open in the app | `lib/nativeShell.ts` |
| A light haptic tap on main buttons and tabs | `lib/nativeShell.ts` |
| Add to calendar puts a call straight into the phone's calendar (one permission prompt; the system's new-event sheet if declined) | `lib/nativeCalendar.ts` |
| Optional app lock (Face ID, Touch ID, fingerprint or passcode), per phone, under Account | `lib/appLock.ts` |
| Read-only offline copy of the pages the person opened | `lib/offline.ts` |
| Push through Firebase Cloud Messaging | `lib/nativePush.ts`, `backend/.../fcm.py` |
| Sign in with Apple (iOS), and Google and Facebook through the system browser | `auth.ts` |
| Delete my account (also on the website), explained at `/delete-account` | `pages/Account.tsx`, `services/accounts.py` |

## Versions

Every upload to a store needs a higher build number than the last; the version is what people see.

| | Version people see | Build number |
| --- | --- | --- |
| iOS | `MARKETING_VERSION` (Xcode: App target > General > Version) | `CURRENT_PROJECT_VERSION` (Build) |
| Android | `versionName` in `web/android/app/build.gradle` | `versionCode` in the same file |

Keep the two versions the same (for example 1.2.0 on both) and bump both build numbers together. A web-only
change still needs a new build and upload for the apps to get it, since the web app is bundled inside them.

## Signing

Neither store accepts an unsigned app, and both need a paid developer account. Nothing here is signed in CI.

**iOS.** Join the Apple Developer Program (US$99 a year). In the developer portal, register the App ID
`com.tcprescott.placesplease` with the capabilities Sign in with Apple, Push Notifications and Associated Domains.
In Xcode, pick your team under App target > Signing & Capabilities and leave "Automatically manage signing" on.
Product > Archive, then Distribute App > App Store Connect uploads it. The `aps-environment` entitlement is
`development`; Xcode switches it to production when it signs for the App Store.

**Android.** Create a Google Play developer account (US$25 once). Turn on Play App Signing (the default) so Google
keeps the key that signs what people install, and you keep only an upload key:

```sh
keytool -genkeypair -v -keystore ~/places-please-upload.jks -alias upload -keyalg RSA -keysize 2048 -validity 10000
```

Keep the keystore and its passwords out of git (a password manager is a good home). In Android Studio, Build >
Generate Signed App Bundle uses it to make the `.aab` to upload. After the first upload, Play Console > Setup >
App signing shows the app signing key's SHA-256: put that (and the upload key's, for builds you install directly)
in `androidCertSha256` so sign-in links open the app.

## Store checklist

Both stores:

- A privacy policy at a public URL: `https://<site>/privacy` (terms of use at `https://<site>/terms`; Apple's
  standard EULA can stay, since the terms include the clauses Apple requires). Set the stack's `contactEmail` first so
  the pages show a contact address, and set `LEGAL_DRAFT` to false in `web/src/pages/legal/LegalPage.tsx` once a
  lawyer has reviewed them. Update the pages when the data listed below changes.
- Account deletion: in the app under Account > Delete my account, and explained at `https://<site>/delete-account`
  (give that URL to Google Play and as Facebook's "data deletion instructions URL").
- A support URL or email address, a short and long description, an icon (from `web/public/brand/`) and
  screenshots from a phone (and an iPad for iOS, since the app runs on iPad).
- A way for the reviewer to sign in. Sign-in is by emailed link, which a reviewer can't receive; see
  "Reviewer sign-in" below.

What the app collects, for App Store Connect's App Privacy and Play's Data safety form. All of it is linked to the
person's account, none is used for tracking or advertising, nothing is sold or shared with third parties, it's
encrypted in transit, and people can delete it (Delete my account):

| Data | What it is | Why |
| --- | --- | --- |
| Name, email address, phone number | Profile and contact sheet | App functionality |
| Health | Optional medical notes and emergency contacts (safety info) | App functionality |
| Photos | Costume and prop pictures people add | App functionality |
| Other user content | Conflicts, notes, sizes and measurements | App functionality |
| User ID | The account's own id | App functionality, analytics |
| Product interaction | Screens and key actions (usage telemetry, can be turned off under Account) | Analytics |
| Device ID | The push token, only when notifications are on | App functionality |

The apps also ask to add events to the phone's calendar (Add to calendar). On iOS 17 and later that's add-only;
Android's permission includes reading, but the app never reads calendar events, and nothing from the calendar
leaves the phone, so it isn't "collected" data for either form. No third-party analytics or ad SDKs are in the apps. Firebase is used only for push messages (no Analytics).

**App Store.** Create the app in App Store Connect with the bundle ID above. Answer export compliance as "uses
only standard encryption" (HTTPS); `ITSAppUsesNonExemptEncryption` is set to false in `Info.plist` so you aren't
asked on each upload. The age rating questionnaire: no objectionable content; people under 13 do use it in
youth productions, but it isn't made for children, so don't put it in the Kids category.

**Google Play.** Fill in the Data safety form (table above), content rating, target audience (13 and over is the
simplest: choosing ages under 13 brings in the Families policy) and the account deletion URL. New personal
developer accounts must run a **closed test with at least 12 testers for 14 days in a row** before they can apply
for production: create a closed testing track, add the testers' Google accounts (an email list or a Google
Group), upload the signed `.aab` there, and share the opt-in link. Keep a few spare testers, since the 12 have
to stay opted in for the whole 14 days.

## Reviewer sign-in

Reviewers can't receive the emailed link, so one demo address can sign in with a passcode instead. It's off until
you turn it on, works only for that address, and turns off again within five minutes of deleting the parameter
(`backend/src/places_please/reviewer_sign_in.py`).

1. Pick a demo address you control (it receives the usual emails too) and a passcode of at least 24 random
   characters, for example from a password manager.
2. Store both where the sign-in check reads them (SSM's free standard tier):
   `aws ssm put-parameter --type SecureString --name /PlacesPlease-<stage>/reviewer-sign-in --value '{"email": "<demo address>", "passcode": "<passcode>"}'`
3. Sign in as the demo address once and set up something worth reviewing: a company, a show with a few calls,
   and the demo account in the cast, so the reviewer sees a filled-in app rather than an empty one.
4. In App Store Connect (App Review Information) and Play Console (App access), give the address and passcode
   with these steps: "Enter the email, tap Email me a sign-in link, then tap Have a review passcode? and enter
   the passcode."
5. After approval, delete it: `aws ssm delete-parameter --name /PlacesPlease-<stage>/reviewer-sign-in`. Put it
   back (with a new passcode) before the next submission.

## Continuous integration

`.github/workflows/mobile.yml` runs when `web/` or the backend changes: an unsigned Android release bundle
(kept as a build artifact for a week) and an iOS simulator build without signing. They check that the apps still
build; they aren't for uploading. Set the repository variable `NATIVE_SITE_URL` to the site's address to make the
Android artifact talk to a real stack; without it, builds point at a reserved `.invalid` address.
