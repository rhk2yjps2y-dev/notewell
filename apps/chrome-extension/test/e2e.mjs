// End-to-end test of the QuillBird Chrome extension in a real Chromium.
//
//   node e2e.mjs [screenshot-dir]
//
// Starts a QuillBird test server (stand-in transcription and note writing) on 127.0.0.1:47321,
// loads the extension, signs in from the side panel, records with Chromium's fake microphone,
// gets a note, and inserts it into a test EMR page (a textarea, a rich-text box and an iframe).
// Needs Python with QuillBird installed (QUILLBIRD_PYTHON, default "python") and Playwright.
import { spawn } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const here = dirname(fileURLToPath(import.meta.url));
const shots = process.argv[2];
if (shots) mkdirSync(shots, { recursive: true });
const SERVER = "http://127.0.0.1:47321";
const EMR_PORT = 47380;
const PASSWORD = "violet-harbor-lantern-42";

function check(cond, message) {
  if (!cond) throw new Error(`FAILED: ${message}`);
  console.log(`ok - ${message}`);
}

// The extension, plus permission for the test EMR page (a real user grants this with one click).
const ext = mkdtempSync(join(tmpdir(), "qb-ext-"));
cpSync(join(here, ".."), ext, { recursive: true, filter: (p) => !p.includes(`${join(here, "..", "test")}`) });
const manifest = JSON.parse(readFileSync(join(ext, "manifest.json"), "utf8"));
manifest.host_permissions.push(`http://127.0.0.1:${EMR_PORT}/*`);
writeFileSync(join(ext, "manifest.json"), JSON.stringify(manifest));

const emr = createServer((_, res) => {
  res.writeHead(200, { "content-type": "text/html" });
  res.end(readFileSync(join(here, "emr.html")));
}).listen(EMR_PORT, "127.0.0.1");

const py = spawn(process.env.QUILLBIRD_PYTHON || "python", [join(here, "server.py"), "47321", mkdtempSync(join(tmpdir(), "qb-data-"))], { stdio: ["ignore", "pipe", "inherit"] });
const setupCode = await new Promise((resolve, reject) => {
  let out = "";
  py.stdout.on("data", (d) => {
    out += d;
    const m = out.match(/SETUP (\S+)/);
    if (m) resolve(m[1]);
  });
  py.on("exit", (c) => reject(new Error(`server exited (${c})`)));
});
for (let i = 0; i < 50; i++) {
  try {
    if ((await fetch(`${SERVER}/api/health`)).ok) break;
  } catch {}
  await new Promise((r) => setTimeout(r, 200));
}

let context;
const errors = [];
try {
  const r = await fetch(`${SERVER}/api/auth/setup`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ setup_code: setupCode, username: "pt.admin", password: PASSWORD }),
  });
  check(r.ok, "administrator created");

  context = await chromium.launchPersistentContext(mkdtempSync(join(tmpdir(), "qb-profile-")), {
    channel: "chromium",
    headless: true,
    viewport: { width: 400, height: 900 },
    deviceScaleFactor: 2,
    args: [
      `--disable-extensions-except=${ext}`,
      `--load-extension=${ext}`,
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
    ],
  });
  const sw = context.serviceWorkers()[0] || (await context.waitForEvent("serviceworker"));
  const id = new URL(sw.url()).host;
  check(/^[a-p]{32}$/.test(id), `extension loaded (${id})`);

  const page = await context.newPage();
  await page.goto(`http://127.0.0.1:${EMR_PORT}/`);

  const panel = await context.newPage();
  // The wrong-password attempt below logs an expected 401.
  panel.on("console", (m) => m.type() === "error" && !m.text().includes("status of 401") && errors.push(m.text()));
  panel.on("pageerror", (e) => errors.push(e.message));
  await panel.goto(`chrome-extension://${id}/sidepanel.html`);
  await panel.waitForSelector("#view-signin:not([hidden])");
  check(true, "side panel asks to sign in");
  if (shots) await panel.screenshot({ path: join(shots, "1-signin.png") });

  await panel.fill("input[name=username]", "pt.admin");
  await panel.fill("input[name=password]", "wrong-password-123");
  await panel.click("#signin-form button[type=submit]");
  await panel.waitForSelector("#banner.error:not([hidden])");
  check((await panel.textContent("#banner")).includes("Incorrect"), "wrong password is refused");

  await panel.fill("input[name=password]", PASSWORD);
  await panel.click("#signin-form button[type=submit]");
  await panel.waitForSelector("#view-main:not([hidden])");
  check(await panel.$eval("#template", (s) => s.value) === "pt-daily", "signed in; PT daily note is the default");
  const stored = await sw.evaluate(() => chrome.storage.session.get(null));
  check(typeof stored.token === "string", "token kept in session (memory-only) storage");
  const onDisk = await sw.evaluate(() => chrome.storage.local.get(null));
  check(!JSON.stringify(onDisk).includes(stored.token), "token never written to disk storage");

  await panel.fill("#label", "J.D. R knee");
  await panel.click("#btn-record");
  await panel.waitForSelector("#rec-live:not([hidden])");
  await panel.waitForTimeout(2200);
  if (shots) await panel.screenshot({ path: join(shots, "2-recording.png") });
  check((await panel.textContent("#timer")) !== "0:00", "recording with the microphone");
  await panel.click("#btn-stop");
  await panel.waitForSelector("#note-block:not([hidden])", { timeout: 30000 });
  const titles = await panel.$$eval(".section h3", (hs) => hs.map((h) => h.textContent));
  check(titles.join(",") === "Subjective,Objective,Assessment,Plan", `note split into sections (${titles})`);
  check((await panel.inputValue("#transcript")).includes("knee"), "transcript shown");
  if (shots) await panel.screenshot({ path: join(shots, "3-note.png"), fullPage: true });

  const current = (await sw.evaluate(() => chrome.storage.session.get("current"))).current;
  check(current?.note?.includes("SUBJECTIVE"), "current note available to the right-click menu");

  // Insert one section into the EMR's textarea.
  await page.bringToFront();
  await page.focus("#subjective");
  await panel.click(".section:nth-child(1) button.primary");
  await panel.waitForSelector("#banner.ok:not([hidden])");
  check((await page.inputValue("#subjective")) === "- R knee pain 3/10.", "section inserted into the EMR textarea");
  check((await page.evaluate(() => window.inputEvents)) > 0, "EMR page notified of the change");

  // The whole note into a rich-text box.
  await page.focus("#rich");
  await panel.click("#btn-insert-all");
  await panel.waitForSelector("#banner.ok:not([hidden])");
  check((await page.textContent("#rich")).includes("PLAN"), "whole note inserted into a rich-text box");

  // Into a text box inside an iframe.
  await page.frameLocator("#frame").locator("#inner").focus();
  await panel.click(".section:nth-child(4) button.primary");
  await panel.waitForSelector("#banner.ok:not([hidden])");
  const inner = await page.frameLocator("#frame").locator("#inner").inputValue();
  check(inner === "- Progress squats next visit.", "section inserted into a text box inside an iframe");

  // A page the extension may not touch: it copies instead and offers to ask for permission.
  const other = await context.newPage();
  await other.goto(`http://localhost:${EMR_PORT}/`); // same page, but a site not yet allowed
  await other.focus("#subjective");
  await other.bringToFront();
  await panel.evaluate(() => (document.getElementById("banner").hidden = true));
  await panel.click("#btn-insert-all");
  await panel.waitForSelector("#banner:not([hidden])");
  const msg = await panel.textContent("#banner");
  check(msg.includes("isn't allowed on this site yet"), "site not yet allowed: offers to allow it, and copies the note");
  check((await other.inputValue("#subjective")) === "", "nothing inserted without permission");
  if (shots) await panel.screenshot({ path: join(shots, "4-permission.png") });
  await other.close();

  // Recent sessions and sign-out.
  await panel.click("#recent-box summary");
  check((await panel.textContent("#recent")).includes("J.D. R knee"), "session listed under recent sessions");
  await panel.click("#btn-settings");
  await panel.click("#btn-signout");
  await panel.waitForSelector("#view-signin:not([hidden])");
  const after = await sw.evaluate(() => chrome.storage.session.get(null));
  check(Object.keys(after).length === 0, "sign-out clears the token and the note");
  const me = await fetch(`${SERVER}/api/me`, { headers: { authorization: `Bearer ${stored.token}` } });
  check(me.status === 401, "token revoked on the server");

  check(errors.length === 0, `no console errors${errors.length ? `: ${errors.join(" | ")}` : ""}`);
  console.log("extension e2e: ok");
} finally {
  await context?.close();
  py.kill();
  emr.close();
}
