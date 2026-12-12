// QuillBird UI: dependency-free on purpose. Keep it small and readable.
"use strict";
{
  const $ = (id) => document.getElementById(id);
  const state = {
    me: null, config: null, visit: null, visits: [], sections: [],
    recorder: null, chunks: [], seconds: 0, timer: null, saveTimer: null,
    audioCtx: null, analyser: null, raf: 0, levels: [],
    lastActivity: Date.now(), idleMinutes: 15,
  };
  const PW_HINT = "At least 12 characters. A few unrelated words work well.";

  // ---------- Helpers ----------
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const words = (s) => (s.trim() ? s.trim().split(/\s+/).length : 0);
  const fmtTime = (iso) => new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  const fmtDay = (iso) => new Date(iso).toLocaleDateString([], { month: "short", day: "numeric" });
  const fmtStamp = (iso) => (iso ? new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "Never");
  const fmtShort = (iso) => (iso ? new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "Never");
  const isTyping = (e) =>
    /^(TEXTAREA|SELECT)$/.test(e.target.tagName) ||
    (e.target.tagName === "INPUT" && !["checkbox", "file", "button"].includes(e.target.type));
  const isAdmin = () => state.me?.role === "admin";

  function toast(msg, isError = false) {
    const el = $("toast");
    el.textContent = msg;
    el.className = "toast" + (isError ? " error" : "");
    el.hidden = false;
    clearTimeout(toast.t);
    toast.t = setTimeout(() => (el.hidden = true), isError ? 6500 : 2400);
  }

  function dayGroup(iso) {
    const d = new Date(iso), now = new Date();
    const start = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
    const diff = Math.round((start(now) - start(d)) / 864e5);
    return diff === 0 ? "Today" : diff === 1 ? "Yesterday" : diff < 7 ? "This week" : "Earlier";
  }

  // ---------- API ----------
  const errorText = (body, res) => {
    const d = body?.detail;
    if (typeof d === "string") return d;
    if (d?.message) return d.message;
    if (Array.isArray(d)) return d.map((x) => x.msg).join("; ");
    return `${res.status} ${res.statusText}`;
  };

  // Low-level call: never redirects, returns { ok, status, body }.
  async function call(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.json !== undefined) {
      headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.json);
    }
    const res = await fetch(path, { ...opts, headers, credentials: "same-origin" });
    let body = null;
    if (res.status !== 204) { try { body = await res.json(); } catch { body = null; } }
    return { ok: res.ok, status: res.status, body, error: res.ok ? "" : errorText(body, res) };
  }

  // App call: sends you back to sign-in when the session ends.
  async function api(path, opts = {}) {
    const r = await call(path, opts);
    if (r.status === 401) {
      signedOut("Your session ended. Please sign in again.");
      throw new Error("Signed out");
    }
    const code = r.body?.detail?.code;
    if (r.status === 403 && code === "password_change_required") { showAuth("password"); throw new Error(r.error); }
    if (r.status === 403 && code === "2fa_required") { showAuth("enroll"); throw new Error(r.error); }
    if (!r.ok) throw new Error(r.error);
    return r.body;
  }

  // Sign-out always reloads the page so no patient data stays in memory or on screen.
  function signedOut(message) {
    if (message) sessionStorage.setItem("qb-message", message);
    location.reload();
  }
  async function signOut(message) {
    await call("/api/auth/logout", { method: "POST" }).catch(() => {});
    signedOut(message);
  }

  // ---------- Sign-in screens ----------
  const logo = `<svg class="logo" aria-hidden="true"><use href="#logo"/></svg>`;
  const field = (label, name, type = "text", extra = "") =>
    `<label>${label}<input name="${name}" type="${type}" ${extra} required></label>`;

  async function showAuth(mode, message = "") {
    $("app").hidden = true;
    $("auth").hidden = false;
    $("settings").close?.();
    const form = $("auth-form");
    const notice = message ? `<p class="notice">${esc(message)}</p>` : "";
    const views = {
      setup: `${logo}<h1>Welcome to QuillBird</h1>
        <p class="lead">Create the first administrator account.</p>${notice}
        ${field("Setup code", "setup_code", "text", 'autocomplete="off" placeholder="XXXX-XXXX-XXXX" spellcheck="false"')}
        <p class="muted small">It's shown in the QuillBird window (desktop app) or printed in the server log.</p>
        ${field("Username", "username", "text", 'autocomplete="username" autocapitalize="none" spellcheck="false"')}
        ${field("Password", "password", "password", 'autocomplete="new-password"')}
        ${field("Confirm password", "password2", "password", 'autocomplete="new-password"')}
        <p class="muted small">${PW_HINT}</p>
        <p class="form-error" role="alert"></p><button class="btn primary">Create account</button>`,
      login: `${logo}<h1>Sign in</h1>${notice}
        ${field("Username", "username", "text", 'autocomplete="username" autocapitalize="none" spellcheck="false" autofocus')}
        ${field("Password", "password", "password", 'autocomplete="current-password"')}
        <label id="totp-field" hidden>Authentication code<input name="totp" class="code-input" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="[0-9]*"></label>
        <p class="form-error" role="alert"></p><button class="btn primary">Sign in</button>`,
      password: `${logo}<h1>Choose a new password</h1>
        <p class="lead">Replace the temporary password before you continue.</p>${notice}
        ${field("Current password", "current", "password", 'autocomplete="current-password"')}
        ${field("New password", "new", "password", 'autocomplete="new-password"')}
        ${field("Confirm new password", "new2", "password", 'autocomplete="new-password"')}
        <p class="muted small">${PW_HINT}</p>
        <p class="form-error" role="alert"></p><button class="btn primary">Save password</button>
        <button class="btn ghost" type="button" data-signout>Sign out</button>`,
      enroll: `${logo}<h1>Set up two-factor authentication</h1>
        <p class="lead">This server requires a code from an authenticator app, such as 1Password, Google Authenticator or Microsoft Authenticator.</p>${notice}
        <div class="qr" id="enroll-qr"></div><p class="secret" id="enroll-secret"></p>
        <label>6-digit code<input name="code" class="code-input" inputmode="numeric" autocomplete="one-time-code" maxlength="6" required></label>
        <p class="form-error" role="alert"></p><button class="btn primary">Verify and continue</button>
        <button class="btn ghost" type="button" data-signout>Sign out</button>`,
    };
    form.innerHTML = views[mode];
    form.dataset.mode = mode;
    form.querySelector("[data-signout]")?.addEventListener("click", () => signOut());
    if (mode === "enroll") {
      const r = await call("/api/me/2fa/setup", { method: "POST" });
      if (r.ok) {
        form.dataset.secret = r.body.secret;
        $("enroll-qr").innerHTML = r.body.qr_svg; // generated by our server
        $("enroll-secret").textContent = r.body.secret.replace(/(.{4})/g, "$1 ").trim();
      }
    }
    form.querySelector("input:not([hidden])")?.focus();
  }

  async function submitAuth(e) {
    e.preventDefault();
    const form = $("auth-form"), mode = form.dataset.mode;
    const f = Object.fromEntries(new FormData(form));
    const err = form.querySelector(".form-error");
    const btn = form.querySelector(".btn.primary");
    err.textContent = "";
    const fail = (msg) => { err.textContent = msg; btn.disabled = false; };
    btn.disabled = true;
    let r;
    if (mode === "setup") {
      if (f.password !== f.password2) return fail("The passwords don't match.");
      r = await call("/api/auth/setup", { method: "POST", json: { setup_code: f.setup_code, username: f.username.trim(), password: f.password } });
    } else if (mode === "login") {
      r = await call("/api/auth/login", { method: "POST", json: { username: f.username.trim(), password: f.password, totp: f.totp || "" } });
      if (!r.ok && r.body?.totp_required) {
        const tf = $("totp-field");
        const first = tf.hidden;
        tf.hidden = false;
        tf.querySelector("input").focus();
        return fail(first ? "" : r.error);
      }
    } else if (mode === "password") {
      if (f.new !== f.new2) return fail("The new passwords don't match.");
      r = await call("/api/me/password", { method: "POST", json: { current_password: f.current, new_password: f.new } });
    } else if (mode === "enroll") {
      r = await call("/api/me/2fa/enable", { method: "POST", json: { secret: form.dataset.secret, code: f.code.trim() } });
    }
    if (!r.ok) return fail(r.error);
    location.reload();
  }

  // ---------- Idle sign-out ----------
  function startIdleWatch() {
    const bump = () => (state.lastActivity = Date.now());
    for (const ev of ["pointerdown", "keydown", "wheel", "touchstart"]) addEventListener(ev, bump, { passive: true });
    setInterval(() => {
      if (isRecording()) { state.lastActivity = Date.now(); return; }
      if (Date.now() - state.lastActivity > state.idleMinutes * 60_000) {
        flushSave().finally(() => signOut(`You were signed out after ${state.idleMinutes} minutes of inactivity.`));
      }
    }, 15_000);
    // Keep the session alive while a recording is running (no clicks needed for a long visit).
    setInterval(() => { if (isRecording()) call("/api/me"); }, 4 * 60_000);
  }

  // ---------- Sidebar ----------
  async function refreshList() {
    state.visits = await api("/api/visits");
    renderList();
  }

  function renderList() {
    const q = $("search").value.trim().toLowerCase();
    const list = state.visits.filter((v) => !q || (v.label || "untitled visit").toLowerCase().includes(q));
    if (!list.length) {
      $("visit-list").innerHTML = `<div class="no-visits">${q ? "No matches" : "No visits yet"}</div>`;
      return;
    }
    let html = "", group = "";
    for (const v of list) {
      const g = dayGroup(v.created_at);
      if (g !== group) { html += `<div class="group">${g}</div>`; group = g; }
      const when = g === "Today" || g === "Yesterday" ? fmtTime(v.created_at) : fmtDay(v.created_at);
      html += `<button class="visit${state.visit?.id === v.id ? " active" : ""}" data-id="${esc(v.id)}">
        <span class="t">${esc(v.label || "Untitled visit")}</span>
        <span class="d"><span class="dot${v.has_note ? " done" : ""}"></span>${esc(when)} · ${esc(v.template.toUpperCase())}</span>
      </button>`;
    }
    $("visit-list").innerHTML = html;
  }

  // ---------- Visit ----------
  async function openVisit(id) {
    if (isRecording()) return toast("Stop the recording before switching visits.", true);
    await flushSave();
    state.visit = await api(`/api/visits/${id}`);
    $("empty").hidden = true;
    $("editor").hidden = false;
    $("label").value = state.visit.label;
    $("template").value = state.visit.template;
    $("transcript").value = state.visit.transcript;
    $("note").value = state.visit.note;
    $("consent").checked = false;
    $("saved").textContent = ""; $("saved").className = "saved";
    updateCaptureUI();
    updateMeta();
    renderList();
    $("side").classList.remove("open");
    drawWave();
  }

  async function newVisit() {
    if (isRecording()) return toast("Stop the recording first.", true);
    const saved = localStorage.getItem("quillbird-template");
    const template = state.templates?.some((t) => t.id === saved) ? saved : "pt-daily";
    const v = await api("/api/visits", { method: "POST", json: { template } });
    await refreshList();
    await openVisit(v.id);
    $("label").focus();
  }

  function scheduleSave() {
    $("saved").textContent = "Saving…"; $("saved").className = "saved";
    clearTimeout(state.saveTimer);
    state.saveTimer = setTimeout(flushSave, 600);
    updateMeta();
  }

  async function flushSave() {
    clearTimeout(state.saveTimer);
    const v = state.visit;
    if (!v) return;
    const body = { label: $("label").value, transcript: $("transcript").value, note: $("note").value, template: $("template").value };
    if (Object.keys(body).every((k) => body[k] === v[k])) {
      if ($("saved").textContent === "Saving…") { $("saved").textContent = "Saved"; $("saved").className = "saved ok"; }
      return;
    }
    try {
      state.visit = await api(`/api/visits/${v.id}`, { method: "PATCH", json: body });
      $("saved").textContent = "Saved"; $("saved").className = "saved ok";
      const row = state.visits.find((x) => x.id === v.id);
      if (row) { row.label = body.label; row.template = body.template; row.has_note = !!body.note.trim(); renderList(); }
    } catch (e) {
      $("saved").textContent = "Not saved";
      toast(`Save failed: ${e.message}`, true);
    }
  }

  function updateMeta() {
    const t = $("transcript").value, n = $("note").value;
    $("t-meta").textContent = t.trim() ? `${words(t).toLocaleString()} words` : "";
    $("n-meta").textContent = n.trim() ? `${words(n).toLocaleString()} words` : "";
    $("copy").disabled = !n.trim();
    $("gen-label").textContent = n.trim() ? "Regenerate" : "Generate";
    renderSections(n);
  }

  // Note headings are UPPERCASE lines (the prompt asks for that). Each becomes a copy chip.
  function parseSections(note) {
    const out = [];
    let cur = null;
    for (const line of note.split("\n")) {
      const h = line.trim().replace(/:$/, "");
      if (/^[A-Z][A-Z0-9 &/(),'-]{2,60}$/.test(h) && !/^[-•*]/.test(line.trim())) {
        cur = { title: h, body: [] };
        out.push(cur);
      } else if (cur) cur.body.push(line);
    }
    return out.map((s) => ({ title: s.title, text: `${s.title}\n${s.body.join("\n").trim()}` }));
  }
  const niceTitle = (t) => t.charAt(0) + t.slice(1).toLowerCase();

  function renderSections(note) {
    const secs = parseSections(note);
    state.sections = secs;
    $("sections").innerHTML = secs.length > 1
      ? secs.map((s, i) => `<button class="sec" data-i="${i}" title="Copy this section">${esc(niceTitle(s.title))}</button>`).join("")
      : "";
  }

  async function copyText(text, what) {
    try { await navigator.clipboard.writeText(text); toast(`${what} copied`); }
    catch { toast("Copy failed. Select the text and copy it manually.", true); }
  }

  // ---------- Recording ----------
  const isRecording = () => state.recorder && state.recorder.state !== "inactive";

  function updateCaptureUI() {
    const rec = isRecording();
    const paused = state.recorder?.state === "paused";
    $("record").disabled = !rec && !$("consent").checked;
    $("record").classList.toggle("on", rec);
    $("record").setAttribute("aria-label", rec ? "Stop recording" : "Start recording");
    $("capture").classList.toggle("recording", rec && !paused);
    $("pause").hidden = !rec;
    $("pause").textContent = paused ? "Resume" : "Pause";
    $("cap-state").textContent = rec
      ? (paused ? "Paused" : "Recording")
      : $("consent").checked ? "Ready. Press R to record." : "Confirm consent to record";
    if (!rec) $("timer").textContent = "00:00";
  }

  async function startRecording() {
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch {
      return toast("Microphone access was denied. Allow it in your browser settings.", true);
    }
    const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find((m) => window.MediaRecorder?.isTypeSupported(m)) || "";
    state.recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    state.chunks = [];
    state.recorder.ondataavailable = (e) => e.data.size && state.chunks.push(e.data);
    state.recorder.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      const type = state.recorder.mimeType || "audio/webm";
      const blob = new Blob(state.chunks, { type });
      state.recorder = null;
      state.chunks = [];
      stopMeter();
      updateCaptureUI();
      await uploadAudio(blob, `recording.${type.includes("mp4") ? "m4a" : "webm"}`);
    };
    state.recorder.onpause = state.recorder.onresume = updateCaptureUI;
    state.recorder.start(1000);
    startMeter(stream);
    state.seconds = 0;
    clearInterval(state.timer);
    state.timer = setInterval(() => {
      if (state.recorder?.state !== "recording") return;
      state.seconds++;
      const m = Math.floor(state.seconds / 60), s = state.seconds % 60;
      $("timer").textContent = `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    }, 1000);
    updateCaptureUI();
  }

  function stopRecording() {
    clearInterval(state.timer);
    state.recorder?.stop();
  }

  // Live level meter: a scrolling bar waveform drawn on <canvas>.
  function startMeter(stream) {
    try {
      state.audioCtx = new AudioContext();
      const src = state.audioCtx.createMediaStreamSource(stream);
      state.analyser = state.audioCtx.createAnalyser();
      state.analyser.fftSize = 1024;
      src.connect(state.analyser);
    } catch { return; }
    const buf = new Uint8Array(state.analyser.fftSize);
    let last = 0;
    const tick = (t) => {
      state.raf = requestAnimationFrame(tick);
      if (t - last < 60) return;
      last = t;
      if (state.recorder?.state === "recording") {
        state.analyser.getByteTimeDomainData(buf);
        let sum = 0;
        for (const v of buf) sum += ((v - 128) / 128) ** 2;
        state.levels.push(Math.min(1, Math.sqrt(sum / buf.length) * 4));
      }
      drawWave();
    };
    state.raf = requestAnimationFrame(tick);
  }

  function stopMeter() {
    cancelAnimationFrame(state.raf);
    state.audioCtx?.close();
    state.audioCtx = null;
    state.levels = [];
    drawWave();
  }

  function drawWave() {
    const c = $("wave"), dpr = devicePixelRatio || 1;
    const w = c.clientWidth, h = c.clientHeight;
    if (!w) return;
    if (c.width !== w * dpr) { c.width = w * dpr; c.height = h * dpr; }
    const ctx = c.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const styles = getComputedStyle(c);
    const gap = 5, n = Math.floor(w / gap);
    const levels = state.levels.slice(-n);
    // .wave sets color: var(--brand) and border-color: var(--line), so these come back resolved.
    ctx.fillStyle = isRecording() ? styles.color : styles.borderTopColor;
    for (let i = 0; i < n; i++) {
      const lv = levels[i - (n - levels.length)] ?? 0;
      const bh = Math.max(2, lv * (h - 4));
      ctx.beginPath();
      ctx.roundRect(i * gap, (h - bh) / 2, 2.5, bh, 1.25);
      ctx.fill();
    }
  }

  async function uploadAudio(blob, filename) {
    if (!state.visit) return;
    const fd = new FormData();
    fd.append("audio", blob, filename);
    $("transcribing").hidden = false;
    $("cap-state").textContent = "Transcribing…";
    try {
      await flushSave();
      state.visit = await api(`/api/visits/${state.visit.id}/transcribe`, { method: "POST", body: fd });
      $("transcript").value = state.visit.transcript;
      updateMeta();
      toast("Transcript ready");
    } catch (e) {
      toast(`Transcription failed: ${e.message}`, true);
    } finally {
      $("transcribing").hidden = true;
      updateCaptureUI();
    }
  }

  // ---------- Note ----------
  async function generateNote() {
    if (!state.visit) return;
    await flushSave();
    if (!$("transcript").value.trim()) return toast("Add a transcript first.", true);
    if ($("note").value.trim() && !confirm("Replace the current note with a new draft?")) return;
    $("generate").disabled = true;
    $("generating").hidden = false;
    try {
      state.visit = await api(`/api/visits/${state.visit.id}/generate`, {
        method: "POST", json: { template: $("template").value, instructions: $("instructions").value },
      });
      $("note").value = state.visit.note;
      updateMeta();
      const row = state.visits.find((x) => x.id === state.visit.id);
      if (row) { row.has_note = true; renderList(); }
      toast("Draft ready. Please review it.");
    } catch (e) {
      toast(`Generation failed: ${e.message}`, true);
    } finally {
      $("generating").hidden = true;
      $("generate").disabled = false;
    }
  }

  // ---------- Settings ----------
  function openSettings(tab = "account") {
    for (const el of document.querySelectorAll(".admin-only")) el.hidden = !isAdmin();
    renderAccount();
    syncPicker();
    selectTab(tab);
    $("settings").showModal();
    $("side").classList.remove("open");
  }

  function selectTab(name) {
    for (const b of document.querySelectorAll(".tabs [role=tab]")) b.setAttribute("aria-selected", String(b.dataset.tab === name));
    for (const p of document.querySelectorAll(".tab")) p.hidden = p.id !== `tab-${name}`;
    if (name === "users") loadUsers();
    if (name === "audit") loadAudit();
    if (name === "ai") loadAI();
  }

  // AI providers (administrators only)
  function setProvider(p) {
    const form = $("ai-form");
    form.dataset.provider = p;
    for (const b of $("ai-provider").querySelectorAll("[data-p]")) b.setAttribute("aria-checked", String(b.dataset.p === p));
    $("ai-anthropic").hidden = p !== "anthropic";
    $("ai-ollama").hidden = p !== "ollama";
  }

  function renderAI(cfg) {
    const form = $("ai-form");
    setProvider(cfg.llm_provider);
    form.anthropic_api_key.value = "";
    form.anthropic_api_key.placeholder = cfg.anthropic_key_set ? `Saved key ${cfg.anthropic_key_hint}`.trim() : "sk-ant-…";
    $("ai-key-status").innerHTML = cfg.anthropic_key_set
      ? `A key is saved (encrypted). Leave the box empty to keep it, or <button type="button" class="link" id="ai-key-remove">remove it</button>.`
      : "Create a key at console.anthropic.com. It's stored encrypted on this computer.";
    $("ai-key-remove")?.addEventListener("click", () => saveAI(null, true));
    form.anthropic_model.value = cfg.anthropic_model;
    form.ollama_base_url.value = cfg.ollama_base_url;
    form.ollama_model.value = cfg.ollama_model;
    $("ai-stt").textContent = cfg.transcriber === "whisper-local"
      ? `Whisper (${cfg.whisper_model}) on this computer. Audio never leaves it and is deleted after transcription.`
      : `Using ${cfg.transcriber}.`;
  }

  async function loadAI() {
    const r = await call("/api/admin/ai");
    if (!r.ok) return toast(r.error, true);
    renderAI(r.body);
  }

  async function saveAI(e, removeKey = false) {
    e?.preventDefault();
    const form = $("ai-form"), msg = form.querySelector(".form-msg");
    msg.className = "form-msg"; msg.textContent = "";
    const json = {
      llm_provider: form.dataset.provider,
      anthropic_model: form.anthropic_model.value,
      ollama_base_url: form.ollama_base_url.value,
      ollama_model: form.ollama_model.value,
    };
    if (removeKey) json.anthropic_api_key = "";
    else if (form.anthropic_api_key.value.trim()) json.anthropic_api_key = form.anthropic_api_key.value.trim();
    const r = await call("/api/admin/ai", { method: "PUT", json });
    if (!r.ok) { msg.className = "form-msg err"; msg.textContent = r.error; return false; }
    renderAI(r.body);
    state.config.llm = r.body.llm_provider;
    msg.textContent = removeKey ? "Key removed." : "Saved.";
    return true;
  }

  async function testAI() {
    const form = $("ai-form"), msg = form.querySelector(".form-msg");
    if (!(await saveAI())) return;
    msg.className = "form-msg"; msg.textContent = "Testing…";
    const r = await call("/api/admin/ai/test", { method: "POST" });
    msg.className = r.ok ? "form-msg" : "form-msg err";
    msg.textContent = r.ok ? r.body.message : r.error;
  }

  function renderAccount() {
    const me = state.me, cfg = state.config;
    $("acct-name").textContent = me.username;
    $("acct-role").textContent = (me.role === "admin" ? "Administrator" : "Clinician") + ` · Last sign-in ${fmtStamp(me.last_login_at)}`;
    $("about").innerHTML = `QuillBird v${esc(cfg.version)} · Speech: ${esc(cfg.transcriber)} · Notes: ${esc(cfg.llm)} · Signs out after ${esc(cfg.session_idle_minutes)} min idle · <a href="https://quillbird.github.io" target="_blank" rel="noopener">Website</a>`;
    renderTfa();
  }

  function renderTfa() {
    const el = $("tfa");
    if (state.me.totp_enabled) {
      const locked = state.config.require_2fa;
      el.innerHTML = `<div class="row-between"><span><span class="tag blue">On</span>&nbsp; Sign-in asks for a code from your authenticator app.</span>
        ${locked ? `<span class="muted small">Required on this server</span>` : `<button class="btn ghost small danger" id="tfa-off">Turn off</button>`}</div>
        <form id="tfa-off-form" class="stack" hidden novalidate>
          <input type="password" name="password" placeholder="Confirm with your password" autocomplete="current-password" aria-label="Password" required>
          <div class="row-end"><span class="form-msg err" role="alert"></span><button class="btn danger">Turn off two-factor</button></div>
        </form>`;
      $("tfa-off")?.addEventListener("click", () => { $("tfa-off-form").hidden = false; $("tfa-off-form").password.focus(); });
      $("tfa-off-form").onsubmit = async (e) => {
        e.preventDefault();
        const r = await call("/api/me/2fa/disable", { method: "POST", json: { password: e.target.password.value } });
        if (!r.ok) { e.target.querySelector(".form-msg").textContent = r.error; return; }
        state.me.totp_enabled = false; renderTfa(); toast("Two-factor authentication is off");
      };
    } else {
      el.innerHTML = `<div class="row-between"><span><span class="tag">Off</span>&nbsp; Add a one-time code from your phone to every sign-in.</span>
        <button class="btn small" id="tfa-on">Turn on</button></div>
        <form id="tfa-on-form" class="stack" hidden novalidate>
          <p class="muted small">Scan this with an authenticator app, then enter the 6-digit code it shows.</p>
          <div class="qr" id="tfa-qr"></div><p class="secret" id="tfa-secret"></p>
          <input name="code" class="code-input" inputmode="numeric" maxlength="6" autocomplete="one-time-code" aria-label="6-digit code" required>
          <div class="row-end"><span class="form-msg err" role="alert"></span><button class="btn primary">Verify</button></div>
        </form>`;
      $("tfa-on").onclick = async () => {
        const r = await call("/api/me/2fa/setup", { method: "POST" });
        if (!r.ok) return toast(r.error, true);
        const form = $("tfa-on-form");
        form.dataset.secret = r.body.secret;
        $("tfa-qr").innerHTML = r.body.qr_svg; // generated by our server
        $("tfa-secret").textContent = r.body.secret.replace(/(.{4})/g, "$1 ").trim();
        form.hidden = false;
        form.code.focus();
      };
      $("tfa-on-form").onsubmit = async (e) => {
        e.preventDefault();
        const r = await call("/api/me/2fa/enable", { method: "POST", json: { secret: e.target.dataset.secret, code: e.target.code.value.trim() } });
        if (!r.ok) { e.target.querySelector(".form-msg").textContent = r.error; return; }
        state.me.totp_enabled = true; renderTfa(); toast("Two-factor authentication is on");
      };
    }
  }

  async function changePassword(e) {
    e.preventDefault();
    const form = e.target, msg = form.querySelector(".form-msg");
    msg.className = "form-msg"; msg.textContent = "";
    const r = await call("/api/me/password", { method: "POST", json: { current_password: form.current.value, new_password: form.new.value } });
    if (!r.ok) { msg.className = "form-msg err"; msg.textContent = r.error; return; }
    form.reset();
    msg.textContent = "Password changed. Other devices were signed out.";
  }

  // Users (administrators only)
  async function loadUsers() {
    const r = await call("/api/admin/users");
    if (!r.ok) return toast(r.error, true);
    const rows = r.body.map((u) => {
      const self = u.id === state.me.id;
      const status = !u.active ? `<span class="tag red">Disabled</span>` : u.locked ? `<span class="tag red">Locked</span>` : u.must_change_password ? `<span class="tag">Invited</span>` : `<span class="tag blue">Active</span>`;
      const opt = (a, label) => `<option value="${a}">${label}</option>`;
      return `<tr>
        <td><b>${esc(u.username)}</b>${self ? ` <span class="muted">(you)</span>` : ""}</td>
        <td>${u.role === "admin" ? "Admin" : "Clinician"}</td>
        <td>${u.totp_enabled ? "On" : "Off"}</td>
        <td>${status}</td>
        <td class="muted nowrap">${esc(fmtShort(u.last_login_at))}</td>
        <td class="actions">${self ? "" : `<select class="manage" data-id="${u.id}" aria-label="Manage ${esc(u.username)}">
          <option value="">Manage</option>
          ${u.locked ? opt("unlock", "Unlock") : ""}
          ${opt("role", u.role === "admin" ? "Make clinician" : "Make admin")}
          ${opt("reset_password", "Reset password")}
          ${u.totp_enabled ? opt("reset_2fa", "Reset 2FA") : ""}
          ${opt("active", u.active ? "Disable" : "Enable")}
        </select>`}</td></tr>`;
    }).join("");
    $("users-table").innerHTML = `<thead><tr><th>User</th><th>Role</th><th>2FA</th><th>Status</th><th>Last sign-in</th><th></th></tr></thead><tbody>${rows}</tbody>`;
    state.users = r.body;
  }

  function showTempPassword(username, pw, intro) {
    const box = $("temp-pw");
    box.innerHTML = `<span>${esc(intro)} <b>${esc(username)}</b>:</span><code>${esc(pw)}</code>
      <span class="muted">Share it privately. They will choose their own password when they first sign in.</span>
      <div class="row-gap"><button class="btn small" id="copy-temp">Copy</button><button class="btn ghost small" id="hide-temp">Done</button></div>`;
    box.hidden = false;
    $("copy-temp").onclick = () => copyText(pw, "Temporary password");
    $("hide-temp").onclick = () => { box.hidden = true; box.innerHTML = ""; };
  }

  async function userAction(e) {
    const sel = e.target.closest("select.manage");
    if (!sel || !sel.value) return;
    const u = state.users.find((x) => x.id === +sel.dataset.id);
    const act = sel.value;
    sel.value = "";
    const body = {
      unlock: { unlock: true },
      role: { role: u.role === "admin" ? "clinician" : "admin" },
      reset_password: { reset_password: true },
      reset_2fa: { reset_2fa: true },
      active: { active: !u.active },
    }[act];
    const ask = {
      reset_password: `Reset ${u.username}'s password? They will be signed out everywhere.`,
      reset_2fa: `Remove two-factor authentication from ${u.username}'s account?`,
      active: u.active ? `Disable ${u.username}? They will be signed out and can't sign in until re-enabled.` : null,
    }[act];
    if (ask && !confirm(ask)) return;
    const r = await call(`/api/admin/users/${u.id}`, { method: "PATCH", json: body });
    if (!r.ok) return toast(r.error, true);
    if (r.body.temporary_password) showTempPassword(u.username, r.body.temporary_password, "New temporary password for");
    loadUsers();
  }

  async function addUser(e) {
    e.preventDefault();
    const form = e.target;
    const r = await call("/api/admin/users", { method: "POST", json: { username: form.username.value.trim(), role: form.role.value } });
    if (!r.ok) return toast(r.error, true);
    showTempPassword(r.body.user.username, r.body.temporary_password, "Temporary password for");
    form.reset();
    loadUsers();
  }

  // Audit log (administrators only)
  const ACTIONS = {
    "login": "Sign-in", "logout": "Sign-out", "setup": "Initial setup", "password.change": "Password change",
    "2fa.enable": "2FA turned on", "2fa.disable": "2FA turned off", "user.create": "User added", "user.update": "User changed",
    "visit.list": "Viewed visit list", "visit.view": "Opened visit", "visit.create": "Created visit", "visit.update": "Edited visit",
    "visit.delete": "Deleted visit", "visit.transcribe": "Transcribed audio", "visit.generate": "Generated note",
    "audit.verify": "Verified audit log", "audit.export": "Exported audit log", "retention.purge": "Retention cleanup",
  };
  async function loadAudit(beforeId) {
    const r = await call(`/api/admin/audit?limit=100${beforeId ? `&before_id=${beforeId}` : ""}`);
    if (!r.ok) return toast(r.error, true);
    const rows = r.body.map((e) => `<tr>
      <td class="muted nowrap">${esc(fmtShort(e.ts))}</td><td>${esc(e.username || "—")}</td>
      <td>${esc(ACTIONS[e.action] || e.action)}${e.detail ? `<div class="muted small">${esc(e.detail)}</div>` : ""}</td>
      <td class="muted mono" title="${esc(e.target)}">${esc(e.target.startsWith("user:") ? e.target : e.target.slice(0, 8))}</td>
      <td>${e.outcome === "success" ? "" : `<span class="tag red">${esc(e.outcome)}</span>`}</td>
      <td class="muted">${esc(e.ip)}</td></tr>`).join("");
    const t = $("audit-table");
    if (!beforeId) t.innerHTML = `<thead><tr><th>When</th><th>User</th><th>Event</th><th>Record</th><th></th><th>IP</th></tr></thead><tbody></tbody>`;
    t.tBodies[0].insertAdjacentHTML("beforeend", rows);
    const last = r.body[r.body.length - 1];
    $("audit-more").hidden = r.body.length < 100;
    $("audit-more").onclick = () => loadAudit(last.id);
  }

  async function verifyAudit() {
    const r = await call("/api/admin/audit/verify");
    if (!r.ok) return toast(r.error, true);
    const el = $("verify-result");
    el.className = "small " + (r.body.ok ? "ok-text" : "bad-text");
    el.textContent = r.body.ok
      ? `✓ Intact. All ${r.body.entries.toLocaleString()} entries check out; none were altered or removed.`
      : `✗ Tampering detected at entry #${r.body.first_bad_id}. Preserve the database file and investigate.`;
    loadAudit();
  }

  // ---------- Appearance: theme mode and color wheel ----------
  const PRESETS = [
    ["Blue", "#1f5fd6"], ["Indigo", "#4f46e5"], ["Violet", "#7c3aed"], ["Teal", "#0f7c80"],
    ["Green", "#15803d"], ["Amber", "#b45309"], ["Rose", "#be123c"], ["Graphite", "#3f3f46"],
  ];
  const T = window.QBTheme;

  function colorFromWheel(h, r) {
    // Matches the wheel's drawing: white in the centre, the pure hue at the rim.
    const s = r * 100, l = 100 - r * 50;
    return T.rgbToHex(...T.hslToRgb(h, s, l));
  }
  function wheelFromColor(hex) {
    const [h, s] = T.rgbToHsl(...T.hexToRgb(hex));
    return { h, r: Math.min(1, s / 100) };
  }
  let wheelPos = wheelFromColor(T.color);

  function placeHandle() {
    const { h, r } = wheelPos, rad = (h * Math.PI) / 180;
    const handle = $("wheel-handle");
    handle.style.left = `${50 + Math.sin(rad) * r * 50}%`;
    handle.style.top = `${50 - Math.cos(rad) * r * 50}%`;
    handle.style.background = colorFromWheel(h, r);
    handle.setAttribute("aria-valuenow", String(Math.round(h)));
    handle.setAttribute("aria-valuetext", T.color);
  }

  function syncPicker() {
    $("hex").value = T.color;
    placeHandle();
    for (const b of $("presets").children) b.setAttribute("aria-pressed", String(b.dataset.color === T.color));
    for (const b of $("mode").children) b.setAttribute("aria-checked", String(b.dataset.mode === T.mode));
  }

  function setFromWheel(h, r) {
    wheelPos = { h: (h + 360) % 360, r: Math.max(0, Math.min(1, r)) };
    T.setColor(colorFromWheel(wheelPos.h, wheelPos.r));
    syncPicker();
  }

  function initPicker() {
    $("presets").innerHTML = PRESETS.map(([n, c]) => `<button class="preset" data-color="${c}" title="${n}" aria-label="${n}"></button>`).join("");
    for (const b of $("presets").children) b.style.background = b.dataset.color;
    $("presets").onclick = (e) => {
      const b = e.target.closest(".preset");
      if (!b) return;
      T.setColor(b.dataset.color); wheelPos = wheelFromColor(b.dataset.color); syncPicker();
    };
    $("reset-color").onclick = () => { T.setColor(T.DEFAULT); wheelPos = wheelFromColor(T.DEFAULT); syncPicker(); };
    $("mode").onclick = (e) => { const b = e.target.closest("[data-mode]"); if (b) { T.setMode(b.dataset.mode); syncPicker(); } };
    $("hex").onchange = (e) => {
      let v = e.target.value.trim().toLowerCase();
      if (!v.startsWith("#")) v = "#" + v;
      if (/^#[0-9a-f]{3}$/.test(v)) v = "#" + [...v.slice(1)].map((c) => c + c).join("");
      if (!/^#[0-9a-f]{6}$/.test(v)) { e.target.value = T.color; return toast("Use a hex color like #1f5fd6", true); }
      T.setColor(v); wheelPos = wheelFromColor(v); syncPicker();
    };

    const wheel = $("wheel");
    const pick = (e) => {
      const box = wheel.getBoundingClientRect();
      const dx = e.clientX - (box.left + box.width / 2), dy = e.clientY - (box.top + box.height / 2);
      setFromWheel((Math.atan2(dx, -dy) * 180) / Math.PI, Math.hypot(dx, dy) / (box.width / 2));
    };
    wheel.addEventListener("pointerdown", (e) => { wheel.setPointerCapture(e.pointerId); pick(e); $("wheel-handle").focus(); });
    wheel.addEventListener("pointermove", (e) => { if (wheel.hasPointerCapture(e.pointerId)) pick(e); });
    $("wheel-handle").addEventListener("keydown", (e) => {
      const step = e.shiftKey ? 15 : 5;
      const moves = { ArrowRight: [step, 0], ArrowLeft: [-step, 0], ArrowUp: [0, 0.05], ArrowDown: [0, -0.05] };
      const m = moves[e.key];
      if (!m) return;
      e.preventDefault();
      setFromWheel(wheelPos.h + m[0], wheelPos.r + m[1]);
    });
    document.addEventListener("qb-theme", drawWave);
  }

  // ---------- Wire up ----------
  function wire() {
    $("new-visit").onclick = $("empty-new").onclick = newVisit;
    $("visit-list").onclick = (e) => { const b = e.target.closest(".visit"); if (b) openVisit(b.dataset.id); };
    $("search").oninput = renderList;
    $("menu-btn").onclick = () => $("side").classList.toggle("open");
    $("consent").onchange = updateCaptureUI;
    $("record").onclick = () => (isRecording() ? stopRecording() : startRecording());
    $("pause").onclick = () => (state.recorder.state === "recording" ? state.recorder.pause() : state.recorder.resume());
    $("upload").onchange = (e) => { const f = e.target.files[0]; if (f) uploadAudio(f, f.name); e.target.value = ""; };
    for (const id of ["label", "transcript", "note"]) $(id).addEventListener("input", scheduleSave);
    $("template").onchange = (e) => { localStorage.setItem("quillbird-template", e.target.value); scheduleSave(); };
    $("generate").onclick = generateNote;
    $("copy").onclick = () => copyText($("note").value, "Note");
    $("sections").onclick = (e) => {
      const b = e.target.closest(".sec");
      if (b) { const s = state.sections[+b.dataset.i]; copyText(s.text, niceTitle(s.title)); }
    };
    $("delete").onclick = async () => {
      if (!state.visit || !confirm("Delete this visit permanently? This cannot be undone.")) return;
      if (isRecording()) stopRecording();
      await api(`/api/visits/${state.visit.id}`, { method: "DELETE" });
      state.visit = null;
      $("editor").hidden = true; $("empty").hidden = false;
      refreshList();
    };

    // Settings
    $("open-settings").onclick = () => openSettings();
    $("close-settings").onclick = () => $("settings").close();
    $("settings").addEventListener("click", (e) => { if (e.target === $("settings")) $("settings").close(); });
    document.querySelector(".tabs").onclick = (e) => { const b = e.target.closest("[data-tab]"); if (b) selectTab(b.dataset.tab); };
    $("ai-provider").onclick = (e) => { const b = e.target.closest("[data-p]"); if (b) setProvider(b.dataset.p); };
    $("ai-form").onsubmit = saveAI;
    $("ai-test").onclick = testAI;
    $("sign-out").onclick = async () => { await flushSave(); signOut(); };
    $("pw-form").onsubmit = changePassword;
    $("add-user").onsubmit = addUser;
    $("users-table").onchange = userAction;
    $("verify").onclick = verifyAudit;

    // Drag and drop audio onto the capture bar
    const cap = $("capture");
    cap.addEventListener("dragover", (e) => { e.preventDefault(); cap.classList.add("dragging"); });
    cap.addEventListener("dragleave", (e) => { if (!cap.contains(e.relatedTarget)) cap.classList.remove("dragging"); });
    cap.addEventListener("drop", (e) => {
      e.preventDefault(); cap.classList.remove("dragging");
      const f = e.dataTransfer.files[0];
      if (f) uploadAudio(f, f.name);
    });

    // Keyboard shortcuts
    document.addEventListener("keydown", (e) => {
      if ($("settings").open) return;
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && state.visit) { e.preventDefault(); generateNote(); return; }
      if (isTyping(e) || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "n") { e.preventDefault(); newVisit(); }
      if (e.key === "r" && state.visit && !$("record").disabled) { e.preventDefault(); $("record").click(); }
    });

    window.addEventListener("resize", drawWave);
    window.addEventListener("beforeunload", (e) => { if (isRecording()) { e.preventDefault(); e.returnValue = ""; } });
  }

  async function init() {
    $("auth-form").addEventListener("submit", submitAuth);
    initPicker();
    const message = sessionStorage.getItem("qb-message") || "";
    sessionStorage.removeItem("qb-message");

    const status = await call("/api/auth/status");
    if (!status.ok) { $("auth").hidden = false; $("auth-form").innerHTML = `<h1>Can't reach QuillBird</h1><p class="lead">${esc(status.error)}</p>`; return; }
    const { setup_required: setup, user, session_idle_minutes: idle } = status.body;
    state.idleMinutes = idle;
    if (setup) return showAuth("setup", message);
    if (!user) return showAuth("login", message);
    if (user.must_change_password) return showAuth("password", message);
    if (user.must_enroll_2fa) return showAuth("enroll", message);

    state.me = user;
    $("auth").hidden = true;
    $("app").hidden = false;
    $("me-name").textContent = user.username;
    $("avatar").textContent = user.username.charAt(0);
    wire();
    startIdleWatch();
    try {
      state.config = await api("/api/config");
      const templates = await api("/api/templates");
      state.templates = templates;
      const opts = (list) => list.map((t) => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join("");
      const pt = templates.filter((t) => t.id.startsWith("pt-") || t.id === "patient-summary");
      const other = templates.filter((t) => !pt.includes(t));
      $("template").innerHTML = `<optgroup label="Physical therapy">${opts(pt)}</optgroup>` +
        (other.length ? `<optgroup label="General medical">${opts(other)}</optgroup>` : "");
      await refreshList();
    } catch (e) {
      if (e.message !== "Signed out") toast(e.message, true);
    }
    drawWave();
  }

  init();
}
