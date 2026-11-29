// Builds the source images for the iOS and Android icons and splash screens from the brand files in
// public/brand/, then has @capacitor/assets cut every size each platform needs into ios/ and android/.
//
//   npm run native:assets
//
// The source images (assets/) are regenerated each run and not kept in git; the per-platform output is.
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import sharp from "sharp";

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const brand = (name) => readFileSync(join(web, "public/brand", name));
const out = join(web, "assets");
mkdirSync(out, { recursive: true });

// Brand colours (see public/brand and the logo README).
const PLUM = "#6D3B8E";
const PAPER = "#FAF7F2";
const INK = "#221D1A";

const ICON = 1024;
const SPLASH = 2732;

// The square store icon, full bleed (public/brand/app-icon.svg). Without its plum square it is the bare symbol,
// sized for the icon's safe area, which Android's adaptive icons need as a separate foreground layer.
const appIcon = brand("app-icon.svg").toString();
const symbolOnly = appIcon.replace(/<rect width="100" height="100"[^>]*\/>/, "");
if (symbolOnly === appIcon) throw new Error("app-icon.svg no longer starts with its background square");

function render(svg, size) {
  return sharp(Buffer.from(svg), { density: 72 * (size / 100) })
    .resize(size, size)
    .png()
    .toBuffer();
}

async function onBackground(colour, size, overlay, overlaySize, file) {
  const offset = Math.round((size - overlaySize) / 2);
  await sharp({ create: { width: size, height: size, channels: 4, background: colour } })
    .composite([{ input: overlay, left: offset, top: offset }])
    .png()
    .toFile(join(out, file));
}

// The wordmark logo's size, from its viewBox (both logo files share it).
const [, , LOGO_W, LOGO_H] = /viewBox="([^"]+)"/
  .exec(brand("places-please-logo.svg").toString())[1]
  .split(/\s+/)
  .map(Number);

async function logo(svg, width) {
  return sharp(brand(svg), { density: 72 * (width / LOGO_W) })
    .resize(width)
    .png()
    .toBuffer();
}

// iOS (and Android launchers without adaptive icons): the store icon as is. The platforms round the corners.
await sharp(await render(appIcon, ICON)).toFile(join(out, "icon-only.png"));
// Android adaptive icon: launchers mask it to a circle or squircle and keep only the middle ~66%, so the
// symbol is shrunk to fit inside that on a transparent layer, over a plain plum one.
const fg = 820;
await onBackground("#00000000", ICON, await render(symbolOnly, fg), fg, "icon-foreground.png");
await sharp({ create: { width: ICON, height: ICON, channels: 4, background: PLUM } })
  .png()
  .toFile(join(out, "icon-background.png"));
// Splash: the full logo, centred, on paper (light) and ink (dark), as in the app itself.
const logoWidth = 1300;
const logoHeight = Math.round((logoWidth * LOGO_H) / LOGO_W);
for (const [file, colour, svg] of [
  ["splash.png", PAPER, "places-please-logo.svg"],
  ["splash-dark.png", INK, "places-please-logo-on-dark.svg"],
]) {
  await sharp({ create: { width: SPLASH, height: SPLASH, channels: 4, background: colour } })
    .composite([
      {
        input: await logo(svg, logoWidth),
        left: Math.round((SPLASH - logoWidth) / 2),
        top: Math.round((SPLASH - logoHeight) / 2),
      },
    ])
    .png()
    .toFile(join(out, file));
}

execFileSync(
  "npx",
  [
    "capacitor-assets",
    "generate",
    "--ios",
    "--android",
    "--iconBackgroundColor",
    PLUM,
    "--iconBackgroundColorDark",
    PLUM,
    "--splashBackgroundColor",
    PAPER,
    "--splashBackgroundColorDark",
    INK,
  ],
  { cwd: web, stdio: "inherit" },
);
