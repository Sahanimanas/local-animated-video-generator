/* Video Studio front end. Vanilla JS, talks to the local server (studio/server.py) over JSON. */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (k === "html") n.innerHTML = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (k === "style" && typeof v === "object") Object.assign(n.style, v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) n.append(kid.nodeType ? kid : document.createTextNode(kid));
  return n;
};
const icon = (id, cls = "ic") => {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("class", cls);
  s.setAttribute("aria-hidden", "true");
  const u = document.createElementNS("http://www.w3.org/2000/svg", "use");
  u.setAttribute("href", "#" + id);
  s.append(u);
  return s;
};

/* ------------------------------------------------------------------ API */
async function api(path, body, method) {
  const opts = { method: method || (body === undefined ? "GET" : "POST"), headers: {} };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, opts);
  } catch (e) {
    throw new Error("The studio server is not answering. Is the app still running?");
  }
  let data = null;
  try { data = await res.json(); } catch (e) { /* not JSON */ }
  if (!res.ok) throw new Error((data && data.error) || `Request failed (${res.status})`);
  return data || {};
}

/* ------------------------------------------------------------------ formatting */
function fmtDur(s) {
  s = Math.max(0, Math.round(Number(s) || 0));
  if (s < 60) return `${s} s`;
  if (s < 3600) {
    const m = Math.floor(s / 60), r = s % 60;
    return r ? `${m} min ${r} s` : `${m} min`;
  }
  const h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60);
  return m ? `${h} h ${m} min` : `${h} h`;
}
function fmtClock(s) {
  s = Math.max(0, Math.round(Number(s) || 0));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  const mm = h ? String(m).padStart(2, "0") : String(m);
  return (h ? h + ":" : "") + mm + ":" + String(r).padStart(2, "0");
}
function fmtTime(epoch) {
  return new Date(epoch * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}
function fmtAgo(epoch) {
  if (!epoch) return "";
  const diff = epoch - Date.now() / 1000;
  const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
  const a = Math.abs(diff);
  if (a < 60) return rtf.format(Math.round(diff), "second");
  if (a < 3600) return rtf.format(Math.round(diff / 60), "minute");
  if (a < 86400) return rtf.format(Math.round(diff / 3600), "hour");
  if (a < 86400 * 30) return rtf.format(Math.round(diff / 86400), "day");
  return new Date(epoch * 1000).toLocaleDateString();
}
const debounce = (fn, ms) => {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
};

/* ------------------------------------------------------------------ toasts */
function toast(msg, kind = "info", ms = 4500) {
  const t = el("div", { class: `toast ${kind}`, role: kind === "err" ? "alert" : "status" },
    icon(kind === "ok" ? "i-check" : kind === "err" ? "i-alert" : "i-sparkles"),
    el("span", { text: msg }),
    el("button", { type: "button", "aria-label": "Dismiss", onclick: () => t.remove() }, icon("i-x")));
  $("#toasts").append(t);
  if (ms) setTimeout(() => t.remove(), kind === "err" ? ms * 2 : ms);
}

/* ------------------------------------------------------------------ state */
const S = {
  state: null,
  form: {},
  voiceByEngine: {},
  job: null,
  pollTimer: null,
  cancelConfirm: false,
};

const RATIO_INFO = {
  "9:16": { use: "Reels · Shorts" },
  "16:9": { use: "YouTube" },
  "1:1": { use: "Square" },
  "4:5": { use: "Portrait post" },
};

const EXAMPLE = `# सोलर पैनल बिजली कैसे बनाते हैं?

## Sunlight
धूप असल में छोटे-छोटे energy packets से बनी होती है, जिन्हें photons कहते हैं। जब ये photons solar panel पर गिरते हैं, तो silicon के electrons अपनी जगह से हिलने लगते हैं।

## Electric current
ये चलते हुए electrons ही electric current हैं। Panel के अंदर एक electric field इन्हें एक ही direction में धकेलता है, इसलिए current बाहर wire में बहने लगता है।

## घर तक बिजली
Panel से DC current निकलता है, लेकिन घर में AC चलता है। इसलिए inverter इस DC को AC में बदल देता है, और आपका fan और bulb धूप से चलने लगते हैं!`;

/* ------------------------------------------------------------------ form */
function readForm() {
  const f = S.form;
  f.script = $("#script").value;
  f.name = $("#name").value.trim();
  f.handle = $("#handle").value.trim();
  f.pace = Number($("#pace").value);
  f.font = $("#font").value;
  if (S.state.engines[f.engine] && S.state.engines[f.engine].kind === "cloud") {
    f.model = $("#model").value;
    f.language = $("#language").value;
  }
  f.voice = $("#voice").value || f.voice;
  S.voiceByEngine[f.engine] = f.voice;
  return { ...f };
}

const persistForm = debounce(() => {
  const last = { ...readForm(), voice_by_engine: S.voiceByEngine };
  api("/api/settings", { last }).catch(() => {});
}, 800);

function changed() {
  readForm();
  updateCounters();
  updateSize();
  scheduleEstimate();
  persistForm();
}

/* ------------------------------------------------------------------ counters (a light copy of studio/script.py) */
function parseLocal(raw) {
  let scenes = 0, words = 0, chars = 0, para = [];
  const flush = () => {
    const t = para.join(" ").trim();
    if (t) { scenes++; words += t.split(/\s+/).length; chars += t.length; }
    para = [];
  };
  let titleSeen = false;
  for (const line of raw.replace(/\r\n/g, "\n").split("\n")) {
    const s = line.trim();
    if (s.startsWith("## ")) flush();
    else if (s.startsWith("# ") && !titleSeen && !scenes && !para.length) titleSeen = true;
    else if (!s) flush();
    else para.push(s);
  }
  flush();
  return { scenes, words, chars };
}
function updateCounters() {
  const c = parseLocal($("#script").value);
  $("#cScenes").textContent = c.scenes;
  $("#cWords").textContent = c.words;
  $("#cChars").textContent = c.chars.toLocaleString();
  if (!c.scenes) $("#cAudio").textContent = "—";
}

/* ------------------------------------------------------------------ format */
function renderRatios() {
  const box = $("#ratios");
  box.querySelectorAll(".ratio").forEach(n => n.remove());
  for (const r of S.state.ratios) {
    const [a, b] = r.split(":").map(Number);
    const scale = 52 / Math.max(a, b);
    const shape = el("span", { class: "shape", style: { width: `${Math.round(a * scale)}px`, height: `${Math.round(b * scale)}px` } });
    const input = el("input", { type: "radio", name: "ratio", value: r, "aria-label": `${r} ${RATIO_INFO[r] ? RATIO_INFO[r].use : ""}` });
    input.checked = S.form.ratio === r;
    input.addEventListener("change", () => { S.form.ratio = r; changed(); });
    box.append(el("label", { class: "ratio" }, input,
      el("span", { class: "shape-box", "aria-hidden": "true" }, shape),
      el("span", { class: "r-name", text: r }),
      el("span", { class: "r-use", text: RATIO_INFO[r] ? RATIO_INFO[r].use : "" })));
  }
}
const VIS_HINT = {
  ai: "Claude on this PC draws the explanation: a presenter and board for maths, the building or place for history, timed to every sentence. Adds a few minutes.",
  style: "Animated captions only, in the style below. Fastest.",
};
function renderVisuals() {
  const ok = S.state.claude_ok;
  if (!ok && S.form.visuals === "ai") S.form.visuals = "style";
  renderSeg("visuals", ["ai", "style"], "visuals", v => (v === "ai" ? "AI scenes (Claude)" : "Text only"));
  const ai = document.querySelector("#visuals button");
  if (!ok && ai) { ai.disabled = true; ai.title = "The claude CLI was not found (Settings)"; }
  $("#visHint").textContent = ok ? VIS_HINT[S.form.visuals] : "AI scenes need Claude Code (the claude CLI) on this PC.";
  $("#styles").dataset.dim = S.form.visuals === "ai" ? "1" : "";
}

function renderSeg(id, values, key, label) {
  const box = $("#" + id);
  box.innerHTML = "";
  for (const v of values) {
    const b = el("button", { type: "button", role: "radio", "aria-checked": String(S.form[key] == v), text: label(v) });
    b.addEventListener("click", () => {
      S.form[key] = v;
      if (key === "visuals") { $("#visHint").textContent = VIS_HINT[v]; $("#styles").dataset.dim = v === "ai" ? "1" : ""; }
      $$("button", box).forEach(x => x.setAttribute("aria-checked", String(x === b)));
      changed();
    });
    b.addEventListener("keydown", e => {
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      const all = $$("button", box), i = all.indexOf(b);
      const next = all[(i + (e.key === "ArrowRight" ? 1 : all.length - 1)) % all.length];
      next.focus(); next.click(); e.preventDefault();
    });
    box.append(b);
  }
}
function updateSize() {
  const sz = S.state.sizes && S.state.sizes[S.form.ratio] && S.state.sizes[S.form.ratio][String(S.form.quality)];
  $("#sizeOut").textContent = sz ? `Output ${sz[0]} × ${sz[1]} px at ${S.form.fps} fps, H.264 MP4` : "";
}

/* ------------------------------------------------------------------ voice */
function renderEngines() {
  const box = $("#engineTabs");
  box.innerHTML = "";
  for (const [id, eng] of Object.entries(S.state.engines)) {
    const tab = el("button", {
      type: "button", role: "tab", class: `tab c-${eng.color || "violet"}`,
      "aria-selected": String(S.form.engine === id), disabled: !eng.available,
      title: eng.available ? eng.note : `${eng.name} is not set up on this PC. ${eng.note || ""}`,
    },
      el("span", { class: "t-name", text: eng.name }),
      el("span", { class: "badge" }, icon(eng.kind === "cloud" ? "i-cloud" : "i-cpu"), eng.kind === "cloud" ? "Cloud" : "Local"));
    tab.addEventListener("click", () => selectEngine(id));
    box.append(tab);
  }
}
function selectEngine(id) {
  const f = S.form;
  if (f.engine !== id) {
    S.voiceByEngine[f.engine] = f.voice;
    f.engine = id;
    f.voice = S.voiceByEngine[id] || "";
  }
  $$("#engineTabs .tab").forEach((t, i) => t.setAttribute("aria-selected", String(Object.keys(S.state.engines)[i] === id)));
  renderVoicePanel();
  changed();
}
function voiceList() {
  const eng = S.state.engines[S.form.engine];
  if (!eng) return { voices: [], def: "" };
  if (eng.models) {
    const m = eng.models[S.form.model] || Object.values(eng.models)[0];
    return { voices: m.voices, def: m.default };
  }
  return { voices: eng.voices || [], def: eng.default };
}
function renderVoicePanel() {
  const f = S.form;
  const eng = S.state.engines[f.engine];
  if (!eng) return;
  const cloud = eng.kind === "cloud";
  $("#engineNote").textContent = eng.note || "";
  $("#sarvamRow").hidden = !cloud;
  $("#keyWarn").hidden = !(cloud && !S.state.settings.sarvam_key_set);
  $("#engineWarn").hidden = !!eng.available;
  $("#engineWarnText").textContent = eng.available ? "" : `${eng.name} is not set up on this PC. Pick another voice, or set the speech engine folder in Settings.`;
  $("#paceNote").hidden = f.engine !== "parler";
  if (cloud) {
    const models = Object.keys(eng.models);
    if (!models.includes(f.model)) f.model = models[0];
    $("#model").replaceChildren(...models.map(m => el("option", { value: m, text: m })));
    $("#model").value = f.model;
    const langs = eng.languages || {};
    if (!langs[f.language]) f.language = Object.keys(langs)[0];
    $("#language").replaceChildren(...Object.entries(langs).map(([k, v]) => el("option", { value: k, text: `${v} (${k})` })));
    $("#language").value = f.language;
  }
  const { voices, def } = voiceList();
  if (!voices.some(v => v.id === f.voice)) f.voice = def || (voices[0] && voices[0].id) || "";
  $("#filterField").hidden = voices.length < 20;
  if (voices.length < 20) $("#voiceFilter").value = "";
  fillVoices();
}
function fillVoices() {
  const f = S.form;
  const { voices } = voiceList();
  const q = $("#voiceFilter").value.trim().toLowerCase();
  const shown = q ? voices.filter(v => (v.id + " " + v.label + " " + v.group).toLowerCase().includes(q) || v.id === f.voice) : voices;
  const groups = new Map();
  for (const v of shown) {
    if (!groups.has(v.group)) groups.set(v.group, []);
    groups.get(v.group).push(v);
  }
  const sel = $("#voice");
  const kids = [];
  for (const [g, list] of groups) {
    const og = el("optgroup", { label: `${g} (${list.length})` });
    list.forEach(v => og.append(el("option", { value: v.id, text: v.label === v.id ? v.id : `${v.label}  —  ${v.id}` })));
    kids.push(og);
  }
  sel.replaceChildren(...kids);
  sel.value = f.voice;
}

async function previewVoice() {
  const f = readForm();
  const eng = S.state.engines[f.engine];
  const btn = $("#previewBtn"), status = $("#previewStatus");
  btn.disabled = true;
  const label = btn.querySelector("span");
  const old = label.textContent;
  btn.querySelector(".ic").replaceWith(el("span", { class: "spin", "aria-hidden": "true" }));
  label.textContent = "Voicing…";
  status.textContent = eng && eng.kind === "local" ? "Local voices take 20–60 s to warm up the first time." : "";
  try {
    const firstLine = (f.script.split("\n").map(s => s.trim()).find(s => s && !s.startsWith("#")) || "").slice(0, 160);
    const res = await api("/api/voice-preview", { engine: f.engine, model: f.model, voice: f.voice, language: f.language, pace: f.pace, text: firstLine || undefined });
    const audio = $("#previewAudio");
    audio.src = res.url;
    await audio.play().catch(() => {});
    status.textContent = `Playing ${f.voice}`;
    audio.onended = () => { status.textContent = ""; };
  } catch (e) {
    status.textContent = "";
    toast(e.message, "err");
  } finally {
    btn.disabled = false;
    btn.querySelector(".spin").replaceWith(icon("i-play"));
    label.textContent = old;
  }
}

/* ------------------------------------------------------------------ style */
function miniPreview(id, pal) {
  const p = pal || {};
  const vars = {
    "--p-bg": p.bg, "--p-bg2": p.bg2, "--p-b1": (p.blobs || [])[0], "--p-b2": (p.blobs || [])[1],
    "--p-b3": (p.blobs || [])[2], "--p-acc": p.accent, "--p-fg": p.text,
  };
  const box = el("span", { class: `mini mini-${id}`, "aria-hidden": "true" });
  for (const [k, v] of Object.entries(vars)) if (v) box.style.setProperty(k, v);
  const w = (px, cls = "") => el("span", { class: `w ${cls}`, style: { width: px + "px" } });
  if (id === "kinetic") {
    box.append(el("span", {}, el("span", { class: "line" }, w(18), w(26), w(14)), el("span", { class: "line" }, w(22), w(20, "hl"), w(12))));
  } else if (id === "slides") {
    box.append(el("span", { class: "h" }),
      el("span", { class: "c" }, el("span", { class: "dot" }), el("span", { class: "tx" })),
      el("span", { class: "c on" }, el("span", { class: "dot" }), el("span", { class: "tx" })));
  } else {
    box.append(el("span", {}, el("span", { class: "line" }, w(20), w(24), w(16, "hl")), el("span", { class: "line" }, w(18, "dim"), w(26, "dim"))));
  }
  return box;
}
function renderStyles() {
  const box = $("#styles");
  box.querySelectorAll(".style-card").forEach(n => n.remove());
  const pal = S.state.palettes.find(p => p.id === S.form.palette);
  for (const s of S.state.styles) {
    const input = el("input", { type: "radio", name: "style", value: s.id, "aria-label": s.name });
    input.checked = S.form.style === s.id;
    input.addEventListener("change", () => { S.form.style = s.id; changed(); });
    box.append(el("label", { class: "style-card" }, input, miniPreview(s.id, pal),
      el("span", { class: "s-name", text: s.name }), el("span", { class: "s-desc", text: s.description })));
  }
}
function renderPalettes() {
  const box = $("#palettes");
  box.innerHTML = "";
  for (const p of S.state.palettes) {
    const b = el("button", {
      type: "button", class: "swatch", role: "radio", "aria-checked": String(S.form.palette === p.id),
      "aria-label": `${p.name}${p.dark ? " (dark)" : " (light)"}`, title: p.name,
      style: { background: `conic-gradient(from 200deg, ${p.blobs[0]}, ${p.blobs[1]}, ${p.blobs[2]}, ${p.blobs[0]})` },
    });
    b.addEventListener("click", () => {
      S.form.palette = p.id;
      $$(".swatch", box).forEach(x => x.setAttribute("aria-checked", String(x === b)));
      $("#palName").textContent = "· " + p.name;
      renderStyles();
      changed();
    });
    box.append(b);
  }
  const cur = S.state.palettes.find(p => p.id === S.form.palette);
  $("#palName").textContent = cur ? "· " + cur.name : "";
}

/* ------------------------------------------------------------------ estimate */
let estSeq = 0;
const scheduleEstimate = debounce(runEstimate, 400);
async function runEstimate() {
  const f = readForm();
  const seq = ++estSeq;
  const local = parseLocal(f.script);
  if (!local.scenes) {
    $("#estText").textContent = "Write a script to see the estimated time";
    $("#estStages").innerHTML = "";
    return;
  }
  try {
    const e = await api("/api/estimate", f);
    if (seq !== estSeq) return;
    $("#cAudio").textContent = "≈ " + fmtClock(e.audio_seconds);
    $("#estText").textContent = `Estimated time ≈ ${fmtDur(e.total)} · about ${fmtClock(e.audio_seconds)} of video`;
    const st = e.stages || {};
    const items = [["Voice", st.voice], ["Timing", st.timing], ["Visuals", st.visuals || 0], ["Render", st.render], ["Finish", st.finish]]
      .map(([k, v]) => el("li", {}, k, el("b", { text: fmtDur(v) })));
    $("#estStages").replaceChildren(...items);
    if (e.cached_scenes > 0) {
      $("#estStages").append(el("li", { class: "est-cached", style: { gridColumn: "1 / -1" }, text: `${e.cached_scenes} of ${e.scenes} scene${e.scenes === 1 ? "" : "s"} already voiced: reused from the cache` }));
    }
  } catch (err) {
    if (seq === estSeq) $("#estText").textContent = "Couldn't estimate: " + err.message;
  }
}

/* ------------------------------------------------------------------ generate + job */
async function generate() {
  const f = readForm();
  if (!parseLocal(f.script).scenes) {
    toast("The script is empty. Write what the voice should say.", "err");
    $("#script").focus();
    return;
  }
  const eng = S.state.engines[f.engine];
  if (eng && eng.kind === "cloud" && !S.state.settings.sarvam_key_set) {
    toast("Sarvam needs an API key. Add it in Settings, or pick a local voice.", "err");
    openSettings("sKey");
    return;
  }
  const btn = $("#generateBtn");
  btn.disabled = true;
  try {
    const res = await api("/api/jobs", f);
    toast("Job started. You can keep editing while it renders.", "ok");
    showJob(res.job);
    $("#job").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  } catch (e) {
    toast(e.message, "err");
  } finally {
    btn.disabled = false;
  }
}

function showJob(job) {
  S.job = job;
  S.cancelConfirm = false;
  $("#job").hidden = false;
  renderJob(job);
  startPolling();
}
function startPolling() {
  clearTimeout(S.pollTimer);
  const tick = async () => {
    if (!S.job) return;
    try {
      const j = await api(`/api/jobs/${S.job.id}`);
      const wasActive = ["queued", "running"].includes(S.job.status);
      S.job = j;
      renderJob(j);
      updateQueueCount();
      if (["queued", "running"].includes(j.status)) {
        S.pollTimer = setTimeout(tick, 700);
      } else if (wasActive) {
        if (j.status === "done") { toast(`"${j.name}" is ready.`, "ok"); loadLibrary(); scheduleEstimate(); }
        else if (j.status === "failed") toast("The job stopped. See the error below.", "err");
        nextQueued();
      }
    } catch (e) {
      S.pollTimer = setTimeout(tick, 2000);
    }
  };
  S.pollTimer = setTimeout(tick, 300);
}
async function nextQueued() {
  try {
    const { jobs } = await api("/api/jobs");
    const next = jobs.filter(j => ["running", "queued"].includes(j.status)).sort((a, b) => a.created - b.created)[0];
    if (next) setTimeout(() => showJob(next), 1800);
  } catch (e) { /* ignore */ }
}
async function updateQueueCount() {
  try {
    const { jobs } = await api("/api/jobs");
    const q = jobs.filter(j => j.status === "queued" && (!S.job || j.id !== S.job.id)).length;
    $("#jobQueue").textContent = q ? `+${q} more queued` : "";
  } catch (e) { /* ignore */ }
}

const STATUS_TEXT = { queued: "Queued", running: "Running", done: "Done", failed: "Failed", cancelled: "Cancelled" };

function renderJob(j) {
  $("#jobName").textContent = j.name || "Untitled video";
  $("#jobName").title = j.name || "";
  const pill = $("#jobStatus");
  pill.textContent = STATUS_TEXT[j.status] || j.status;
  pill.className = "pill " + j.status;

  const active = j.status === "queued" || j.status === "running";
  $("#jobRunning").hidden = !(active || j.status === "failed" || j.status === "cancelled");
  $("#jobDone").hidden = j.status !== "done";
  $("#jobError").hidden = j.status !== "failed";
  if (j.status === "failed") {
    $("#jobErrorText").textContent = j.error || "Something went wrong.";
    $("#jobLogWrap").open = true;
  }

  // ETA line
  const eta = j.eta || {};
  const etaBox = $("#jobEta");
  if (j.status === "running" && eta.finish_at) {
    etaBox.replaceChildren(
      el("span", { class: "eta-main", text: `Finishes at ${fmtTime(eta.finish_at)}` }),
      el("span", { class: "eta-sub" }, el("b", { text: fmtDur(eta.remaining) }), " left · ", el("b", { text: fmtClock(eta.elapsed) }), " elapsed"));
  } else if (j.status === "queued") {
    const est = j.estimate && j.estimate.total;
    etaBox.replaceChildren(el("span", { class: "eta-main", text: "Waiting in the queue" }),
      est ? el("span", { class: "eta-sub" }, "will take about ", el("b", { text: fmtDur(est) })) : "");
  } else if (j.status === "cancelled") {
    etaBox.replaceChildren(el("span", { class: "eta-main", text: "Cancelled" }));
  } else if (j.status === "failed") {
    etaBox.replaceChildren(el("span", { class: "eta-main", text: "Stopped" }),
      eta.elapsed ? el("span", { class: "eta-sub" }, "after ", el("b", { text: fmtClock(eta.elapsed) })) : "");
  }
  const overall = j.status === "done" ? 1 : (eta.overall || 0);
  const bar = $("#jobBar");
  bar.firstElementChild.style.width = `${(overall * 100).toFixed(1)}%`;
  bar.setAttribute("aria-valuenow", String(Math.round(overall * 100)));

  // stepper
  const stages = eta.stages || [["voice", "Voice"], ["timing", "Timing"], ["render", "Render"], ["finish", "Finish"]]
    .map(([key, label]) => ({ key, label, state: "pending", fraction: 0, seconds: j.estimate && j.estimate.stages ? j.estimate.stages[key] : 0 }));
  $("#jobSteps").replaceChildren(...stages.map((s, i) => {
    const dot = el("span", { class: "dot" }, s.state === "done" ? icon("i-check") : String(i + 1));
    const time = s.state === "done" ? fmtDur(s.seconds) : s.state === "running" ? `${Math.round((s.fraction || 0) * 100)}%` : "~" + fmtDur(s.seconds);
    const li = el("li", { class: `step ${s.state}` },
      el("span", { class: "step-top" }, dot, s.label, el("span", { class: "s-time", text: time })));
    if (s.state === "running") {
      const b = el("div", { class: "bar", role: "progressbar", "aria-label": `${s.label} progress`, "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(Math.round((s.fraction || 0) * 100)) }, el("span"));
      b.firstElementChild.style.width = `${((s.fraction || 0) * 100).toFixed(1)}%`;
      li.append(b);
    }
    return li;
  }));
  $("#jobDetail").textContent = j.detail || "";

  // log
  const pre = $("#jobLog");
  const atBottom = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 30;
  const text = (j.log || []).join("\n");
  if (pre.textContent !== text) {
    pre.textContent = text;
    if (atBottom) pre.scrollTop = pre.scrollHeight;
  }

  // done
  if (j.status === "done") {
    const thumb = $("#jobThumb");
    const url = j.thumb_url ? `${j.thumb_url}${j.thumb_url.includes("?") ? "&" : "?"}t=${Math.round(j.finished || 0)}` : "";
    if (url && (!thumb.firstElementChild || thumb.firstElementChild.dataset.src !== url)) {
      const img = el("img", { src: url, alt: `Thumbnail of ${j.name}` });
      img.dataset.src = url;
      thumb.replaceChildren(img);
    } else if (!url) thumb.replaceChildren(icon("i-film"));
    const parts = [];
    if (j.duration) parts.push(`${fmtClock(j.duration)} video`);
    if (j.width && j.height) parts.push(`${j.width} × ${j.height} (${j.ratio})`);
    if (j.eta && j.eta.elapsed) parts.push(`made in ${fmtDur(j.eta.elapsed)}`);
    $("#doneMeta").textContent = parts.join(" · ");
  }
  renderJobActions(j);
}

function renderJobActions(j) {
  const box = $("#jobActions");
  const active = j.status === "queued" || j.status === "running";
  if (!active) {
    box.replaceChildren(j.status === "done" ? "" : el("button", { type: "button", class: "btn btn-soft btn-sm", onclick: hideJob }, icon("i-x"), "Close"));
    return;
  }
  if (S.cancelConfirm) {
    if (box.dataset.mode === "confirm") return;
    box.dataset.mode = "confirm";
    box.replaceChildren(
      el("span", { class: "small", text: "Cancel this job?" }),
      el("button", { type: "button", class: "btn btn-danger btn-sm", onclick: doCancel }, "Yes, cancel"),
      el("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => { S.cancelConfirm = false; renderJobActions(S.job); } }, "Keep going"));
    box.querySelector(".btn-danger").focus();
  } else {
    if (box.dataset.mode === "normal") return;
    box.dataset.mode = "normal";
    box.replaceChildren(el("button", { type: "button", class: "btn btn-danger btn-sm", onclick: () => { S.cancelConfirm = true; renderJobActions(S.job); } }, icon("i-x"), "Cancel"));
  }
}
function hideJob() {
  clearTimeout(S.pollTimer);
  S.job = null;
  $("#job").hidden = true;
  $("#jobActions").dataset.mode = "";
}
async function doCancel() {
  if (!S.job) return;
  try {
    await api(`/api/jobs/${S.job.id}/cancel`, {});
    toast("Cancelling…", "info", 2500);
  } catch (e) {
    toast(e.message, "err");
  }
  S.cancelConfirm = false;
  $("#jobActions").dataset.mode = "";
}
async function openPath(path, reveal = false) {
  if (!path) return;
  try { await api("/api/open", { path, reveal }); } catch (e) { toast(e.message, "err"); }
}

/* ------------------------------------------------------------------ library */
async function loadLibrary() {
  try {
    const { items } = await api("/api/library");
    renderLibrary(items || []);
  } catch (e) {
    $("#libCount").textContent = "";
  }
}
function renderLibrary(items) {
  const grid = $("#library");
  $("#libEmpty").hidden = items.length > 0;
  $("#libCount").textContent = items.length ? `${items.length} video${items.length === 1 ? "" : "s"}` : "";
  grid.replaceChildren(...items.map(it => {
    const th = el("div", { class: "vthumb" });
    if (it.thumb && it.thumb_url) th.append(el("img", { src: it.thumb_url, alt: "", loading: "lazy" }));
    else th.append(el("span", { class: "noimg" }, icon("i-film")));
    if (it.duration) th.append(el("span", { class: "dur", text: fmtClock(it.duration) }));
    const eng = S.state.engines[it.engine];
    return el("article", { class: "vcard" }, th,
      el("div", { class: "vbody" },
        el("div", { class: "vname", title: it.name, text: it.name || "Untitled" }),
        el("div", { class: "vmeta" },
          el("span", { class: "tag", text: it.ratio }),
          el("span", { text: `${(S.state.styles.find(s => s.id === it.style) || {}).name || it.style}` }),
          "·", el("span", { text: `${eng ? eng.name.split(" ")[0] : it.engine} ${it.voice || ""}` })),
        el("div", { class: "vmeta" }, el("span", { text: fmtAgo(it.created) })),
        el("div", { class: "vactions" },
          el("button", { type: "button", class: "btn btn-emerald btn-sm", "aria-label": `Play ${it.name}`, onclick: () => openPath(it.video) }, icon("i-play"), "Play"),
          el("button", { type: "button", class: "btn btn-soft btn-sm", "aria-label": `Show ${it.name} in its folder`, onclick: () => openPath(it.video, true) }, icon("i-folder"), "Folder"))));
  }));
}

/* ------------------------------------------------------------------ settings */
function openSettings(focusId) {
  const st = S.state.settings;
  $("#sKey").value = "";
  $("#sKey").type = "password";
  $("#sKey").placeholder = st.sarvam_key_set ? `Saved: ${st.sarvam_key_masked}  (type to replace)` : "Paste your key";
  $("#sKeyInfo").textContent = st.sarvam_key_set ? "A key is saved on this PC (outside the project folder)." : "Saved on this PC only (outside the project folder).";
  $("#sOut").value = st.output_dir || "";
  $("#sSe").value = st.speech_engine_dir || "";
  $("#sFf").value = st.ffmpeg || "";
  $("#sClaude").value = st.claude || "";
  $("#sModel").value = st.claude_model || "";
  $("#sEnc").value = st.encoder || "auto";
  $("#sEnc").querySelector('option[value="h264_nvenc"]').disabled = !S.state.nvenc;
  $$(".browse").forEach(b => { b.hidden = !S.state.windowed; });
  const dlg = $("#settings");
  if (!dlg.open) dlg.showModal();
  if (focusId) setTimeout(() => $("#" + focusId).focus(), 50);
}
async function saveSettings() {
  const st = S.state.settings;
  const changes = {};
  const key = $("#sKey").value.trim();
  if (key) changes.sarvam_api_key = key;
  if ($("#sOut").value.trim() !== (st.output_dir || "")) changes.output_dir = $("#sOut").value.trim();
  if ($("#sSe").value.trim() !== (st.speech_engine_dir || "")) changes.speech_engine_dir = $("#sSe").value.trim();
  if ($("#sFf").value.trim() !== (st.ffmpeg || "")) changes.ffmpeg = $("#sFf").value.trim();
  if ($("#sClaude").value.trim() !== (st.claude || "")) changes.claude = $("#sClaude").value.trim();
  if ($("#sModel").value !== (st.claude_model || "")) changes.claude_model = $("#sModel").value;
  if ($("#sEnc").value !== (st.encoder || "auto")) changes.encoder = $("#sEnc").value;
  if (!Object.keys(changes).length) { $("#settings").close(); return; }
  const btn = $("#settingsSave");
  btn.disabled = true;
  try {
    await api("/api/settings", changes);
    await reloadState();
    $("#settings").close();
    toast("Settings saved.", "ok");
  } catch (e) {
    toast(e.message, "err");
  } finally {
    btn.disabled = false;
  }
}
async function testKey() {
  const btn = $("#sKeyTest");
  btn.disabled = true;
  const old = btn.textContent;
  btn.textContent = "Testing…";
  try {
    const key = $("#sKey").value.trim();
    const r = await api("/api/sarvam/test", key ? { key } : {});
    toast(r.message || (r.ok ? "The key works." : "The key did not work."), r.ok ? "ok" : "err");
  } catch (e) {
    toast(e.message, "err");
  } finally {
    btn.disabled = false;
    btn.textContent = old;
  }
}
async function browse(btn) {
  try {
    const r = await api("/api/pick-folder", { title: btn.dataset.title });
    if (r.path) $("#" + btn.dataset.target).value = r.path;
  } catch (e) {
    toast(e.message, "err");
  }
}

/* ------------------------------------------------------------------ theme */
const THEMES = ["system", "light", "dark"];
function applyTheme(pref) {
  const dark = pref === "dark" || (pref === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
  document.documentElement.setAttribute("data-theme-pref", pref);
  const iconId = pref === "dark" ? "i-moon" : pref === "light" ? "i-sun" : "i-monitor";
  $("#themeIcon").firstElementChild.setAttribute("href", "#" + iconId);
  $("#themeLabel").textContent = pref[0].toUpperCase() + pref.slice(1);
  $("#themeBtn").setAttribute("aria-label", `Theme: ${pref}. Click to change.`);
}
function cycleTheme() {
  const cur = document.documentElement.getAttribute("data-theme-pref") || "system";
  const next = THEMES[(THEMES.indexOf(cur) + 1) % THEMES.length];
  applyTheme(next);
  try { localStorage.setItem("vs-theme", next); } catch (e) { /* ignore */ }
  api("/api/settings", { theme: next }).catch(() => {});
}

/* ------------------------------------------------------------------ boot */
async function reloadState() {
  const st = await api("/api/state");
  S.state = st;
  $("#sysStatus").hidden = !!st.ffmpeg_ok;
  $("#sysStatus").textContent = st.ffmpeg_ok ? "" : "FFmpeg not found: set it in Settings";
  renderEngines();
  renderVoicePanel();
}

function fillFormFromState() {
  const st = S.state;
  const last = st.settings.last || {};
  S.voiceByEngine = { ...(last.voice_by_engine || {}) };
  const f = { ...st.form_defaults };
  for (const k of Object.keys(st.form_defaults)) if (last[k] !== undefined && last[k] !== null) f[k] = last[k];
  if (!st.ratios.includes(f.ratio)) f.ratio = st.form_defaults.ratio;
  if (!st.engines[f.engine] || !st.engines[f.engine].available) {
    f.engine = Object.keys(st.engines).find(k => st.engines[k].available) || Object.keys(st.engines)[0];
  }
  S.form = f;
  S.voiceByEngine[f.engine] = f.voice;
  $("#script").value = f.script || "";
  $("#name").value = f.name || "";
  $("#handle").value = f.handle || "";
  $("#pace").value = f.pace;
  $("#paceOut").textContent = Number(f.pace).toFixed(2) + "×";
  $("#font").replaceChildren(...st.fonts.map(x => el("option", { value: x, text: x })));
  if (!st.fonts.includes(f.font)) f.font = st.fonts[0];
  $("#font").value = f.font;
}

async function boot() {
  try {
    await reloadState();
  } catch (e) {
    toast(e.message, "err", 0);
    return;
  }
  let pref = "system";
  try { pref = localStorage.getItem("vs-theme") || S.state.settings.theme || "system"; } catch (e) { pref = S.state.settings.theme || "system"; }
  applyTheme(THEMES.includes(pref) ? pref : "system");
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if ((document.documentElement.getAttribute("data-theme-pref") || "system") === "system") applyTheme("system");
  });

  fillFormFromState();
  renderRatios();
  renderSeg("quality", [720, 1080], "quality", v => `${v}p`);
  renderSeg("fps", [24, 30, 60], "fps", v => `${v}`);
  renderVisuals();
  renderEngines();
  renderVoicePanel();
  renderPalettes();
  renderStyles();
  updateCounters();
  updateSize();
  runEstimate();

  // events
  $("#script").addEventListener("input", changed);
  $("#name").addEventListener("input", changed);
  $("#handle").addEventListener("input", changed);
  $("#font").addEventListener("change", changed);
  $("#pace").addEventListener("input", () => { $("#paceOut").textContent = Number($("#pace").value).toFixed(2) + "×"; changed(); });
  $("#model").addEventListener("change", () => { S.form.model = $("#model").value; renderVoicePanel(); changed(); });
  $("#language").addEventListener("change", changed);
  $("#voice").addEventListener("change", () => { S.form.voice = $("#voice").value; changed(); });
  $("#voiceFilter").addEventListener("input", fillVoices);
  $("#previewBtn").addEventListener("click", previewVoice);
  $("#exampleBtn").addEventListener("click", () => {
    const ta = $("#script");
    if (ta.value.trim() && ta.value.trim() !== EXAMPLE.trim()) {
      ta.value = ta.value.replace(/\s*$/, "") + "\n\n" + EXAMPLE.split("\n").slice(2).join("\n");
    } else ta.value = EXAMPLE;
    changed();
    ta.focus();
  });
  $("#generateBtn").addEventListener("click", generate);
  document.addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); generate(); }
  });
  $("#themeBtn").addEventListener("click", cycleTheme);
  $("#settingsBtn").addEventListener("click", () => openSettings());
  $("#keyWarnBtn").addEventListener("click", () => openSettings("sKey"));
  $("#settingsSave").addEventListener("click", saveSettings);
  $("#sKeyTest").addEventListener("click", testKey);
  $("#sKeyShow").addEventListener("click", () => {
    const i = $("#sKey"), show = i.type === "password";
    i.type = show ? "text" : "password";
    $("#sKeyShow").setAttribute("aria-label", show ? "Hide the key" : "Show the key");
    $("#sKeyShow").replaceChildren(icon(show ? "i-eye-off" : "i-eye"));
  });
  $$(".browse").forEach(b => b.addEventListener("click", () => browse(b)));
  $("#playBtn").addEventListener("click", () => S.job && openPath(S.job.video));
  $("#revealBtn").addEventListener("click", () => S.job && openPath(S.job.video, true));
  $("#anotherBtn").addEventListener("click", () => { hideJob(); $("#script").focus(); window.scrollTo({ top: 0 }); });

  // resume a job that is still running (after a reload)
  try {
    const { jobs } = await api("/api/jobs");
    const active = (jobs || []).filter(j => ["running", "queued"].includes(j.status));
    const running = active.find(j => j.status === "running") || active.sort((a, b) => a.created - b.created)[0];
    if (running) showJob(running);
  } catch (e) { /* ignore */ }
  loadLibrary();
  watchRemote();
}

// ---------------------------------------------------------------- scripts sent from outside
// `python -m studio.send script.txt` hands a script to the open window; it is put into the form for you to
// see, then generated exactly as if Generate had been pressed.
function applyForm(f) {
  S.form = { ...S.form, ...f };
  if (f.engine && f.voice) S.voiceByEngine[f.engine] = f.voice;
  $("#script").value = S.form.script || "";
  $("#name").value = S.form.name || "";
  $("#handle").value = S.form.handle || "";
  $("#pace").value = S.form.pace;
  $("#paceOut").textContent = Number(S.form.pace).toFixed(2) + "×";
  if (S.state.fonts.includes(S.form.font)) $("#font").value = S.form.font;
  renderRatios();
  renderSeg("quality", [720, 1080], "quality", v => `${v}p`);
  renderSeg("fps", [24, 30, 60], "fps", v => `${v}`);
  renderVisuals();
  renderEngines();
  renderVoicePanel();
  if (f.voice && $("#voice")) { $("#voice").value = f.voice; S.form.voice = f.voice; }
  if (f.language && $("#language")) $("#language").value = f.language;
  renderPalettes();
  renderStyles();
  updateCounters();
  updateSize();
  runEstimate();
}
function watchRemote() {
  const tick = async () => {
    try {
      const busy = S.job && ["queued", "running"].includes(S.job.status);
      if (!busy) {
        const { form } = await api("/api/remote");
        if (form) {
          if (S.job) hideJob();
          window.scrollTo({ top: 0 });
          applyForm(form);
          const ta = $("#script");
          ta.classList.add("flash");
          toast("A script was sent to Video Studio. Starting it in 3 seconds…", "ok");
          setTimeout(() => { ta.classList.remove("flash"); generate(); }, 3000);
        }
      }
    } catch (e) { /* the server may be busy; try again */ }
    setTimeout(tick, 1500);
  };
  setTimeout(tick, 1500);
}

document.addEventListener("DOMContentLoaded", boot);
