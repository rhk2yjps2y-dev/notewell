// Makes the Chrome Web Store screenshots (1280x800) and promo tile (440x280) from the real
// extension, running against a QuillBird test server with a fictional patient.
//
//   node packaging/chrome-web-store/make_assets.mjs
//
// Needs Python with QuillBird installed (QUILLBIRD_PYTHON, default "python"), Playwright, and
// Pillow for the system python3 (to put the side panel next to the sample EMR).
import { execFileSync, spawn } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "..", "..");
const extSrc = join(root, "apps", "chrome-extension");
const out = join(here, "assets");
const work = mkdtempSync(join(tmpdir(), "qb-store-"));
mkdirSync(out, { recursive: true });
const SERVER = "http://127.0.0.1:47321";
const EMR_PORT = 47380;
const W = 1280, H = 800, PANEL = 400;

const NOTE = `SUBJECTIVE
- Pt reports R knee pain 3/10 at rest and 5/10 on stairs, down from 6/10 last week.
- Doing HEP daily; quad sets and heel slides feel easier.

OBJECTIVE
- R knee AROM: flexion 118°, extension -2°.
- R quad strength 4/5.
- INTERVENTIONS:
  - Therapeutic exercise: mini squats 3x10, 6" step-ups 3x10, SLR 3x12 (15 min).
  - Manual therapy: patellar mobilizations, tibiofemoral mobilization grade III (10 min).
  - Neuromuscular re-education: single-leg balance on foam 3x30 s (8 min).

ASSESSMENT
- Improving flexion ROM and stair tolerance. Quad weakness still limits descending stairs; skilled PT needed to progress strengthening and balance.

PLAN
- Add step-downs and lateral band walks next visit.
- HEP: add wall sits 3x30 s.
- Continue 2x/week.`;

const ext = join(work, "ext");
cpSync(extSrc, ext, { recursive: true, filter: (p) => !p.includes(join(extSrc, "test")) });
const manifest = JSON.parse(readFileSync(join(ext, "manifest.json"), "utf8"));
manifest.host_permissions.push(`http://127.0.0.1:${EMR_PORT}/*`);
writeFileSync(join(ext, "manifest.json"), JSON.stringify(manifest));

const emr = createServer((_, res) => {
  res.writeHead(200, { "content-type": "text/html" });
  res.end(readFileSync(join(here, "sample-emr.html")));
}).listen(EMR_PORT, "127.0.0.1");

const py = spawn(process.env.QUILLBIRD_PYTHON || "python", [join(extSrc, "test", "server.py"), "47321", join(work, "data")], {
  stdio: ["ignore", "pipe", "inherit"],
  env: { ...process.env, QB_TEST_NOTE: NOTE, QB_TEST_TRANSCRIPT: "How's the knee today? Better. About a three at rest, maybe a five on the stairs…" },
});
const code = await new Promise((resolve, reject) => {
  let buf = "";
  py.stdout.on("data", (d) => { buf += d; const m = buf.match(/SETUP (\S+)/); if (m) resolve(m[1]); });
  py.on("exit", (c) => reject(new Error(`server exited (${c})`)));
});
for (let i = 0; i < 50; i++) {
  try { if ((await fetch(`${SERVER}/api/health`)).ok) break; } catch {}
  await new Promise((r) => setTimeout(r, 200));
}
await fetch(`${SERVER}/api/auth/setup`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ setup_code: code, username: "j.rivera", password: "violet-harbor-lantern-42" }),
});

function compose(emrPng, panelPng, name) {
  execFileSync("python3", ["-c", `
import sys
from PIL import Image, ImageDraw
emr, panel, dest = sys.argv[1:4]
canvas = Image.new("RGB", (${W}, ${H}), "white")
canvas.paste(Image.open(emr).convert("RGB"), (0, 0))
canvas.paste(Image.open(panel).convert("RGB"), (${W - PANEL}, 0))
ImageDraw.Draw(canvas).line([(${W - PANEL - 1}, 0), (${W - PANEL - 1}, ${H})], fill=(200, 205, 212), width=1)
canvas.save(dest)
`, emrPng, panelPng, join(out, name)]);
  console.log(`wrote assets/${name}`);
}

const context = await chromium.launchPersistentContext(join(work, "profile"), {
  channel: "chromium",
  headless: true,
  args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`, "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"],
});
try {
  const sw = context.serviceWorkers()[0] || (await context.waitForEvent("serviceworker"));
  const id = new URL(sw.url()).host;
  const page = await context.newPage();
  await page.setViewportSize({ width: W - PANEL, height: H });
  await page.goto(`http://127.0.0.1:${EMR_PORT}/`);
  const panel = await context.newPage();
  await panel.setViewportSize({ width: PANEL, height: H });
  await panel.emulateMedia({ reducedMotion: "reduce" });
  await panel.goto(`chrome-extension://${id}/sidepanel.html`);
  await panel.fill("input[name=username]", "j.rivera");
  await panel.fill("input[name=password]", "violet-harbor-lantern-42");
  await panel.click("#signin-form button[type=submit]");
  await panel.waitForSelector("#view-main:not([hidden])");

  // 2: recording.
  await panel.fill("#label", "J.D. R knee");
  await panel.click("#btn-record");
  await panel.waitForTimeout(1300);
  await page.screenshot({ path: join(work, "emr-empty.png") });
  // Show a typical session length rather than the few seconds this script records: swap in a
  // copy of the timer that the panel doesn't update, then put the real one back.
  const swap = (on) => panel.evaluate((on) => {
    if (on) {
      const t = document.getElementById("timer");
      const copy = t.cloneNode();
      copy.id = "timer-shot";
      copy.textContent = "18:42";
      t.id = "timer-real";
      t.hidden = true;
      t.after(copy);
    } else {
      document.getElementById("timer-shot").remove();
      const t = document.getElementById("timer-real");
      t.id = "timer";
      t.hidden = false;
    }
  }, on);
  await swap(true);
  await panel.screenshot({ path: join(work, "panel-rec.png") });
  await swap(false);
  await panel.click("#btn-stop");
  await panel.waitForSelector("#note-block:not([hidden])", { timeout: 30000 });

  // 1: the note beside the EMR, Subjective and Objective already inserted.
  await page.bringToFront();
  for (const [field, n] of [["#s", 1], ["#o", 2]]) {
    await page.focus(field);
    await panel.click(`.section:nth-child(${n}) button.primary`);
    await panel.waitForSelector("#banner.ok:not([hidden])");
  }
  await page.focus("#a");
  await panel.evaluate(() => {
    document.getElementById("banner").hidden = true;
    document.querySelector(".section:nth-child(3)").scrollIntoView({ block: "center" });
  });
  await page.screenshot({ path: join(work, "emr-filled.png") });
  await panel.screenshot({ path: join(work, "panel-note.png") });

  // 3: privacy and EMR permissions in settings.
  await panel.click("#btn-settings");
  await panel.waitForSelector("#sites li");
  await panel.evaluate(() => {
    // Hide the test page's own address (allowed only for this script).
    document.getElementById("sites").innerHTML = '<li class="empty">None yet.</li>';
    window.scrollTo(0, document.body.scrollHeight);
  });
  await panel.screenshot({ path: join(work, "panel-settings.png") });

  compose(join(work, "emr-filled.png"), join(work, "panel-note.png"), "screenshot-1-note.png");
  compose(join(work, "emr-empty.png"), join(work, "panel-rec.png"), "screenshot-2-record.png");
  compose(join(work, "emr-filled.png"), join(work, "panel-settings.png"), "screenshot-3-privacy.png");

  // Promo tile.
  const tile = await context.newPage();
  await tile.setViewportSize({ width: 440, height: 280 });
  const icon = readFileSync(join(extSrc, "icons", "icon-128.png")).toString("base64");
  const font = readFileSync(join(extSrc, "fonts", "figtree-latin.woff2")).toString("base64");
  await tile.setContent(`<!doctype html><style>
    @font-face { font-family: F; src: url(data:font/woff2;base64,${font}); font-weight: 400 800; }
    body { margin: 0; width: 440px; height: 280px; background: #1f5fd6; color: #fff; font-family: F, sans-serif;
      display: flex; flex-direction: column; justify-content: center; padding: 0 36px; box-sizing: border-box; }
    .row { display: flex; align-items: center; gap: 14px; }
    img { width: 56px; height: 56px; border-radius: 14px; box-shadow: 0 0 0 2px rgba(255,255,255,.35); }
    h1 { font-size: 34px; margin: 0; letter-spacing: -.02em; }
    p { font-size: 19px; line-height: 1.35; margin: 18px 0 0; opacity: .95; }
  </style><div class="row"><img src="data:image/png;base64,${icon}"><h1>QuillBird</h1></div>
  <p>The private PT scribe<br>beside your EMR.</p>`);
  await tile.screenshot({ path: join(out, "promo-tile-440x280.png") });
  console.log("wrote assets/promo-tile-440x280.png");
} finally {
  await context.close();
  py.kill();
  emr.close();
}
