// QuillBird side panel: sign in to the QuillBird app, record a session, write the note and
// insert it into the EMR. Audio goes straight from the microphone to the QuillBird app.
import { DEFAULT_SERVER, insertIntoTab, splitSections, titleCase } from "./shared.js";

const $ = (id) => document.getElementById(id);
const views = ["offline", "signin", "finish", "main", "settings"];

const state = {
  server: DEFAULT_SERVER,
  token: null,
  user: null,
  templates: [],
  current: null, // { visitId, label, template, transcript, note }
  recorder: null,
  chunks: [],
  stream: null,
  startedAt: 0,
  elapsed: 0,
  timer: null,
};

// ---------- Helpers ----------

function show(view) {
  for (const v of views) $(`view-${v}`).hidden = v !== view;
  $("top-actions").hidden = view === "offline" && !state.token;
}

let bannerTimer;
function banner(text, kind = "", action = null) {
  const el = $("banner");
  clearTimeout(bannerTimer);
  el.className = `banner ${kind}`;
  el.textContent = text;
  if (action) {
    const b = document.createElement("button");
    b.className = "primary";
    b.textContent = action.label;
    b.addEventListener("click", action.run);
    el.append(document.createElement("br"), b);
  }
  el.hidden = !text;
  if (text && kind === "ok") bannerTimer = setTimeout(() => (el.hidden = true), 3500);
}

function busy(text) {
  $("busy").hidden = !text;
  $("busy-text").textContent = text || "";
}

class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === "string" ? detail : detail?.message || `Error ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

async function api(path, { method = "GET", json, form } = {}) {
  const headers = {};
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  let body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  } else if (form) {
    body = form;
  }
  let res;
  try {
    res = await fetch(state.server + path, { method, headers, body, credentials: "omit", cache: "no-store" });
  } catch {
    throw new ApiError(0, "QuillBird isn't reachable.");
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new ApiError(res.status, data.detail);
    err.data = data;
    if (res.status === 401 && state.token && !path.startsWith("/api/auth/")) await signedOut("You were signed out. Sign in again.");
    throw err;
  }
  return data;
}

async function saveCurrent() {
  if (state.current) await chrome.storage.session.set({ current: state.current });
  else await chrome.storage.session.remove("current");
}

function openApp() {
  chrome.tabs.create({ url: state.server + "/" });
}

const fmtTime = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

// ---------- Start-up and sign-in ----------

async function boot() {
  const local = await chrome.storage.local.get(["server"]);
  state.server = (local.server || DEFAULT_SERVER).replace(/\/+$/, "");
  const sess = await chrome.storage.session.get(["token", "current"]);
  state.token = sess.token || null;
  state.current = sess.current || null;
  await connect();
}

async function connect() {
  banner("");
  $("offline-url").textContent = state.server;
  try {
    const status = await api("/api/auth/status");
    if (status.setup_required) {
      show("finish");
      $("finish-text").textContent = "QuillBird needs its administrator account first. Open QuillBird, enter the setup code shown in the QuillBird window, then come back.";
      return;
    }
  } catch (e) {
    show("offline");
    return;
  }
  if (!state.token) return show("signin");
  try {
    state.user = await api("/api/me");
    await enterMain();
  } catch (e) {
    if (e.status === 401) return show("signin");
    handleAccountError(e) || banner(e.message, "error");
  }
}

function handleAccountError(e) {
  const code = e.detail?.code;
  if (code === "password_change_required" || code === "2fa_required") {
    show("finish");
    $("finish-text").textContent = code === "2fa_required"
      ? "Your clinic requires two-factor sign-in. Open QuillBird, set it up under your account, then come back."
      : "Choose a new password in QuillBird first, then come back.";
    return true;
  }
  return false;
}

async function signedOut(message) {
  state.token = null;
  state.user = null;
  state.current = null;
  stopTracks();
  await chrome.storage.session.clear();
  $("signin-form").reset();
  $("totp-row").hidden = true;
  show("signin");
  if (message) banner(message);
}

$("signin-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const f = new FormData(ev.target);
  const btn = ev.target.querySelector("button[type=submit]");
  btn.disabled = true;
  banner("");
  try {
    const res = await api("/api/auth/login", {
      method: "POST",
      json: { username: f.get("username"), password: f.get("password"), totp: f.get("totp") || "", token: true },
    });
    state.token = res.token;
    state.user = res.user;
    await chrome.storage.session.set({ token: res.token });
    ev.target.reset();
    $("totp-row").hidden = true;
    await connect();
  } catch (e) {
    if (e.data?.totp_required) {
      $("totp-row").hidden = false;
      ev.target.totp.focus();
    }
    banner(e.status === 0 ? "QuillBird isn't reachable. Is the app open?" : e.message, "error");
  } finally {
    btn.disabled = false;
  }
});

// ---------- Main view ----------

async function enterMain() {
  $("who").textContent = state.user?.username || "";
  $("btn-signout").hidden = false;
  show("main");
  try {
    state.templates = await api("/api/templates");
  } catch (e) {
    if (handleAccountError(e)) return;
    throw e;
  }
  const { lastTemplate } = await chrome.storage.local.get("lastTemplate");
  fillTemplates(state.current?.template || lastTemplate);
  renderCurrent();
  loadRecent();
}

function fillTemplates(selected) {
  const sel = $("template");
  sel.textContent = "";
  const pt = (t) => t.id.startsWith("pt-") || t.id === "patient-summary";
  for (const [label, list] of [["Physical therapy", state.templates.filter(pt)], ["General medical", state.templates.filter((t) => !pt(t))]]) {
    if (!list.length) continue;
    const g = document.createElement("optgroup");
    g.label = label;
    for (const t of list) g.append(new Option(t.name, t.id));
    sel.append(g);
  }
  const ids = state.templates.map((t) => t.id);
  sel.value = ids.includes(selected) ? selected : ids.includes("pt-daily") ? "pt-daily" : ids[0] || "";
}

$("template").addEventListener("change", async () => {
  await chrome.storage.local.set({ lastTemplate: $("template").value });
  if (state.current?.visitId) {
    state.current.template = $("template").value;
    await saveCurrent();
    api(`/api/visits/${state.current.visitId}`, { method: "PATCH", json: { template: state.current.template } }).catch(() => {});
  }
});

$("label").addEventListener("change", async () => {
  if (!state.current?.visitId) return;
  state.current.label = $("label").value.trim();
  await saveCurrent();
  api(`/api/visits/${state.current.visitId}`, { method: "PATCH", json: { label: state.current.label } }).catch(() => {});
});

function renderCurrent() {
  const c = state.current;
  const recording = !!state.recorder;
  $("label").value = c?.label || "";
  $("label").disabled = recording;
  $("btn-record").hidden = recording;
  $("rec-live").hidden = !recording;
  $("record-text").textContent = c?.transcript ? "Record more" : "Start recording";
  $("transcript-box").hidden = !c?.transcript;
  if (c?.transcript && document.activeElement !== $("transcript")) $("transcript").value = c.transcript;
  $("generate-row").hidden = !c?.transcript || recording;
  $("btn-generate").textContent = c?.note ? "Rewrite note" : "Write note";
  $("note-block").hidden = !c?.note;
  if (c?.note) renderSections(c.note);
}

function renderSections(note) {
  const box = $("sections");
  box.textContent = "";
  for (const s of splitSections(note)) {
    if (!s.text) continue;
    const card = document.createElement("div");
    card.className = "section";
    const head = document.createElement("div");
    head.className = "section-head";
    const h = document.createElement("h3");
    h.textContent = s.title ? titleCase(s.title) : "Note";
    const copy = document.createElement("button");
    copy.textContent = "Copy";
    copy.addEventListener("click", () => copyText(s.text, copy));
    const ins = document.createElement("button");
    ins.className = "primary";
    ins.textContent = "Insert";
    ins.addEventListener("click", () => insert(s.text));
    head.append(h, copy, ins);
    const pre = document.createElement("pre");
    pre.textContent = s.text;
    card.append(head, pre);
    box.append(card);
  }
}

async function loadRecent() {
  const ul = $("recent");
  try {
    const list = (await api("/api/visits")).slice(0, 8);
    ul.textContent = "";
    if (!list.length) {
      ul.innerHTML = '<li class="empty">No sessions yet.</li>';
      return;
    }
    for (const v of list) {
      const li = document.createElement("li");
      const b = document.createElement("button");
      b.className = "ghost";
      const name = document.createElement("span");
      name.textContent = v.label || "Untitled session";
      const when = document.createElement("span");
      when.className = "when";
      const d = new Date(v.created_at);
      when.textContent = d.toDateString() === new Date().toDateString()
        ? d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })
        : d.toLocaleDateString([], { month: "short", day: "numeric" });
      b.append(name, when);
      b.addEventListener("click", () => openVisit(v.id));
      li.append(b);
      ul.append(li);
    }
  } catch {
    ul.innerHTML = '<li class="empty">Couldn’t load sessions.</li>';
  }
}

async function openVisit(id) {
  if (state.recorder) return banner("Finish the recording first.", "error");
  try {
    const v = await api(`/api/visits/${id}`);
    state.current = { visitId: v.id, label: v.label, template: v.template, transcript: v.transcript, note: v.note };
    await saveCurrent();
    fillTemplates(v.template);
    renderCurrent();
    $("recent-box").open = false;
    window.scrollTo({ top: 0 });
  } catch (e) {
    banner(e.message, "error");
  }
}

$("btn-new").addEventListener("click", async () => {
  state.current = null;
  await saveCurrent();
  renderCurrent();
  loadRecent();
  $("label").focus();
});

// ---------- Recording ----------

async function getMic() {
  try {
    return await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
  } catch (e) {
    const perm = await navigator.permissions.query({ name: "microphone" }).catch(() => null);
    if (perm?.state === "denied") {
      banner("QuillBird isn't allowed to use the microphone. Allow it in Chrome's site settings for the extension, then try again.", "error", {
        label: "Open settings",
        run: () => chrome.tabs.create({ url: `chrome://settings/content/siteDetails?site=${encodeURIComponent(location.origin)}` }),
      });
    } else {
      // Side panels can't always show Chrome's permission prompt: ask once in a tab instead.
      chrome.tabs.create({ url: chrome.runtime.getURL("mic.html") });
      banner("Allow the microphone in the tab that just opened, then press Start recording again.");
    }
    return null;
  }
}

$("btn-record").addEventListener("click", async () => {
  banner("");
  const stream = await getMic();
  if (!stream) return;
  try {
    if (!state.current?.visitId) {
      const v = await api("/api/visits", { method: "POST", json: { label: $("label").value.trim(), template: $("template").value } });
      state.current = { visitId: v.id, label: v.label, template: v.template, transcript: "", note: "" };
      await saveCurrent();
    }
  } catch (e) {
    stream.getTracks().forEach((t) => t.stop());
    return handleAccountError(e) || banner(e.message, "error");
  }
  const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find((m) => MediaRecorder.isTypeSupported(m)) || "";
  state.stream = stream;
  state.chunks = [];
  state.recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
  state.recorder.ondataavailable = (e) => e.data.size && state.chunks.push(e.data);
  state.recorder.onstop = uploadRecording;
  state.recorder.start(1000);
  state.elapsed = 0;
  state.startedAt = Date.now();
  $("recorder").classList.remove("paused");
  $("btn-pause").textContent = "Pause";
  state.timer = setInterval(tick, 250);
  tick();
  renderCurrent();
});

function tick() {
  const running = state.recorder?.state === "recording";
  const secs = state.elapsed + (running ? (Date.now() - state.startedAt) / 1000 : 0);
  $("timer").textContent = fmtTime(secs);
}

$("btn-pause").addEventListener("click", () => {
  const r = state.recorder;
  if (!r) return;
  if (r.state === "recording") {
    r.pause();
    state.elapsed += (Date.now() - state.startedAt) / 1000;
    $("btn-pause").textContent = "Resume";
    $("recorder").classList.add("paused");
  } else if (r.state === "paused") {
    r.resume();
    state.startedAt = Date.now();
    $("btn-pause").textContent = "Pause";
    $("recorder").classList.remove("paused");
  }
});

$("btn-stop").addEventListener("click", () => state.recorder?.stop());

function stopTracks() {
  clearInterval(state.timer);
  state.stream?.getTracks().forEach((t) => t.stop());
  state.stream = null;
}

async function uploadRecording() {
  const type = state.recorder.mimeType || "audio/webm";
  const blob = new Blob(state.chunks, { type });
  state.chunks = [];
  state.recorder = null;
  stopTracks();
  renderCurrent();
  if (!blob.size) return banner("Nothing was recorded. Check the microphone and try again.", "error");
  const form = new FormData();
  form.append("audio", blob, type.includes("mp4") ? "session.m4a" : "session.webm");
  busy("Transcribing on this computer…");
  try {
    const v = await api(`/api/visits/${state.current.visitId}/transcribe`, { method: "POST", form });
    state.current.transcript = v.transcript;
    await saveCurrent();
    renderCurrent();
    busy("");
    await generate();
  } catch (e) {
    busy("");
    banner(`Transcription failed: ${e.message}`, "error");
  }
}

// ---------- Transcript and note ----------

$("btn-save-transcript").addEventListener("click", async () => {
  try {
    const v = await api(`/api/visits/${state.current.visitId}`, { method: "PATCH", json: { transcript: $("transcript").value } });
    state.current.transcript = v.transcript;
    await saveCurrent();
    renderCurrent();
    banner("Transcript saved.", "ok");
  } catch (e) {
    banner(e.message, "error");
  }
});

$("btn-generate").addEventListener("click", generate);

async function generate() {
  if (!state.current?.transcript) return;
  busy("Writing the note…");
  $("btn-generate").disabled = true;
  try {
    const v = await api(`/api/visits/${state.current.visitId}/generate`, { method: "POST", json: { template: $("template").value } });
    state.current.note = v.note;
    state.current.template = v.template;
    await saveCurrent();
    renderCurrent();
    loadRecent();
  } catch (e) {
    banner(e.message, "error");
  } finally {
    busy("");
    $("btn-generate").disabled = false;
  }
}

$("btn-edit").addEventListener("click", () => {
  $("note-edit").value = state.current.note;
  $("sections").hidden = true;
  $("edit-block").hidden = false;
  $("note-edit").focus();
});
$("btn-cancel-edit").addEventListener("click", () => {
  $("sections").hidden = false;
  $("edit-block").hidden = true;
});
$("btn-save-note").addEventListener("click", async () => {
  try {
    const v = await api(`/api/visits/${state.current.visitId}`, { method: "PATCH", json: { note: $("note-edit").value } });
    state.current.note = v.note;
    await saveCurrent();
    $("sections").hidden = false;
    $("edit-block").hidden = true;
    renderCurrent();
    banner("Note saved.", "ok");
  } catch (e) {
    banner(e.message, "error");
  }
});

async function copyText(text, btn) {
  try {
    await navigator.clipboard.writeText(text);
    if (btn) {
      const old = btn.textContent;
      btn.textContent = "Copied";
      setTimeout(() => (btn.textContent = old), 1500);
    }
    return true;
  } catch {
    return false;
  }
}

$("btn-copy-all").addEventListener("click", (e) => copyText(state.current.note, e.currentTarget));
$("btn-insert-all").addEventListener("click", () => insert(state.current.note));

// Put text into the text box the user last clicked in the EMR tab.
async function insert(text) {
  banner("");
  const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  if (!tab?.id || !/^https?:/.test(tab.url || tab.pendingUrl || "https:")) {
    await copyText(text);
    return banner("Open your EMR in this tab, click the text box, then press Insert. (Copied to the clipboard too.)");
  }
  try {
    if (await insertIntoTab(tab.id, text)) return banner("Inserted. Review it in your EMR.", "ok");
    await copyText(text);
    banner("Click the text box in your EMR first, then press Insert again. (Copied to the clipboard too, so you can also paste it.)");
  } catch {
    // No permission to run on this site yet. Chrome only tells the extension the tab's address
    // once it has some permission there, so the address may be unknown.
    await copyText(text);
    let origin = null;
    try {
      origin = tab.url ? new URL(tab.url).origin : null;
    } catch {}
    if (!origin) {
      return banner("QuillBird isn't allowed on this site yet. Right-click the text box and choose QuillBird \u2192 Insert, or add your EMR in Settings so this button works. (The note is also copied: you can paste it with Ctrl+V.)", "", {
        label: "Add your EMR",
        run: openSettings,
      });
    }
    const host = new URL(origin).host;
    banner(`QuillBird needs your OK to insert notes on ${host}. (The note is also copied: you can paste it with Ctrl+V.)`, "", {
      label: `Allow on ${host}`,
      run: async () => {
        if (await allowSite(origin)) insert(text);
        else banner("Not allowed. You can still paste the copied note with Ctrl+V.");
      },
    });
  }
}

const BUILT_IN = [`${DEFAULT_SERVER}/*`, "http://localhost:47321/*"];

async function allowSite(origin) {
  return chrome.permissions.request({ origins: [`${origin}/*`] }).catch(() => false);
}

async function renderSites() {
  const { origins = [] } = await chrome.permissions.getAll();
  const ul = $("sites");
  ul.textContent = "";
  const sites = origins.filter((o) => !BUILT_IN.includes(o) && o !== `${state.server}/*`);
  for (const o of sites) {
    const li = document.createElement("li");
    const name = document.createElement("span");
    name.textContent = o.replace(/\/\*$/, "");
    const rm = document.createElement("button");
    rm.className = "ghost";
    rm.textContent = "Remove";
    rm.addEventListener("click", async () => {
      await chrome.permissions.remove({ origins: [o] });
      renderSites();
    });
    li.append(name, rm);
    ul.append(li);
  }
  if (!sites.length) ul.innerHTML = '<li class="empty">None yet.</li>';
}

$("emr-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  let url;
  try {
    const raw = $("emr").value.trim();
    url = new URL(/^https?:\/\//.test(raw) ? raw : `https://${raw}`);
  } catch {
    return banner("Enter your EMR's web address, like app.webpt.com", "error");
  }
  if (await allowSite(url.origin)) {
    $("emr").value = "";
    banner(`QuillBird can now insert notes on ${url.host}.`, "ok");
    renderSites();
  }
});

// ---------- Settings ----------

function openSettings() {
  $("server").value = state.server;
  renderSites();
  show("settings");
}
$("btn-settings").addEventListener("click", openSettings);
document.querySelectorAll("[data-open-settings]").forEach((b) => b.addEventListener("click", openSettings));
$("btn-settings-back").addEventListener("click", connect);
$("btn-shortcuts").addEventListener("click", () => chrome.tabs.create({ url: "chrome://extensions/shortcuts" }));

$("settings-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  let url;
  try {
    url = new URL($("server").value.trim());
    if (!/^https?:$/.test(url.protocol)) throw new Error();
  } catch {
    return banner("Enter a web address, like http://127.0.0.1:47321", "error");
  }
  const local = ["127.0.0.1", "localhost"].includes(url.hostname);
  if (url.protocol === "http:" && !local) {
    return banner("Use https:// for a QuillBird server on another computer, so patient data is encrypted on the network.", "error");
  }
  if (url.origin !== DEFAULT_SERVER && url.origin !== "http://localhost:47321") {
    const ok = await chrome.permissions.request({ origins: [`${url.origin}/*`] }).catch(() => false);
    if (!ok) return banner("QuillBird needs permission to talk to that address.", "error");
  }
  if (url.origin !== state.server) {
    await signedOut();
    state.server = url.origin;
    await chrome.storage.local.set({ server: url.origin });
  }
  banner("Saved.", "ok");
  connect();
});

$("btn-signout").addEventListener("click", async () => {
  if (state.recorder) return banner("Finish the recording first.", "error");
  try {
    await api("/api/auth/logout", { method: "POST" });
  } catch {}
  $("btn-signout").hidden = true;
  await signedOut("Signed out.");
});

// ---------- Misc ----------

$("btn-retry").addEventListener("click", connect);
$("btn-open-app").addEventListener("click", openApp);
$("btn-finish-open").addEventListener("click", openApp);
$("btn-finish-retry").addEventListener("click", connect);

window.addEventListener("beforeunload", (e) => {
  if (state.recorder) e.preventDefault();
});

boot();
