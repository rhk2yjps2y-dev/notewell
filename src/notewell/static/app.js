// Notewell UI: dependency-free on purpose. Keep it small and readable.
"use strict";

const $ = (id) => document.getElementById(id);
const state = { visit: null, recorder: null, chunks: [], seconds: 0, timer: null, saveTimer: null };

// ---------- API ----------
function token() { return localStorage.getItem("notewell-token") || ""; }

async function api(path, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (token()) headers.Authorization = `Bearer ${token()}`;
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(opts.json);
  }
  const res = await fetch(path, { ...opts, headers });
  if (res.status === 401) {
    const t = prompt("This Notewell server requires an access token:");
    if (t) { localStorage.setItem("notewell-token", t.trim()); return api(path, opts); }
  }
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch {}
    throw new Error(msg);
  }
  return res.status === 204 ? null : res.json();
}

// ---------- UI helpers ----------
function toast(msg, isError = false) {
  const el = $("toast");
  el.textContent = msg;
  el.className = "toast" + (isError ? " error" : "");
  el.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => (el.hidden = true), isError ? 6000 : 2500);
}
function busy(id, on) { $(id).hidden = !on; }
function fmtDate(iso) { return new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }); }

// ---------- Visits ----------
async function refreshList() {
  const visits = await api("/api/visits");
  const ul = $("visit-list");
  ul.replaceChildren(...visits.map((v) => {
    const li = document.createElement("li");
    li.className = state.visit?.id === v.id ? "active" : "";
    const t = document.createElement("div"); t.className = "t"; t.textContent = v.label || "Untitled visit";
    const d = document.createElement("div"); d.className = "d"; d.textContent = fmtDate(v.created_at);
    li.append(t, d);
    li.onclick = () => openVisit(v.id);
    return li;
  }));
}

async function openVisit(id) {
  await flushSave();
  state.visit = await api(`/api/visits/${id}`);
  $("empty").hidden = true;
  $("editor").hidden = false;
  $("label").value = state.visit.label;
  $("template").value = state.visit.template;
  $("transcript").value = state.visit.transcript;
  $("note").value = state.visit.note;
  $("consent").checked = false;
  $("record").disabled = true;
  refreshList();
}

async function newVisit() {
  const v = await api("/api/visits", { method: "POST", json: { template: localStorage.getItem("notewell-template") || "soap" } });
  await openVisit(v.id);
  $("label").focus();
}

function scheduleSave() {
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(flushSave, 600);
}
async function flushSave() {
  clearTimeout(state.saveTimer);
  if (!state.visit) return;
  const body = { label: $("label").value, transcript: $("transcript").value, note: $("note").value, template: $("template").value };
  const v = state.visit;
  if (body.label === v.label && body.transcript === v.transcript && body.note === v.note && body.template === v.template) return;
  try {
    state.visit = await api(`/api/visits/${v.id}`, { method: "PATCH", json: body });
    if (body.label !== v.label) refreshList();
  } catch (e) { toast(`Save failed: ${e.message}`, true); }
}

// ---------- Recording ----------
async function startRecording() {
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }); }
  catch { return toast("Microphone access was denied.", true); }
  const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find((m) => MediaRecorder.isTypeSupported(m)) || "";
  state.recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
  state.chunks = [];
  state.recorder.ondataavailable = (e) => e.data.size && state.chunks.push(e.data);
  state.recorder.onstop = async () => {
    stream.getTracks().forEach((t) => t.stop());
    const type = state.recorder.mimeType || "audio/webm";
    const ext = type.includes("mp4") ? "m4a" : "webm";
    await uploadAudio(new Blob(state.chunks, { type }), `recording.${ext}`);
  };
  state.recorder.start(1000);
  state.seconds = 0;
  $("timer").textContent = "00:00";
  state.timer = setInterval(() => {
    if (state.recorder?.state === "recording") {
      state.seconds++;
      const m = String(Math.floor(state.seconds / 60)).padStart(2, "0");
      $("timer").textContent = `${m}:${String(state.seconds % 60).padStart(2, "0")}`;
    }
  }, 1000);
  $("record").textContent = "■ Stop";
  $("record").classList.add("on");
  $("pause").hidden = false; $("timer").hidden = false;
}

function stopRecording() {
  clearInterval(state.timer);
  state.recorder?.stop();
  $("record").textContent = "● Record";
  $("record").classList.remove("on");
  $("pause").hidden = true; $("pause").textContent = "Pause";
}

async function uploadAudio(blob, filename) {
  if (!state.visit) return;
  const fd = new FormData();
  fd.append("audio", blob, filename);
  busy("transcribing", true);
  try {
    await flushSave();
    state.visit = await api(`/api/visits/${state.visit.id}/transcribe`, { method: "POST", body: fd });
    $("transcript").value = state.visit.transcript;
    toast("Transcription complete");
  } catch (e) { toast(`Transcription failed: ${e.message}`, true); }
  finally { busy("transcribing", false); }
}

// ---------- Note ----------
async function generateNote() {
  await flushSave();
  if (!$("transcript").value.trim()) return toast("Add a transcript first.", true);
  if ($("note").value.trim() && !confirm("Replace the current note with a new draft?")) return;
  $("generate").disabled = true;
  busy("generating", true);
  try {
    state.visit = await api(`/api/visits/${state.visit.id}/generate`, {
      method: "POST", json: { template: $("template").value, instructions: $("instructions").value },
    });
    $("note").value = state.visit.note;
    toast("Draft ready. Please review it.");
  } catch (e) { toast(`Generation failed: ${e.message}`, true); }
  finally { busy("generating", false); $("generate").disabled = false; }
}

// ---------- Wire up ----------
async function init() {
  try {
    const h = await api("/api/health");
    $("status-line").textContent = `v${h.version} · STT: ${h.transcriber} · LLM: ${h.llm}`;
    const templates = await api("/api/templates");
    $("template").replaceChildren(...templates.map((t) => new Option(t.name, t.id)));
    await refreshList();
  } catch (e) { $("status-line").textContent = `Error: ${e.message}`; }

  $("new-visit").onclick = $("empty-new").onclick = newVisit;
  $("consent").onchange = (e) => { if (!state.recorder || state.recorder.state === "inactive") $("record").disabled = !e.target.checked; };
  $("record").onclick = () => (state.recorder?.state === "recording" || state.recorder?.state === "paused") ? stopRecording() : startRecording();
  $("pause").onclick = () => {
    if (state.recorder.state === "recording") { state.recorder.pause(); $("pause").textContent = "Resume"; }
    else { state.recorder.resume(); $("pause").textContent = "Pause"; }
  };
  $("upload").onchange = (e) => { const f = e.target.files[0]; if (f) uploadAudio(f, f.name); e.target.value = ""; };
  for (const id of ["label", "transcript", "note"]) $(id).addEventListener("input", scheduleSave);
  $("template").onchange = (e) => { localStorage.setItem("notewell-template", e.target.value); scheduleSave(); };
  $("generate").onclick = generateNote;
  $("copy").onclick = async () => { await navigator.clipboard.writeText($("note").value); toast("Note copied"); };
  $("delete").onclick = async () => {
    if (!state.visit || !confirm("Delete this visit permanently?")) return;
    await api(`/api/visits/${state.visit.id}`, { method: "DELETE" });
    state.visit = null;
    $("editor").hidden = true; $("empty").hidden = false;
    refreshList();
  };
  window.addEventListener("beforeunload", (e) => {
    if (state.recorder?.state === "recording") { e.preventDefault(); e.returnValue = ""; }
  });
}

init();
