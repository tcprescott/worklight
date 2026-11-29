# Places, Please

Places, Please is show management for community theaters and schools.

Low-cost rehearsal scheduling for community theater. Directors break a script into scenes, cast and crew enter
conflicts from their phones, and everyone gets their calls in their own calendar.

Everything runs on pay-per-use AWS services, so a handful of theaters costs about $1 to $2 a month (mostly DNS
and the domain).

## Layout

| Folder | What it is |
| --- | --- |
| `backend` | Python 3.13: the FastAPI HTTP API (run on Lambda through Mangum) and the Cognito magic-link triggers. |
| `infra` | Python AWS CDK app that deploys all of it. |
| `web` | React + Vite app in TypeScript, served from S3 through CloudFront. |

```
Browser ──> CloudFront ──> S3 (web app, config.json)
                     └──> /api/* ──> API Gateway (Cognito JWT) ──> Lambda (FastAPI) ──> DynamoDB
Cognito custom auth ──> magic-link Lambdas ──> SES
```

`backend` and `infra` are one [uv](https://docs.astral.sh/uv/) workspace (`pyproject.toml` and `uv.lock` at the
root). The web app's API types are generated from the backend's OpenAPI schema, so the two can't drift apart.

## Sign-in

- **Magic link:** the user enters an email, gets a one-time link (15 minutes), and can open it on any device.
  Requests are limited to one per minute per address. See `backend/src/places_please/handlers/auth.py` for the
  Cognito challenge sequence.
- **Google and Facebook:** optional, through the Cognito hosted sign-in page.
- **Sign in with Apple:** in the iOS app (see below).

A person is identified by verified email, so signing in by link, Google, Facebook or Apple reaches the same account.
Facebook has no "email verified" flag; it only shares addresses its users have confirmed, and the pre-sign-up
trigger marks them verified. Facebook accounts made with only a phone number can't sign in this way.

## Develop

Requires Python 3.13 with uv, and Node 22.

```sh
uv sync --all-packages     # backend + infra + dev tools into .venv
uv run pytest              # API, magic-link, DynamoDB store and CDK stack tests
uv run ruff check backend infra && uv run mypy

cd web
npm install
npm run typecheck
npm run build              # builds the web app into web/dist
```

The web app's API types (`web/src/api-types.ts`) and the schema they come from (`backend/openapi.json`)
are generated, not committed: `npm run dev`, `build` and `typecheck` regenerate them from the backend first,
so the web app needs `uv` too. To regenerate by hand after changing a route or model: `cd web && npm run gen:api`.

Adding a feature? See [docs/adding-a-feature.md](docs/adding-a-feature.md): routes, tools, tabs, pages and
per-member access all plug in from the feature's own files.

To run the web app locally against a deployed stack, copy `web/public/config.example.json` to
`web/public/config.json`, fill in the stack outputs, and run:

```sh
cd web && VITE_API_PROXY=https://<SiteUrl from the stack outputs> npm run dev
```

### iOS and Android apps

`web/ios` and `web/android` wrap the same web app with [Capacitor](https://capacitorjs.com). The apps are served
from `capacitor://localhost` (iOS) and `https://localhost` (Android), so they call a deployed stack by its full
URL, given at build time:

```sh
cd web
VITE_SITE_URL=https://<SiteUrl from the stack outputs> npm run build:native   # or put it in web/.env.native
npx cap open ios        # Xcode 16+, on a Mac
npx cap open android    # Android Studio
```

The website build doesn't use `VITE_SITE_URL`: it stays same-origin. The stack allows exactly those two app origins
by CORS (on the API and on `config.json`). In the apps, the sign-in is kept in the iOS Keychain or Android Keystore
rather than in the WebView.

Sign-in links (`https://<site>/auth/...`) open the app when it's installed: `build:native` sets the app link domain
from `VITE_SITE_URL`, and the stack publishes the files iOS and Android check once `appleTeamId` and
`androidCertSha256` are set (below). The iOS App ID also needs the Associated Domains capability in the Apple
developer portal. Google and Facebook sign-in in the apps open the system browser and return through the app's own
`placesplease://auth/callback`, which the stack registers with Cognito.

The iOS app also offers Sign in with Apple (App Store guideline 4.8). Apple's own sheet returns a signed identity
token, which the sign-in Lambda checks (Apple's signature, the app's bundle ID, the email, and a one-time nonce)
before signing in that email, the same account a magic link would. It needs no secret or extra AWS cost, only the
Sign in with Apple capability on the App ID. People who pick Hide My Email get an `@privaterelay.appleid.com`
address as their account; for invites and reminders to reach it, register the SES sending domain (or `fromEmail`)
under Sign in with Apple for Email Communication in the developer portal.

Push notifications in the apps go through Firebase Cloud Messaging for both phones (Firebase passes iPhone
notifications on to Apple). Until it's set up, the apps say push isn't switched on and everything else works.
FCM is free. To set it up:

1. Create a Firebase project and add an iOS app and an Android app, both with the ID `com.tcprescott.placesplease`.
2. Download `GoogleService-Info.plist` and add it to the `App` group in Xcode, and put `google-services.json` in
   `web/android/app/`. These hold public identifiers, not secrets, so they can be committed.
3. Enable Push Notifications on the iOS App ID, create an APNs key in the Apple developer portal, and upload it in
   Firebase under Project settings > Cloud Messaging.
4. In Firebase, Project settings > Service accounts > Generate new private key, then store the JSON where the
   stack reads it (a SecureString in SSM's free standard tier):
   `aws ssm put-parameter --type SecureString --name /PlacesPlease-<stage>/fcm-service-account --value file://key.json`.
   Lambdas pick it up on their next cold start. Delete the downloaded key file afterwards.

Offline, the apps show the last copy of each page the person opened (saved on the phone in IndexedDB, per
person), with a banner saying when it was saved, and refuse changes until they're back online. Signing out clears
the copy. The website doesn't save one. See `web/src/lib/offline.ts`.

`npm run native:assets` regenerates the app icons and splash screens from `web/public/brand/`. Building, signing,
versions and the store checklist are in [docs/mobile.md](docs/mobile.md).

Ticket sales (optional, per company) take card payments through Stripe Connect once the Stripe keys are in
SSM; until then they take reservations and door sales. Setup, fees and refunds: [docs/tickets.md](docs/tickets.md).

## Deploy

The CDK CLI runs through `npx`; the stack itself is Python. Synth bundles the backend with uv (arm64 wheels), so
Docker isn't needed.

1. **AWS account and CDK.** Configure AWS credentials, then bootstrap once from `infra/`:
   `npx aws-cdk@2.1146.1 bootstrap -c fromEmail=you@example.org`.
2. **Email.** Verify a sending domain or address in SES. New SES accounts are in the sandbox and can only email
   verified addresses, so request production access before inviting a cast.
3. **Settings.** Fill in the `context` block of `infra/cdk.json`, or pass `-c key=value`:

   | Key | Required | Purpose |
   | --- | --- | --- |
   | `fromEmail` | yes | Sender for sign-in links and invites |
   | `sesDomain` | no | Domain to verify in SES; DKIM records are printed as outputs |
   | `alertEmail` | no | Creates an AWS Budget alert at `monthlyBudgetUsd` (default $5) |
   | `appUrl` | no | Custom domain URL, once you have one; otherwise the CloudFront URL is used |
   | `contactEmail` | before launch | Privacy and support address shown on `/privacy` and `/terms` (e.g. `privacy@<your domain>`) |
   | `cognitoDomainPrefix` | for Google or Facebook | Prefix for the Cognito hosted sign-in domain |
   | `googleClientId` | for Google | Google OAuth client id |
   | `googleClientSecretName` | for Google | Secrets Manager secret holding the Google client secret (about $0.40/month) |
   | `facebookAppId` | for Facebook | Meta app's App ID |
   | `facebookAppSecretName` | for Facebook | Secrets Manager secret holding the Meta App Secret as plain text (about $0.40/month) |
   | `appleTeamId` | for the iOS app | Apple developer Team ID; publishes `/.well-known/apple-app-site-association` so sign-in links open the app |
   | `androidCertSha256` | for the Android app | SHA-256 of the app signing certificate(s), comma-separated; publishes `/.well-known/assetlinks.json` |

4. **Deploy:** build the web app (`cd web && npm run build`), then from `infra/` run
   `npx aws-cdk@2.1146.1 deploy PlacesPlease-staging`. The site URL is in the `SiteUrl` output.

Each environment is its own stack, named by the `stage` context value (default `staging`). A production stack later
is `-c stage=production`, deployed beside staging in the same or another account.

For Google sign-in, add `https://<cognitoDomainPrefix>.auth.<region>.amazoncognito.com/oauth2/idpresponse` as an
authorized redirect URI in the Google Cloud console.

For Facebook sign-in, create an app at developers.facebook.com (use case "Authenticate and request data from
users with Facebook Login", which includes `email` and `public_profile` without App Review). Under Facebook Login >
Settings, add the same `.../oauth2/idpresponse` URL as a valid OAuth redirect URI. Add the site's privacy policy
URL and data deletion instructions under App settings > Basic, then switch the app to Live. Store the App Secret:
`aws secretsmanager create-secret --name places-please/facebook --secret-string '<App Secret>'`.

### Deploying from GitHub

The **Deploy** workflow (Actions tab, "Run workflow") tests, builds and deploys to the environment you pick. It signs
in to AWS through OIDC, so no AWS keys are stored in GitHub. One-time setup per environment:

1. Bootstrap CDK in the account (step 1 above).
2. From `infra/`, with your own AWS credentials, create the role the workflow assumes:
   `npx aws-cdk@2.1146.1 deploy PlacesPleaseGithubDeploy-staging -c fromEmail=you@example.org`. If the account already has
   a GitHub OIDC provider (from another project, or from staging when adding production), pass its ARN with
   `-c githubOidcProviderArn=...`. Copy the `DeployRoleArn` output.
3. In GitHub, Settings > Environments, create an environment named `staging` and add these **variables**:

   | Variable | Required | Same as context key |
   | --- | --- | --- |
   | `AWS_DEPLOY_ROLE_ARN` | yes | the `DeployRoleArn` output |
   | `AWS_REGION` | no | defaults to `us-east-1` |
   | `FROM_EMAIL` | yes | `fromEmail` |
   | `SES_DOMAIN`, `APP_URL`, `ALERT_EMAIL`, `CONTACT_EMAIL`, `MONTHLY_BUDGET_USD` | no | `sesDomain`, `appUrl`, `alertEmail`, `contactEmail`, `monthlyBudgetUsd` |
   | `COGNITO_DOMAIN_PREFIX`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET_NAME` | for Google | as above |
   | `COGNITO_DOMAIN_PREFIX`, `FACEBOOK_APP_ID`, `FACEBOOK_APP_SECRET_NAME` | for Facebook | as above |
   | `APPLE_TEAM_ID`, `ANDROID_CERT_SHA256` | for the apps | `appleTeamId`, `androidCertSha256` |

   Only runs in that GitHub environment can assume its role. Add required reviewers to the environment if you want
   each deploy approved.

To add production: repeat these steps with `production`, then add `production` to the workflow's environment options.

## Roadmap

Phase 1 (this) covers accounts, theaters, shows, roles and invites. Next: script breakdown and conflicts, then
scheduling, then calendar feeds, reminders and announcements, then the public APIs (REST, GraphQL, MCP), mobile
apps, and optional billing with SMS.
