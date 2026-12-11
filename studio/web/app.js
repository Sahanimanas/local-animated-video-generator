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
function visHint(v) {
  const mins = Number(S.state.settings.template_minutes || 0);
  if (v === "ai") return "Claude on this PC draws the explanation: a presenter and board for maths, the building or place for history, timed to every sentence. Several Claude agents draw chapters at once, and each chapter is recorded as soon as it is drawn."
    + (mins ? ` Videos of ${mins} minutes or more fill in scene templates instead, so they finish much sooner (Settings).` : "");
  if (v === "templates") return "Claude fills in ready-made, tested scene templates (chalkboard steps, number line, factor tree, building tour, summary card) in one go, with no checking rounds. The fastest AI scenes, made for long videos.";
  return "Animated captions only, in the style below. Fastest.";
}
const VIS_LABEL = { ai: "AI scenes", templates: "AI templates", style: "Text only" };
function renderVisuals() {
  const ok = S.state.claude_ok;
  if (!ok && S.form.visuals !== "style") S.form.visuals = "style";
  renderSeg("visuals", ["ai", "templates", "style"], "visuals", v => VIS_LABEL[v]);
  $$("#visuals button").slice(0, 2).forEach(b => { if (!ok) { b.disabled = true; b.title = "The claude CLI was not found (Settings)"; } });
  $("#visHint").textContent = ok ? visHint(S.form.visuals) : "AI scenes need Claude Code (the claude CLI) on this PC.";
  $("#styles").dataset.dim = S.form.visuals !== "style" ? "1" : "";
}

function renderSeg(id, values, key, label) {
  const box = $("#" + id);
  box.innerHTML = "";
  for (const v of values) {
    const b = el("button", { type: "button", role: "radio", "aria-checked": String(S.form[key] == v), text: label(v) });
    b.addEventListener("click", () => {
      S.form[key] = v;
      if (key === "visuals") { $("#visHint").textContent = visHint(v); $("#styles").dataset.dim = v !== "style" ? "1" : ""; }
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
    if (e.chapters > 1 || e.mode === "templates") {
      const how = e.mode === "templates" ? "Scene templates" : "Visuals";
      const agents = e.agents > 1 ? `${e.agents} Claude agents at a time` : "one Claude agent";
      $("#estStages").append(el("li", { class: "est-cached", style: { gridColumn: "1 / -1" }, text: `${how} in ${e.chapters} chapter${e.chapters === 1 ? "" : "s"}, ${agents}; each chapter is recorded as soon as it is drawn` }));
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
  const par = String(st.claude_parallel || 6);
  if (!$(`#sPar option[value="${par}"]`)) $("#sPar").append(new Option(par, par));
  $("#sPar").value = par;
  const tpl = String(st.template_minutes ?? 10);
  if (!$(`#sTpl option[value="${tpl}"]`)) $("#sTpl").append(new Option(`${tpl} minutes`, tpl));
  $("#sTpl").value = tpl;
  const sar = String(st.sarvam_parallel || 4);
  if (!$(`#sSarPar option[value="${sar}"]`)) $("#sSarPar").append(new Option(sar, sar));
  $("#sSarPar").value = sar;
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
  if (Number($("#sPar").value) !== (st.claude_parallel || 6)) changes.claude_parallel = Number($("#sPar").value);
  if (Number($("#sTpl").value) !== Number(st.template_minutes ?? 10)) changes.template_minutes = Number($("#sTpl").value);
  if (Number($("#sSarPar").value) !== (st.sarvam_parallel || 4)) changes.sarvam_parallel = Number($("#sSarPar").value);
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
  renderSeg("fps", [24, 25, 30, 60], "fps", v => `${v}`);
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
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      if (currentTab() === "write") startWrite(); else generate();
    }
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
  initTabs();
  initWriter();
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
  renderSeg("fps", [24, 25, 30, 60], "fps", v => `${v}`);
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
      const busy = (S.job && ["queued", "running"].includes(S.job.status)) || (W.job && wActive(W.job.status));
      if (!busy) {
        const { form, write } = await api("/api/remote");
        if (write) {
          activateTab("write");
          window.scrollTo({ top: 0 });
          W.sources = write.sources.map(s => ({ kind: s.kind, value: s.value }));
          const keep = ["topic", "audience", "language", "english_words", "engine", "style", "duration_s", "extra", "keep_examples"];
          for (const k of keep) if (write[k] !== undefined) W.brief[k] = write[k];
          W.engManual = true;
          $("#wTopic").value = W.brief.topic || "";
          $("#wAudience").value = W.brief.audience || "";
          $("#wExtra").value = W.brief.extra || "";
          $("#wExamples").checked = W.brief.keep_examples !== false;
          renderBrief();
          renderSources();
          updateWriteBtn();
          toast("Sources were sent to the Script Writer. Starting in 3 seconds…", "ok");
          setTimeout(startWrite, 3000);
        } else if (form) {
          activateTab("create");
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

/* ================================================================== app tabs */
const TABS = {
  create: { tab: "#tabCreate", panel: "#panelCreate", skip: "#script", skipText: "Skip to the script" },
  write: { tab: "#tabWrite", panel: "#panelWrite", skip: "#srcInput", skipText: "Skip to the sources" },
};
const TAB_ORDER = ["create", "write"];
function currentTab() { return $("#tabWrite").getAttribute("aria-selected") === "true" ? "write" : "create"; }
function activateTab(name, focus = false) {
  if (!TABS[name]) name = "create";
  for (const [k, t] of Object.entries(TABS)) {
    const on = k === name;
    $(t.tab).setAttribute("aria-selected", String(on));
    $(t.tab).tabIndex = on ? 0 : -1;
    $(t.panel).hidden = !on;
  }
  $("#skipLink").setAttribute("href", TABS[name].skip);
  $("#skipLink").textContent = TABS[name].skipText;
  LS.set("vs-tab", name);
  const hash = name === "write" ? "#write" : "";
  if (location.hash !== hash) history.replaceState(null, "", location.pathname + location.search + hash);
  if (focus) $(TABS[name].tab).focus();
}
function initTabs() {
  for (const name of TAB_ORDER) {
    const b = $(TABS[name].tab);
    b.addEventListener("click", () => activateTab(name));
    b.addEventListener("keydown", e => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
      e.preventDefault();
      let i = TAB_ORDER.indexOf(name);
      if (e.key === "Home") i = 0;
      else if (e.key === "End") i = TAB_ORDER.length - 1;
      else i = (i + (e.key === "ArrowRight" ? 1 : TAB_ORDER.length - 1)) % TAB_ORDER.length;
      activateTab(TAB_ORDER[i], true);
    });
  }
  const start = location.hash === "#write" ? "write" : LS.get("vs-tab", "create");
  activateTab(start);
  window.addEventListener("hashchange", () => { if (location.hash === "#write") activateTab("write"); });
}

/* ------------------------------------------------------------------ per-viewer storage (may be unavailable) */
const LS = {
  get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* full or blocked: fine */ } },
  del(k) { try { localStorage.removeItem(k); } catch (e) { /* ignore */ } },
};

/* ================================================================== write script */
const W = {
  st: null,             // GET /api/writer/state
  sources: [],          // [{kind, value, title?}]
  brief: {},
  engManual: false,     // the user chose "English words" themselves: stop auto-suggesting
  job: null, poll: null, cancelConfirm: false,
  result: null,
  subtab: "lint",
  showAllRemoved: false,
  lintSeq: 0,
};
const W_STAGES = [["sources", "Fetch sources"], ["clean", "Clean"], ["write", "Write"], ["tune", "Tune"], ["done", "Done"]];
const W_STYLES_FALLBACK = [
  { id: "educational", name: "Educational", hint: "Clear teacher voice, one idea per sentence, a recap at the end." },
  { id: "reel", name: "Reel", hint: "Hook first, very short sentences, one takeaway." },
  { id: "documentary", name: "Documentary", hint: "Calm, descriptive, factual." },
  { id: "storytelling", name: "Storytelling", hint: "Warm narrator, scene-setting, no invented events." },
  { id: "conversational", name: "Conversational", hint: "Like a friendly senior explaining to a friend." },
];
const W_LANGS = [["hinglish", "Hinglish"], ["hindi", "Hindi"], ["english", "English"]];
const W_ENG = [["devanagari", "Devanagari"], ["roman", "Roman"]];
const W_LENS = [60, 120, 180, 300, 480, 720];
const KIND_INFO = {
  youtube: { label: "YouTube", icon: "i-youtube" },
  url: { label: "Web page", icon: "i-globe" },
  file: { label: "File", icon: "i-file" },
  text: { label: "Text", icon: "i-clipboard" },
};
const ENG_HINT = {
  devanagari: "English terms are written as they are said (लिमिट, डेरिवेटिव). Reads best on Parler, Indic-TTS and Kokoro's Hindi voices.",
  roman: "English terms stay in Roman letters (limit, derivative). Suits Sarvam's Hinglish voices and English voices; captions are easier to read.",
};
const wActive = s => s === "queued" || s === "running";

function suggestedEnglishWords(engine) { return engine === "sarvam" ? "roman" : "devanagari"; }

function detectKind(raw) {
  const s = raw.trim();
  if (!s) return null;
  if (/^(https?:\/\/)?((www|m|music)\.)?(youtube\.com|youtu\.be)\//i.test(s)) return "youtube";
  if (/^https?:\/\/\S+$/i.test(s) || /^www\.[^\s.]+\.\S+$/i.test(s)) return "url";
  if (/^[a-z]:[\\/]/i.test(s) || s.startsWith("\\\\")) return "file";
  if (s.length > 120 || s.includes("\n")) return "text";
  return null;
}
function sourceLabel(src) {
  const v = src.value || "";
  if (src.kind === "text") {
    const first = v.replace(/\s+/g, " ").trim().slice(0, 70);
    return { title: src.title || first || "Pasted text", sub: `${v.length.toLocaleString()} characters` };
  }
  if (src.kind === "file") {
    const name = v.split(/[\\/]/).pop();
    return { title: src.title || name, sub: v };
  }
  try {
    const u = new URL(/^https?:/i.test(v) ? v : "https://" + v);
    if (src.kind === "youtube") return { title: src.title || "YouTube video", sub: u.host + u.pathname + u.search };
    return { title: src.title || u.host.replace(/^www\./, ""), sub: u.pathname + u.search };
  } catch (e) {
    return { title: src.title || v, sub: "" };
  }
}

/* ------------------------------------------------------------------ sources */
function addSource(src) {
  if (src.kind !== "text" && W.sources.some(s => s.kind === src.kind && s.value === src.value)) {
    toast("That source is already in the list.", "info", 2500);
    return false;
  }
  W.sources.push(src);
  renderSources();
  wChanged();
  return true;
}
function addFromInput() {
  const inp = $("#srcInput");
  let v = inp.value.trim();
  const kind = detectKind(v);
  if (!kind) {
    toast("Paste a YouTube or web page link (https://…), or use Paste transcript for text.", "err");
    inp.focus();
    return;
  }
  if (kind === "url" && !/^https?:/i.test(v)) v = "https://" + v;
  if (addSource({ kind, value: v })) { inp.value = ""; updateDetect(); }
}
function updateDetect() {
  const kind = detectKind($("#srcInput").value);
  const info = kind ? KIND_INFO[kind] : null;
  $("#srcKindIcon").firstElementChild.setAttribute("href", "#" + (info ? info.icon : "i-globe"));
  $("#srcDetect").textContent = !kind ? "" :
    kind === "youtube" ? "YouTube video: its subtitles are used, or the audio is transcribed if it has none." :
    kind === "url" ? "Web page: its text is read." :
    kind === "file" ? "A file on this PC (PDF or text)." :
    "This looks like text: it will be added as a pasted transcript.";
}
function renderSources() {
  const list = $("#srcList");
  list.replaceChildren(...W.sources.map((src, i) => {
    const info = KIND_INFO[src.kind] || KIND_INFO.text;
    const lab = sourceLabel(src);
    return el("li", { class: "src-row" },
      el("span", { class: `kind k-${src.kind}` }, icon(info.icon), info.label),
      el("span", { class: "src-main" }, el("span", { class: "src-title", text: lab.title, title: lab.title }),
        lab.sub ? el("span", { class: "src-sub", text: lab.sub, title: lab.sub }) : ""),
      el("button", { type: "button", class: "btn btn-ghost btn-icon", "aria-label": `Remove source: ${lab.title}`,
        onclick: () => { W.sources.splice(i, 1); renderSources(); wChanged(); } }, icon("i-trash")));
  }));
}
async function pickFile() {
  try {
    const r = await api("/api/pick-file", { title: "Choose a source file (PDF or text)", kind: "any" });
    if (r.path) addSource({ kind: "file", value: r.path });
  } catch (e) { toast(e.message, "err"); }
}
async function dropFiles(files) {
  for (const f of files) {
    const ext = (f.name.split(".").pop() || "").toLowerCase();
    if (["txt", "md", "srt", "vtt", "text"].includes(ext)) {
      try {
        const text = await f.text();
        if (text.trim()) addSource({ kind: "text", value: text, title: f.name });
      } catch (e) { toast(`Could not read ${f.name}.`, "err"); }
    } else if (ext === "pdf") {
      toast(S.state && S.state.windowed ? `PDFs: use "Add file…" so the writer can open ${f.name} itself.`
        : "PDFs need the app window (Add file…). In the browser, paste the text instead.", "err");
    } else {
      toast(`${f.name}: only .txt, .md, .srt and .vtt files can be dropped.`, "err");
    }
  }
}

/* ------------------------------------------------------------------ brief */
function segRadio(sel, items, current, onPick, opts = {}) {
  const box = $(sel);
  box.replaceChildren(...items.map(([v, label]) => {
    const b = el("button", { type: "button", role: "radio", "aria-checked": String(current === v), text: label,
      disabled: opts.disabled ? true : undefined, tabindex: current === v ? "0" : "-1" });
    b.addEventListener("click", () => onPick(v));
    b.addEventListener("keydown", e => {
      if (!["ArrowRight", "ArrowLeft"].includes(e.key)) return;
      e.preventDefault();
      const all = $$("button", box), i = all.indexOf(b);
      const next = all[(i + (e.key === "ArrowRight" ? 1 : all.length - 1)) % all.length];
      next.click(); next.focus();
    });
    return b;
  }));
}
function renderBrief() {
  const b = W.brief;
  segRadio("#wLang", W_LANGS, b.language, v => {
    b.language = v;
    if (v === "english") b.english_words = "roman";
    else if (!W.engManual) b.english_words = suggestedEnglishWords(b.engine);
    renderBrief(); wChanged();
  });
  const english = b.language === "english";
  segRadio("#wEng", W_ENG, b.english_words, v => { b.english_words = v; W.engManual = true; renderBrief(); wChanged(); }, { disabled: english });
  const sug = suggestedEnglishWords(b.engine);
  const engName = (S.state.engines[b.engine] || {}).name || b.engine;
  const hint = $("#wEngHint");
  if (english) hint.textContent = "English scripts are written in Roman letters.";
  else {
    hint.replaceChildren(ENG_HINT[b.english_words] + " ");
    if (b.english_words !== sug) {
      hint.append(el("button", { type: "button", class: "linklike", onclick: () => { b.english_words = sug; W.engManual = false; renderBrief(); wChanged(); } },
        `Suggested for ${engName}: ${sug === "roman" ? "Roman" : "Devanagari"}`));
    }
  }
  // voice it is tuned for
  const sel = $("#wEngine");
  if (!sel.options.length) {
    for (const [id, e] of Object.entries(S.state.engines)) {
      sel.append(el("option", { value: id, text: e.available ? e.name : `${e.name} (not set up)` }));
    }
  }
  sel.value = b.engine;
  const tuning = (W.st && W.st.engines_tuning && W.st.engines_tuning[b.engine]) || (S.state.engines[b.engine] || {}).note || "";
  $("#wEngineNote").textContent = tuning;
  // style cards
  const styles = (W.st && W.st.styles && W.st.styles.length) ? W.st.styles : W_STYLES_FALLBACK;
  if (!styles.some(s => s.id === b.style)) b.style = styles[0].id;
  const box = $("#wStyles");
  box.replaceChildren(...styles.map(s => {
    const on = s.id === b.style;
    const btn = el("button", { type: "button", class: "wstyle", role: "radio", "aria-checked": String(on), tabindex: on ? "0" : "-1" },
      el("span", { class: "ws-name", text: s.name }), el("span", { class: "ws-hint", text: s.hint || "" }));
    btn.addEventListener("click", () => { b.style = s.id; renderBrief(); wChanged(); $(`#wStyles [aria-checked="true"]`).focus(); });
    btn.addEventListener("keydown", e => {
      if (!["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp"].includes(e.key)) return;
      e.preventDefault();
      const i = styles.findIndex(x => x.id === b.style);
      const n = styles[(i + (["ArrowRight", "ArrowDown"].includes(e.key) ? 1 : styles.length - 1)) % styles.length];
      b.style = n.id; renderBrief(); wChanged(); $(`#wStyles [aria-checked="true"]`).focus();
    });
    return btn;
  }));
  // length
  const lens = W_LENS.map(s => [s, `${s / 60} min`]).concat([["custom", "Custom"]]);
  const cur = b.len_custom ? "custom" : b.duration_s;
  segRadio("#wLen", lens, cur, v => {
    if (v === "custom") { b.len_custom = true; b.duration_s = Math.round(Number($("#wLenCustom").value || 4) * 60); }
    else { b.len_custom = false; b.duration_s = v; }
    renderBrief(); wChanged();
  });
  $("#wLenCustomRow").hidden = !b.len_custom;
  if (b.len_custom) $("#wLenCustom").value = String(Math.round(b.duration_s / 30) / 2);
}
function readBriefInputs() {
  const b = W.brief;
  b.topic = $("#wTopic").value.trim();
  b.audience = $("#wAudience").value.trim();
  b.extra = $("#wExtra").value.trim();
  b.keep_examples = $("#wExamples").checked;
}
function writeReason() {
  if (W.st && W.st.claude_ok === false) return "The writer needs Claude Code (the claude CLI): set it in Settings";
  if (W.job && wActive(W.job.status)) return "A script is being written";
  if (!W.sources.length) return "Add at least one source";
  if (!W.brief.topic) return "Write the topic or chapter";
  return "";
}
function writerEstimate() {
  let s = 20;
  for (const src of W.sources) s += src.kind === "youtube" ? 35 : src.kind === "url" ? 10 : src.kind === "file" ? 12 : 2;
  return s + 60 + (W.brief.duration_s || 180) * 0.35 + 20;
}
function updateWriteBtn() {
  const reason = writeReason();
  $("#writeBtn").disabled = !!reason;
  const est = $("#wEst");
  if (reason) { est.textContent = reason; return; }
  const yt = W.sources.some(s => s.kind === "youtube");
  est.textContent = `Takes about ${fmtDur(writerEstimate())}` + (yt ? " · longer if a video has no subtitles and must be transcribed" : "");
}
const saveBriefLater = debounce(() => LS.set("vs-writer-brief", { brief: W.brief, sources: W.sources, engManual: W.engManual }), 300);
function wChanged() {
  readBriefInputs();
  updateWriteBtn();
  saveBriefLater();
}
function renderWriterWarnings() {
  const st = W.st, lines = [];
  if (!st) lines.push("The script writer is not available from this server yet: restart Video Studio after updating it.");
  else {
    if (!st.claude_ok) lines.push("Claude Code (the claude CLI) was not found. The writer needs it: set its path in Settings.");
    if (!st.ytdlp) lines.push("YouTube links need yt-dlp, which is not installed in the app's Python.");
    if (st.ytdlp && !st.whisper) lines.push("Videos without subtitles cannot be transcribed: faster-whisper was not found in the speech engine.");
  }
  $("#wWarn").hidden = !lines.length;
  $("#wWarnText").textContent = lines.join(" ");
}

/* ------------------------------------------------------------------ the writer job */
async function startWrite() {
  readBriefInputs();
  const reason = writeReason();
  if (reason) { toast(reason + ".", "err"); return; }
  const b = W.brief;
  const body = {
    sources: W.sources.map(s => ({ kind: s.kind, value: s.value })),
    topic: b.topic, audience: b.audience || "students", language: b.language, english_words: b.english_words,
    engine: b.engine, style: b.style, duration_s: b.duration_s, extra: b.extra, keep_examples: b.keep_examples,
  };
  $("#writeBtn").disabled = true;
  try {
    const r = await api("/api/write", body);
    const job = r.job || (r.id ? { status: "queued", ...r } : null);
    if (!job || !job.id) throw new Error("The server did not start a writer job.");
    W.job = job;
    W.cancelConfirm = false;
    LS.set("vs-writer-job", job.id);
    renderWJob(job);
    startWPoll();
    toast("Writing the script. You can keep working in Create video meanwhile.", "ok");
    $("#wCard").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  } catch (e) {
    toast(e.message, "err");
  } finally {
    updateWriteBtn();
  }
}
function startWPoll() {
  clearTimeout(W.poll);
  const tick = async () => {
    if (!W.job) return;
    try {
      const j = await api(`/api/write/${W.job.id}`);
      W.job = j;
      renderWJob(j);
      if (wActive(j.status)) { W.poll = setTimeout(tick, 800); return; }
      LS.del("vs-writer-job");
      if (j.status === "done" && j.result) {
        setResult(j.result);
        toast("The script is ready. Check the Pronunciation and Removed tabs, then use it.", "ok");
      } else if (j.status === "failed") toast("The writer stopped. See the error below.", "err");
      updateWriteBtn();
    } catch (e) {
      if (/not found|No such|404/i.test(e.message)) { LS.del("vs-writer-job"); W.job = null; showWView(); updateWriteBtn(); return; }
      W.poll = setTimeout(tick, 2000);
    }
  };
  W.poll = setTimeout(tick, 250);
}
function showWView() {
  const j = W.job;
  const running = j && (wActive(j.status) || j.status === "failed" || j.status === "cancelled");
  $("#wRunning").hidden = !running;
  $("#wLogWrap").hidden = !running;
  $("#wError").hidden = !(j && j.status === "failed");
  $("#wDone").hidden = running || !W.result;
  $("#wEmpty").hidden = running || !!W.result;
  $("#wStatus").hidden = !j;
  if (!j) renderWActions();
}
function renderWJob(j) {
  showWView();
  const pill = $("#wStatus");
  pill.textContent = STATUS_TEXT[j.status] || j.status;
  pill.className = "pill " + j.status;
  if (j.status === "failed") { $("#wErrorText").textContent = j.error || "Something went wrong."; $("#wLogWrap").open = true; }
  const eta = j.eta || {};
  const box = $("#wEta");
  if (j.status === "running" && eta.finish_at) {
    box.replaceChildren(
      el("span", { class: "eta-main", text: `Ready at ${fmtTime(eta.finish_at)}` }),
      el("span", { class: "eta-sub" }, el("b", { text: fmtDur(eta.remaining) }), " left · ", el("b", { text: fmtClock(eta.elapsed) }), " elapsed"));
  } else if (j.status === "queued" || (j.status === "running" && !eta.finish_at)) {
    box.replaceChildren(el("span", { class: "eta-main", text: j.status === "queued" ? "Waiting to start" : "Starting…" }));
  } else if (j.status === "cancelled") {
    box.replaceChildren(el("span", { class: "eta-main", text: "Cancelled" }));
  } else if (j.status === "failed") {
    box.replaceChildren(el("span", { class: "eta-main", text: "Stopped" }),
      eta.elapsed ? el("span", { class: "eta-sub" }, "after ", el("b", { text: fmtClock(eta.elapsed) })) : "");
  }
  const overall = j.status === "done" ? 1 : (eta.overall || 0);
  $("#wBar").firstElementChild.style.width = `${(overall * 100).toFixed(1)}%`;
  $("#wBar").setAttribute("aria-valuenow", String(Math.round(overall * 100)));
  const stages = (eta.stages && eta.stages.length) ? eta.stages
    : W_STAGES.map(([key, label]) => ({ key, label, state: "pending", fraction: 0, seconds: 0 }));
  $("#wSteps").replaceChildren(...stages.map((s, i) => {
    const dot = el("span", { class: "dot" }, s.state === "done" ? icon("i-check") : String(i + 1));
    const time = s.state === "done" ? fmtDur(s.seconds) : s.state === "running" ? `${Math.round((s.fraction || 0) * 100)}%` : (s.seconds ? "~" + fmtDur(s.seconds) : "");
    const li = el("li", { class: `step ${s.state}` }, el("span", { class: "step-top" }, dot, s.label, el("span", { class: "s-time", text: time })));
    if (s.state === "running") {
      const bar = el("div", { class: "bar", role: "progressbar", "aria-label": `${s.label} progress`, "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(Math.round((s.fraction || 0) * 100)) }, el("span"));
      bar.firstElementChild.style.width = `${((s.fraction || 0) * 100).toFixed(1)}%`;
      li.append(bar);
    }
    return li;
  }));
  $("#wDetail").textContent = j.detail || "";
  const pre = $("#wLog");
  const atBottom = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 30;
  const text = (j.log || []).join("\n");
  if (pre.textContent !== text) { pre.textContent = text; if (atBottom) pre.scrollTop = pre.scrollHeight; }
  renderWActions();
}
function renderWActions() {
  const box = $("#wActions");
  const j = W.job;
  if (!j || !wActive(j.status)) {
    box.dataset.mode = "idle";
    box.replaceChildren(j && (j.status === "failed" || j.status === "cancelled")
      ? el("span", { class: "btn-row" },
          el("button", { type: "button", class: "btn btn-violet btn-sm", onclick: startWrite }, icon("i-refresh"), "Try again"),
          el("button", { type: "button", class: "btn btn-soft btn-sm", onclick: closeWJob }, icon("i-x"), "Close"))
      : "");
    return;
  }
  if (W.cancelConfirm) {
    if (box.dataset.mode === "confirm") return;
    box.dataset.mode = "confirm";
    box.replaceChildren(
      el("span", { class: "small", text: "Stop writing?" }),
      el("button", { type: "button", class: "btn btn-danger btn-sm", onclick: doWCancel }, "Yes, stop"),
      el("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => { W.cancelConfirm = false; renderWActions(); } }, "Keep going"));
    box.querySelector(".btn-danger").focus();
  } else {
    if (box.dataset.mode === "normal") return;
    box.dataset.mode = "normal";
    box.replaceChildren(el("button", { type: "button", class: "btn btn-danger btn-sm", onclick: () => { W.cancelConfirm = true; renderWActions(); } }, icon("i-x"), "Cancel"));
  }
}
async function doWCancel() {
  if (!W.job) return;
  try { await api(`/api/write/${W.job.id}/cancel`, {}); toast("Stopping…", "info", 2500); } catch (e) { toast(e.message, "err"); }
  W.cancelConfirm = false;
  $("#wActions").dataset.mode = "";
}
function closeWJob() {
  clearTimeout(W.poll);
  W.job = null;
  $("#wActions").dataset.mode = "";
  showWView();
  updateWriteBtn();
}

/* ------------------------------------------------------------------ the result: editor + reports */
function setResult(res, opts = {}) {
  W.result = { script: "", title: "", lint: [], removed: [], notes: [], sources: [], ...res };
  LS.set("vs-writer-result", W.result);
  $("#wScript").value = W.result.script || "";
  $("#wTitle").textContent = W.result.title ? `Script: ${W.result.title}` : "Script";
  $("#wSaveRow").hidden = true;
  $("#wSavedPath").textContent = opts.savedPath ? `Saved: ${opts.savedPath}` : "";
  // the fetched titles make the source rows clearer
  for (const info of W.result.sources || []) {
    const s = W.sources.find(x => x.kind === info.kind && x.value === info.value);
    if (s && info.title) s.title = info.title;
  }
  renderSources();
  saveBriefLater();
  W.showAllRemoved = false;
  showWView();
  renderResultPanels();
  updateWCounters();
}
function updateWCounters() {
  const r = W.result || {};
  const text = $("#wScript").value;
  const c = parseLocal(text);
  $("#wcScenes").textContent = c.scenes;
  $("#wcChars").textContent = (r.chars != null ? r.chars : c.chars).toLocaleString();
  const secs = r.estimated_seconds != null ? r.estimated_seconds : c.chars / 14;
  $("#wcDur").textContent = c.scenes ? "~" + fmtClock(secs) : "—";
  const issues = (r.lint || []).filter(x => x.level === "error" || x.level === "warn").length;
  $("#wcIssues").textContent = String(issues);
}
const LEVELS = [["error", "Must fix"], ["warn", "Should check"], ["info", "Tips"]];
function renderResultPanels() {
  const r = W.result || {};
  const lint = r.lint || [], removed = r.removed || [], notes = r.notes || [], srcs = r.sources || [];
  // counts
  const nErr = lint.filter(x => x.level === "error").length, nWarn = lint.filter(x => x.level === "warn").length;
  $("#nLint").textContent = String(lint.length);
  $("#nLint").className = "count" + (nErr ? " bad" : nWarn ? " warn" : "");
  $("#nRemoved").textContent = String(removed.length);
  $("#nNotes").textContent = String(notes.length);
  $("#nSources").textContent = String(srcs.length);
  // pronunciation
  const lp = $("#spLint");
  if (!lint.length) lp.replaceChildren(el("p", { class: "empty-sm", text: "No pronunciation problems found: numbers, symbols and long sentences look fine for the voice." }));
  else {
    const parts = [];
    for (const [lvl, label] of LEVELS) {
      const items = lint.filter(x => (x.level || "info") === lvl);
      if (!items.length) continue;
      parts.push(el("h3", { class: "lint-group" }, el("span", { class: `lvl ${lvl}`, "aria-hidden": "true" }), `${label} (${items.length})`));
      parts.push(el("ul", { class: "lint-list" }, ...items.map(it => {
        // studio/ttslint.py numbers scenes and sentences from 1
        const where = it.scene != null ? `Scene ${it.scene}` + (it.sentence != null ? ` · ${it.sentence}` : "") : "Whole script";
        return el("li", {}, el("button", { type: "button", class: "lint-item", title: "Select this sentence in the script",
          onclick: () => selectSentence(it.scene, it.sentence) },
          el("span", { class: `lvl ${lvl}`, "aria-hidden": "true" }),
          el("span", { class: "lint-where", text: where }),
          el("span", { class: "lint-msg" }, it.msg || "",
            it.excerpt ? el("span", { class: "lint-excerpt", text: it.excerpt }) : "",
            it.code ? el("span", { class: "lint-code", text: it.code }) : "")));
      })));
    }
    lp.replaceChildren(...parts);
  }
  // removed from the source
  const rp = $("#spRemoved");
  if (!removed.length) rp.replaceChildren(el("p", { class: "empty-sm", text: "Nothing was taken out of the sources." }));
  else {
    const shown = W.showAllRemoved ? removed : removed.slice(0, 150);
    const kids = [el("p", { class: "muted small", text: "These lines were taken out of the sources (greetings, attendance, channel plugs, off-topic talk). Check that nothing important went." }),
      el("ul", { class: "rm-list" }, ...shown.map(x => el("li", { class: "rm-item" },
        el("span", { class: "rm-text", text: x.text || "" }), x.reason ? el("span", { class: "reason", text: x.reason }) : "")))];
    if (shown.length < removed.length) {
      kids.push(el("button", { type: "button", class: "btn btn-soft btn-sm more-btn", onclick: () => { W.showAllRemoved = true; renderResultPanels(); } },
        `Show all ${removed.length.toLocaleString()}`));
    }
    rp.replaceChildren(...kids);
  }
  // notes
  $("#spNotes").replaceChildren(notes.length
    ? el("ul", { class: "note-list" }, ...notes.map(n => el("li", { text: typeof n === "string" ? n : (n.msg || JSON.stringify(n)) })))
    : el("p", { class: "empty-sm", text: "No notes from the writer." }));
  // sources
  $("#spSources").replaceChildren(srcs.length
    ? el("ul", { class: "srcinfo-list" }, ...srcs.map(s => {
        const info = KIND_INFO[s.kind] || KIND_INFO.text;
        const lab = sourceLabel(s);
        return el("li", {}, el("span", { class: `kind k-${s.kind}` }, icon(info.icon), info.label),
          el("span", { class: "src-main" }, el("span", { class: "src-title", text: s.title || lab.title, title: s.title || lab.title }),
            el("span", { class: "src-sub", text: s.kind === "text" ? "" : (s.value || "") })),
          s.method ? el("span", { class: "method", text: s.method }) : "",
          s.chars != null ? el("span", { class: "muted small", text: `${Number(s.chars).toLocaleString()} chars` }) : "");
      }))
    : el("p", { class: "empty-sm", text: "Sources show here after a script is written." }));
  selectSubtab(W.subtab, false);
}
function selectSubtab(name, focus = true) {
  W.subtab = name;
  const map = { lint: ["#stLint", "#spLint"], removed: ["#stRemoved", "#spRemoved"], notes: ["#stNotes", "#spNotes"], sources: ["#stSources", "#spSources"] };
  for (const [k, [t, p]] of Object.entries(map)) {
    const on = k === name;
    $(t).setAttribute("aria-selected", String(on));
    $(t).tabIndex = on ? 0 : -1;
    $(p).hidden = !on;
  }
  if (focus) $(map[name][0]).focus();
}

/* where each scene and sentence sits in the editor (scenes as studio/script.py splits them) */
function sceneSpans(raw) {
  const spans = [];
  let para = null, offset = 0, titleSeen = false;
  for (const line of raw.split("\n")) {
    const start = offset, end = offset + line.length;
    offset = end + 1;
    const s = line.trim();
    const isTitle = s.startsWith("# ") && !titleSeen && !spans.length && !para;
    if (isTitle || s.startsWith("## ") || !s) {
      if (para) { spans.push(para); para = null; }
      if (isTitle) titleSeen = true;
      continue;
    }
    if (!para) para = { start: start + (line.length - line.trimStart().length), end };
    else para.end = end;
  }
  if (para) spans.push(para);
  return spans;
}
function sentenceSpans(text) {
  const out = [], re = /[.!?।॥]+["'”’)\]]*(?=\s|$)/g;
  let start = 0, m;
  while ((m = re.exec(text))) {
    const end = m.index + m[0].length, seg = text.slice(start, end);
    if (seg.trim()) out.push([start + seg.length - seg.trimStart().length, end]);
    start = end;
  }
  const rest = text.slice(start);
  if (rest.trim()) out.push([start + rest.length - rest.trimStart().length, text.length]);
  return out;
}
function selectSentence(scene, sentence) {  // 1-based, as studio/ttslint.py reports them
  const ta = $("#wScript"), raw = ta.value;
  if (scene == null) { ta.focus(); return; }
  const spans = sceneSpans(raw);
  const p = spans[Math.max(0, Math.min(spans.length - 1, Number(scene) - 1))];
  if (!p) { ta.focus(); return; }
  let a = p.start, b = p.end;
  if (sentence != null) {
    const ss = sentenceSpans(raw.slice(p.start, p.end));
    const s = ss[Math.max(0, Math.min(ss.length - 1, Number(sentence) - 1))];
    if (s) { a = p.start + s[0]; b = p.start + s[1]; }
  }
  ta.focus();
  ta.setSelectionRange(a, b);
  const line = raw.slice(0, a).split("\n").length - 1;
  const lh = parseFloat(getComputedStyle(ta).lineHeight) || 26;
  ta.scrollTop = Math.max(0, (line - 2) * lh);
  ta.scrollIntoView({ block: "nearest", behavior: "auto" });
}

const relint = debounce(async () => {
  if (!W.result) return;
  const seq = ++W.lintSeq;
  const script = $("#wScript").value;
  const b = W.brief;
  try {
    const r = await api("/api/write/lint", { script, language: b.language, english_words: b.english_words, engine: b.engine });
    if (seq !== W.lintSeq) return;
    W.result.lint = r.lint || [];
    if (r.chars != null) W.result.chars = r.chars;
    if (r.estimated_seconds != null) W.result.estimated_seconds = r.estimated_seconds;
    LS.set("vs-writer-result", W.result);
    renderResultPanels();
    updateWCounters();
  } catch (e) { /* the server may be busy: the next edit tries again */ }
}, 500);
function onEditorInput() {
  if (!W.result) return;
  W.result.script = $("#wScript").value;
  W.result.chars = null;
  W.result.estimated_seconds = null;
  updateWCounters();
  saveResultLater();
  relint();
}
const saveResultLater = debounce(() => { if (W.result) LS.set("vs-writer-result", W.result); }, 600);

function useInCreate() {
  const text = $("#wScript").value.trim();
  if (!text) { toast("The script is empty.", "err"); return; }
  activateTab("create");
  const ta = $("#script");
  ta.value = text + "\n";
  changed();
  window.scrollTo({ top: 0 });
  ta.classList.add("flash");
  setTimeout(() => ta.classList.remove("flash"), 1600);
  ta.focus();
  toast("The script is in Create video. Pick the format and voice, then press Generate video.", "ok");
}
function fileName(s) {
  return (s || "script").replace(/[<>:"/\\|?*\u0000-\u001f]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 70) || "script";
}
function openSave() {
  $("#wSaveRow").hidden = false;
  const inp = $("#wSaveName");
  inp.value = fileName(W.brief.topic || (W.result && W.result.title) || "script");
  inp.focus();
  inp.select();
}
async function doSave() {
  const name = fileName($("#wSaveName").value);
  const script = $("#wScript").value;
  if (!script.trim()) { toast("The script is empty.", "err"); return; }
  try {
    const r = await api("/api/write/save", { script, name });
    $("#wSaveRow").hidden = true;
    $("#wSavedPath").textContent = r.path ? `Saved: ${r.path}` : "Saved.";
    toast("Script saved.", "ok");
    loadSaved();
  } catch (e) { toast(e.message, "err"); }
}
async function copyScript() {
  const text = $("#wScript").value;
  try {
    await navigator.clipboard.writeText(text);
    toast("Copied to the clipboard.", "ok", 2500);
  } catch (e) {
    const ta = $("#wScript");
    ta.focus(); ta.select();
    try { document.execCommand("copy"); toast("Copied to the clipboard.", "ok", 2500); }
    catch (e2) { toast("Could not copy: select the text and press Ctrl+C.", "err"); }
  }
}

/* ------------------------------------------------------------------ saved scripts */
async function loadSaved() {
  try {
    const { items } = await api("/api/scripts");
    renderSaved(items || []);
  } catch (e) { renderSaved([]); }
}
function renderSaved(items) {
  $("#savedEmpty").hidden = items.length > 0;
  $("#savedList").replaceChildren(...items.map(it => el("li", {},
    el("span", { class: "src-main" }, el("span", { class: "src-title", text: it.name, title: it.path || it.name }),
      el("span", { class: "src-sub", text: [it.chars != null ? `${Number(it.chars).toLocaleString()} chars` : "", fmtAgo(it.modified)].filter(Boolean).join(" · ") })),
    el("button", { type: "button", class: "btn btn-soft btn-sm", "aria-label": `Open ${it.name}`, onclick: () => openSaved(it) }, "Open"))));
}
async function openSaved(it) {
  try {
    const { script } = await api("/api/scripts/read", { path: it.path });
    setResult({ script: script || "", title: it.name, lint: [], removed: [], notes: [], sources: [] }, { savedPath: it.path });
    selectSubtab("lint", false);
    relint();
    toast(`Opened ${it.name}.`, "ok", 2500);
  } catch (e) { toast(e.message, "err"); }
}

/* ------------------------------------------------------------------ init */
async function initWriter() {
  // brief and sources from the last visit
  const saved = LS.get("vs-writer-brief", null);
  W.brief = {
    topic: "", audience: "Class 11 students", language: "hinglish", english_words: "", engine: S.form.engine || "sarvam",
    style: "educational", duration_s: 180, len_custom: false, extra: "", keep_examples: true,
    ...(saved && saved.brief ? saved.brief : {}),
  };
  if (saved && Array.isArray(saved.sources)) W.sources = saved.sources.filter(s => s && KIND_INFO[s.kind] && s.value);
  W.engManual = !!(saved && saved.engManual);
  if (!S.state.engines[W.brief.engine]) W.brief.engine = S.form.engine || Object.keys(S.state.engines)[0];
  if (!W.brief.english_words) W.brief.english_words = W.brief.language === "english" ? "roman" : suggestedEnglishWords(W.brief.engine);
  $("#wTopic").value = W.brief.topic || "";
  $("#wAudience").value = W.brief.audience || "";
  $("#wExtra").value = W.brief.extra || "";
  $("#wExamples").checked = W.brief.keep_examples !== false;
  $("#srcFileBtn").hidden = !S.state.windowed;
  $("#dropPdf").hidden = !S.state.windowed;

  try { W.st = await api("/api/writer/state"); } catch (e) { W.st = null; }
  renderWriterWarnings();
  renderBrief();
  renderSources();
  updateWriteBtn();

  // events
  $("#srcInput").addEventListener("input", updateDetect);
  $("#srcInput").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); addFromInput(); } });
  $("#srcAddBtn").addEventListener("click", addFromInput);
  $("#srcFileBtn").addEventListener("click", pickFile);
  $("#srcPasteBtn").addEventListener("click", () => {
    const box = $("#pasteBox"), open = box.hidden;
    box.hidden = !open;
    $("#srcPasteBtn").setAttribute("aria-expanded", String(open));
    if (open) $("#pasteText").focus();
  });
  $("#pasteAdd").addEventListener("click", () => {
    const t = $("#pasteText").value;
    if (!t.trim()) { toast("Paste some text first.", "err"); return; }
    addSource({ kind: "text", value: t });
    $("#pasteText").value = "";
    $("#pasteBox").hidden = true;
    $("#srcPasteBtn").setAttribute("aria-expanded", "false");
  });
  $("#pasteCancel").addEventListener("click", () => { $("#pasteBox").hidden = true; $("#srcPasteBtn").setAttribute("aria-expanded", "false"); $("#srcPasteBtn").focus(); });
  const card = $("#srcCard"), zone = $("#dropZone");
  let depth = 0;
  card.addEventListener("dragenter", e => { if (e.dataTransfer && [...e.dataTransfer.types].includes("Files")) { depth++; zone.classList.add("over"); e.preventDefault(); } });
  card.addEventListener("dragover", e => { if (e.dataTransfer && [...e.dataTransfer.types].includes("Files")) e.preventDefault(); });
  card.addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); if (!depth) zone.classList.remove("over"); });
  card.addEventListener("drop", e => { e.preventDefault(); depth = 0; zone.classList.remove("over"); if (e.dataTransfer && e.dataTransfer.files.length) dropFiles([...e.dataTransfer.files]); });

  ["#wTopic", "#wAudience", "#wExtra"].forEach(s => $(s).addEventListener("input", wChanged));
  $("#wExamples").addEventListener("change", wChanged);
  $("#wEngine").addEventListener("change", () => {
    W.brief.engine = $("#wEngine").value;
    if (!W.engManual && W.brief.language !== "english") W.brief.english_words = suggestedEnglishWords(W.brief.engine);
    renderBrief(); wChanged();
  });
  $("#wLenCustom").addEventListener("input", () => {
    const m = Number($("#wLenCustom").value);
    if (m > 0) { W.brief.duration_s = Math.round(Math.min(60, m) * 60); wChanged(); }
  });
  $("#writeBtn").addEventListener("click", startWrite);

  $("#wScript").addEventListener("input", onEditorInput);
  $("#wUse").addEventListener("click", useInCreate);
  $("#wSave").addEventListener("click", openSave);
  $("#wSaveOk").addEventListener("click", doSave);
  $("#wSaveCancel").addEventListener("click", () => { $("#wSaveRow").hidden = true; $("#wSave").focus(); });
  $("#wSaveName").addEventListener("keydown", e => {
    if (e.key === "Enter") { e.preventDefault(); doSave(); }
    if (e.key === "Escape") { e.preventDefault(); $("#wSaveRow").hidden = true; $("#wSave").focus(); }
  });
  $("#wCopy").addEventListener("click", copyScript);
  $("#wAgain").addEventListener("click", startWrite);
  $("#savedRefresh").addEventListener("click", loadSaved);
  const subs = ["lint", "removed", "notes", "sources"];
  const subIds = { lint: "#stLint", removed: "#stRemoved", notes: "#stNotes", sources: "#stSources" };
  for (const name of subs) {
    const t = $(subIds[name]);
    t.addEventListener("click", () => selectSubtab(name, false));
    t.addEventListener("keydown", e => {
      if (!["ArrowLeft", "ArrowRight"].includes(e.key)) return;
      e.preventDefault();
      const i = subs.indexOf(name);
      selectSubtab(subs[(i + (e.key === "ArrowRight" ? 1 : subs.length - 1)) % subs.length]);
    });
  }

  // the last result, and a writer job still running (after a reload)
  const last = LS.get("vs-writer-result", null);
  if (last && typeof last.script === "string") setResult(last);
  else showWView();
  const jobId = LS.get("vs-writer-job", null);
  if (jobId) {
    try {
      const j = await api(`/api/write/${jobId}`);
      W.job = j;
      if (wActive(j.status)) { renderWJob(j); startWPoll(); }
      else if (j.status === "failed") { LS.del("vs-writer-job"); renderWJob(j); }
      else {
        LS.del("vs-writer-job");
        if (j.status === "done" && j.result && !(last && last.script === j.result.script)) setResult(j.result);
        W.job = null;
        showWView();
      }
    } catch (e) { LS.del("vs-writer-job"); W.job = null; showWView(); }
  }
  updateWriteBtn();
  loadSaved();
}

document.addEventListener("DOMContentLoaded", boot);
