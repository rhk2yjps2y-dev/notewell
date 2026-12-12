// Quillbird UI: dependency-free on purpose. Keep it small and readable.
"use strict";
{
  const $ = (id) => document.getElementById(id);
  const state = {
    visit: null, visits: [], recorder: null, chunks: [], seconds: 0, timer: null,
    saveTimer: null, audioCtx: null, analyser: null, raf: 0, levels: [],
  };

  // ---------- API ----------
  const token = () => localStorage.getItem("quillbird-token") || "";

  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (token()) headers.Authorization = `Bearer ${token()}`;
    if (opts.json !== undefined) {
      headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.json);
    }
    const res = await fetch(path, { ...opts, headers });
    if (res.status === 401) {
      const t = prompt("This Quillbird server requires an access token:");
      if (t) { localStorage.setItem("quillbird-token", t.trim()); return api(path, opts); }
    }
    if (!res.ok) {
      let msg = `${res.status} ${res.statusText}`;
      try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch {}
      throw new Error(msg);
    }
    return res.status === 204 ? null : res.json();
  }

  // ---------- Helpers ----------
  function toast(msg, isError = false) {
    const el = $("toast");
    el.textContent = msg;
    el.className = "toast" + (isError ? " error" : "");
    el.hidden = false;
    clearTimeout(toast.t);
    toast.t = setTimeout(() => (el.hidden = true), isError ? 6500 : 2400);
  }
  const words = (s) => (s.trim() ? s.trim().split(/\s+/).length : 0);
  const fmtTime = (iso) => new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  const fmtDay = (iso) => new Date(iso).toLocaleDateString([], { month: "short", day: "numeric" });
  const isTyping = (e) =>
    /^(TEXTAREA|SELECT)$/.test(e.target.tagName) ||
    (e.target.tagName === "INPUT" && !["checkbox", "file", "button"].includes(e.target.type));
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

  function dayGroup(iso) {
    const d = new Date(iso), now = new Date();
    const start = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
    const diff = Math.round((start(now) - start(d)) / 864e5);
    return diff === 0 ? "Today" : diff === 1 ? "Yesterday" : diff < 7 ? "This week" : "Earlier";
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
      $("visit-list").innerHTML = `<div class="no-visits">${q ? "No matching visits" : "No visits yet"}</div>`;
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
  }

  async function newVisit() {
    if (isRecording()) return toast("Stop the recording first.", true);
    const template = localStorage.getItem("quillbird-template") || "soap";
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
    $("gen-label").textContent = n.trim() ? "Regenerate" : "Generate note";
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

  function renderSections(note) {
    const secs = parseSections(note);
    state.sections = secs;
    $("sections").innerHTML = secs.length > 1
      ? secs.map((s, i) => `<button class="sec" data-i="${i}" title="Copy this section">${esc(s.title.charAt(0) + s.title.slice(1).toLowerCase())}</button>`).join("")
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
      ? (paused ? "Paused" : "Recording. Press stop when the visit ends.")
      : $("consent").checked ? "Ready. Press record or R." : "Confirm consent to start recording";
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
    const styles = getComputedStyle(document.documentElement);
    const gap = 6, n = Math.floor(w / gap);
    const levels = state.levels.slice(-n);
    const active = isRecording();
    ctx.fillStyle = active ? styles.getPropertyValue("--accent") : styles.getPropertyValue("--line");
    for (let i = 0; i < n; i++) {
      const lv = levels[i - (n - levels.length)] ?? 0;
      const bh = Math.max(3, lv * (h - 4));
      ctx.beginPath();
      ctx.roundRect(i * gap, (h - bh) / 2, 3, bh, 1.5);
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

  // ---------- Wire up ----------
  async function init() {
    try {
      const h = await api("/api/health");
      const local = { "whisper-local": true, ollama: true, none: true, "fake-stt": true };
      $("providers").innerHTML = [["Speech", h.transcriber], ["Notes", h.llm]]
        .map(([k, v]) => `<span class="chip${local[v] ? "" : " cloud"}" title="${local[v] ? "Runs locally" : "Uses a remote service"}"><i></i>${k}: ${esc(v)}</span>`).join("");
      $("version").textContent = `Quillbird v${h.version} · GitHub`;
      const templates = await api("/api/templates");
      $("template").innerHTML = templates.map((t) => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join("");
      await refreshList();
    } catch (e) {
      $("providers").textContent = `Error: ${e.message}`;
    }
    drawWave();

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
      if (b) { const s = state.sections[+b.dataset.i]; copyText(s.text, s.title.charAt(0) + s.title.slice(1).toLowerCase()); }
    };
    $("delete").onclick = async () => {
      if (!state.visit || !confirm("Delete this visit permanently? This cannot be undone.")) return;
      if (isRecording()) stopRecording();
      await api(`/api/visits/${state.visit.id}`, { method: "DELETE" });
      state.visit = null;
      $("editor").hidden = true; $("empty").hidden = false;
      refreshList();
    };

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
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && state.visit) { e.preventDefault(); generateNote(); return; }
      if (isTyping(e) || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "n") { e.preventDefault(); newVisit(); }
      if (e.key === "r" && state.visit && !$("record").disabled) { e.preventDefault(); $("record").click(); }
    });

    window.addEventListener("resize", drawWave);
    window.addEventListener("beforeunload", (e) => { if (isRecording()) { e.preventDefault(); e.returnValue = ""; } });
  }

  init();
}
