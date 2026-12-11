/* Video Studio scene kit (global K). Vanilla JS, no dependencies, no network.
 * Every visible thing is registered with times; window.__seek(t) recomputes the whole page for time t, so any
 * frame can be drawn in any order (the recorder seeks frame by frame, in parallel browsers).
 * API reference: KIT.md. Contract with the app and the recorder: CONTRACT.md. */
(function () {
  "use strict";
  const T = window.TIMING || { width: 1920, height: 1080, fps: 30, duration: 10, scenes: [], title: "", title_end: 0 };
  const errors = (window.__errors = window.__errors || []);
  const warnings = (window.__warnings = window.__warnings || []);
  window.addEventListener("error", (e) => errors.push(String((e && (e.message || e.error)) || "error") + (e && e.lineno ? ` (line ${e.lineno}${e.filename ? " of " + String(e.filename).split("/").pop() : ""})` : "")));
  window.addEventListener("unhandledrejection", (e) => errors.push("unhandled rejection: " + String(e && e.reason)));
  const misuse = (msg) => { errors.push("K: " + msg); };

  const W = T.width, H = T.height, u = Math.min(W, H) / 1080;
  const portrait = H > W * 1.1, landscape = W > H * 1.1;
  const scenes = T.scenes || [];
  const DUR = T.duration || (scenes.length ? scenes[scenes.length - 1].end + 0.8 : 10);
  window.__duration = DUR;

  const K = (window.K = { W, H, u, portrait, landscape, timing: T, duration: DUR, t: 0 });

  /* ------------------------------------------------------------------ maths helpers */
  const clamp = (x, a = 0, b = 1) => (x < a ? a : x > b ? b : x);
  const lerp = (a, b, p) => a + (b - a) * p;
  const ease = {
    linear: (p) => p,
    in: (p) => p * p * p,
    out: (p) => 1 - Math.pow(1 - p, 3),
    inOut: (p) => (p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2),
    outBack: (p) => { const c1 = 1.6, c3 = c1 + 1; return 1 + c3 * Math.pow(p - 1, 3) + c1 * Math.pow(p - 1, 2); },
  };
  K.clamp = clamp; K.lerp = lerp; K.ease = ease;
  K.progress = (t, at, dur = 0.5, how = "inOut") => ease[how](clamp((t - at) / dur));
  K.rand = function (seed) { let s = (seed >>> 0) || 1; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; };
  let uidN = 0; const uid = (p = "k") => `${p}${++uidN}`;
  /* ambient motion (the presenter's breathing, sway, blinks, waving and lip movement, camera drift, pin pulses,
     the progress bar) is sampled at TIMING.ambient_fps when that is a positive number (e.g. 12): it then steps like
     2D animation on twos/threes and the frames between two steps are identical, so the recorder captures them
     once. Each frame shows the nearest step (k / ambient_fps), so the lips are at most half a step off the voice.
     Without ambient_fps: every frame, exactly as before. Entrances, exits, pose changes and camera moves never are. */
  const AMB = Number(T.ambient_fps) > 0 ? Number(T.ambient_fps) : 0;
  const amb = (t) => (AMB ? Math.floor(t * AMB + 0.5) / AMB : t);
  K.ambient = amb; K.ambientFps = AMB;
  const f2 = (x) => Math.round(x * 100) / 100; // SVG numbers: 0.01 of a unit is far below a pixel

  /* ------------------------------------------------------------------ timing helpers */
  const sceneAt = (i) => { if (!scenes[i]) { misuse(`no scene ${i} (there are ${scenes.length})`); return null; } return scenes[i]; };
  K.scene = (i) => { const s = sceneAt(i); return s ? { start: s.start, end: s.end, heading: s.heading || "", sentences: s.sentences.length } : { start: 0, end: DUR, heading: "", sentences: 0 }; };
  K.S = (i, j = 0) => { const s = sceneAt(i); if (!s) return 0; const x = s.sentences[j]; if (!x) { misuse(`scene ${i} has no sentence ${j} (it has ${s.sentences.length})`); return s.start; } return x.start; };
  K.E = (i, j) => { const s = sceneAt(i); if (!s) return DUR; if (j === undefined) return s.end; const x = s.sentences[j]; if (!x) { misuse(`scene ${i} has no sentence ${j}`); return s.end; } return x.end; };
  K.word = (i, j, w) => { const s = sceneAt(i); const x = s && s.sentences[j]; const y = x && x.words[w]; if (!y) { misuse(`no word ${w} in scene ${i} sentence ${j}`); return x ? x.start : 0; } return y.start; };
  K.findWord = (i, j, text) => { const s = sceneAt(i); const x = s && s.sentences[j]; if (!x) return K.S(i, j); const k = x.words.findIndex((w) => w.text.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "").startsWith(String(text).toLowerCase())); return k >= 0 ? x.words[k].start : x.start; };
  const sceneUntil = (at) => { let i = -1; for (let k = 0; k < scenes.length; k++) if (scenes[k].start - 0.45 <= at) i = k; if (i === -1) return scenes.length ? scenes[0].start : Infinity; return i + 1 < scenes.length ? scenes[i + 1].start : Infinity; };
  K.sceneUntil = sceneUntil;
  const allWords = []; scenes.forEach((s) => s.sentences.forEach((x) => x.words.forEach((w) => allWords.push(w))));
  allWords.sort((a, b) => a.start - b.start);

  /* ------------------------------------------------------------------ palettes */
  const PALETTES = {
    night: { bg: "#0B0F1E", text: "#EEF1FA", muted: "#97A0BD", accent: "#4C8DFF", pink: "#C084FC", yellow: "#F2C14E", orange: "#F59E0B", green: "#34D399", red: "#F87171", formula: "#8FB8FF", cardBg: "rgba(20,28,52,.85)", cardSolid: "#141C34", capBg: "rgba(18,22,38,.94)", capText: "#F3F5FB", capBorder: "rgba(255,255,255,.07)" },
    paper: { bg: "#F6F1E7", text: "#1F2433", muted: "#6B6F7E", accent: "#2563EB", pink: "#C026D3", yellow: "#B7791F", orange: "#C2410C", green: "#047857", red: "#B91C1C", formula: "#1D4ED8", cardBg: "rgba(255,255,255,.85)", cardSolid: "#FFFFFF", capBg: "rgba(255,255,255,.95)", capText: "#1F2433", capBorder: "rgba(0,0,0,.08)" },
    ocean: { bg: "#06223A", text: "#EAF6FF", muted: "#8FB3CC", accent: "#38BDF8", pink: "#2DD4BF", yellow: "#FDE68A", orange: "#FB923C", green: "#34D399", red: "#FB7185", formula: "#7DD3FC", cardBg: "rgba(8,47,73,.85)", cardSolid: "#0A2F49", capBg: "rgba(4,24,40,.94)", capText: "#EAF6FF", capBorder: "rgba(255,255,255,.07)" },
    plum: { bg: "#170E24", text: "#F5EEFF", muted: "#B3A3C9", accent: "#A78BFA", pink: "#F472B6", yellow: "#FCD34D", orange: "#FB923C", green: "#6EE7B7", red: "#FDA4AF", formula: "#C4B5FD", cardBg: "rgba(40,24,64,.85)", cardSolid: "#281840", capBg: "rgba(24,14,38,.94)", capText: "#F5EEFF", capBorder: "rgba(255,255,255,.07)" },
  };
  const pal = PALETTES[T.palette] || PALETTES.night;
  K.palette = pal; K.palettes = Object.keys(PALETTES);
  K.colors = { blue: pal.accent, pink: pal.pink, yellow: pal.yellow, orange: pal.orange, green: pal.green, red: pal.red, text: pal.text, muted: pal.muted };
  const col = (c) => (c && K.colors[c]) || c || pal.accent;
  K.color = col;

  /* ------------------------------------------------------------------ DOM helpers */
  const SVGNS = "http://www.w3.org/2000/svg";
  K.el = function (tag, attrs, children) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "style" && typeof v === "object") Object.assign(e.style, v);
      else if (k === "html") e.innerHTML = v;
      else if (k === "text") e.textContent = v;
      else e.setAttribute(k, v === true ? "" : v);
    }
    [].concat(children || []).forEach((c) => c != null && e.append(c.nodeType ? c : document.createTextNode(String(c))));
    return e;
  };
  const sv = (K.sv = function (tag, attrs, children) {
    const e = document.createElementNS(SVGNS, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v !== undefined && v !== null && v !== false) e.setAttribute(k, v);
    [].concat(children || []).forEach((c) => c != null && e.append(c));
    return e;
  });
  const px = (n) => `${n}px`;
  const place = (e, b) => { Object.assign(e.style, { left: px(b.x), top: px(b.y), width: b.w != null ? px(b.w) : "", height: b.h != null ? px(b.h) : "" }); return e; };
  K.css = (text) => { document.head.append(K.el("style", { text })); };

  /* ------------------------------------------------------------------ stage + layout */
  const stage = K.el("div", { id: "k-stage" });
  stage.style.width = px(W); stage.style.height = px(H);
  stage.style.setProperty("--u", `${u}px`);
  const vars = { "--k-bg": pal.bg, "--k-text": pal.text, "--k-muted": pal.muted, "--k-accent": pal.accent, "--k-pink": pal.pink, "--k-yellow": pal.yellow, "--k-orange": pal.orange, "--k-formula": pal.formula, "--k-card-bg": pal.cardBg, "--k-card-bg-solid": pal.cardSolid, "--k-cap-bg": pal.capBg, "--k-cap-text": pal.capText, "--k-cap-border": pal.capBorder };
  for (const [k, v] of Object.entries(vars)) stage.style.setProperty(k, v);
  const bgLayer = K.el("div", { class: "k-layer", id: "k-bgfx" });
  const main = K.el("div", { class: "k-layer", id: "k-main" });
  const ovl = sv("svg", { class: "k-layer", id: "k-ovl", width: W, height: H, style: "position:absolute;left:0;top:0;overflow:visible;pointer-events:none" });
  const chrome = K.el("div", { class: "k-layer", id: "k-chrome", style: { pointerEvents: "none" } });
  stage.append(bgLayer, main, ovl, chrome);
  K.stage = stage; K.root = main; K.overlay = ovl;

  const mx = (landscape ? 80 : 56) * u;
  const headH = 78 * u;
  const capH = (portrait ? 250 : landscape ? 150 : 190) * u;
  const region = (x, y, w, h) => ({ x, y, w, h, cx: x + w / 2, cy: y + h / 2, r: x + w, b: y + h });
  K.layout = {
    stage: region(0, 0, W, H),
    header: region(0, 0, W, headH),
    main: region(mx, headH + 10 * u, W - 2 * mx, H - headH - capH - 20 * u),
    caption: region(0, H - capH, W, capH),
  };
  const M = K.layout.main;
  K.box = (fx, fy, fw, fh) => region(M.x + M.w * fx, M.y + M.h * fy, M.w * fw, M.h * fh);
  K.region = region;
  /* split a box into parts that cannot overlap: K.stack(box, [0.3, 0.7]) top to bottom, K.row(box, [1, 1]) left to right */
  const parts = (box, fr, gap, vertical) => {
    const total = fr.reduce((a, b) => a + b, 0), g = (gap != null ? gap : 18) * u, len = (vertical ? box.h : box.w) - g * (fr.length - 1);
    let at = vertical ? box.y : box.x;
    return fr.map((f) => { const l = (len * f) / total; const r = vertical ? region(box.x, at, box.w, l) : region(at, box.y, l, box.h); at += l + g; return r; });
  };
  K.stack = (box, fr, gap) => parts(box || M, fr, gap, true);
  K.row = (box, fr, gap) => parts(box || M, fr, gap, false);
  /* two parts side by side in landscape, one above the other otherwise */
  K.pair = (box, fr = [1, 1], gap) => (landscape ? K.row(box, fr, gap) : K.stack(box, fr, gap));
  K.split = function (o = {}) {
    if (portrait) {
      const bh = M.h * (o.boardShare || 0.66);
      return { board: region(M.x, M.y, M.w, bh), presenter: region(M.x, M.y + bh + 16 * u, M.w * 0.42, M.h - bh - 16 * u), side: "left", stacked: true,
               aside: region(M.x + M.w * 0.44, M.y + bh + 16 * u, M.w * 0.56, M.h - bh - 16 * u) };
    }
    const pw = M.w * (o.presenterShare || (landscape ? 0.19 : 0.24));
    return { board: region(M.x + pw + 20 * u, M.y, M.w - pw - 20 * u, M.h), presenter: region(M.x, M.y + M.h * 0.12, pw, M.h * 0.88), side: "left", stacked: false, aside: null };
  };

  /* ------------------------------------------------------------------ the timeline */
  const tracks = [];
  const onFrame = [];
  K.every = (fn) => onFrame.push(fn);
  const ENTER = new Set(["fade", "up", "down", "left", "right", "pop", "wipe", "draw", "none"]);
  function track(el, o = {}) {
    const at = Number.isFinite(o.at) ? o.at : 0;
    if (o.at !== undefined && !Number.isFinite(o.at)) misuse(`a time is not a number (${o.at}); use K.S(scene, sentence)`);
    const until = o.until !== undefined ? o.until : o.keep ? Infinity : sceneUntil(at);
    let enter = o.enter || "fade";
    if (!ENTER.has(enter)) { misuse(`unknown enter "${enter}"`); enter = "fade"; }
    const it = { el, at, until, enter, exit: o.exit || "fade", dur: o.dur || (enter === "draw" ? 1.2 : 0.45), xdur: o.exitDur || 0.35, base: el.style ? el.style.transform || "" : "" };
    if (el.classList && el instanceof SVGElement) el.classList.add("k-anim");
    if (enter === "draw") K.draw(el, at, it.dur);
    tracks.push((t) => vis(it, t));
    return it;
  }
  function vis(it, t) {
    const e = it.el;
    if (t < it.at || t >= it.until) { // hidden: also back to a canonical state, so any seek order gives the same page
      e.style.visibility = "hidden"; e.style.opacity = "0";
      if (it.base || e.style.transform) e.style.transform = it.base;
      if (it.enter === "wipe") e.style.clipPath = "";
      return;
    }
    e.style.visibility = "visible";
    const p = clamp((t - it.at) / it.dur), q = it.until === Infinity ? 1 : clamp((it.until - t) / it.xdur);
    let op = 1, tf = "", clip = "";
    const d = 34 * u, o = ease.out(p);
    switch (it.enter) {
      case "fade": op = ease.inOut(p); break;
      case "up": op = clamp(p * 1.6); tf = `translateY(${(1 - o) * d}px)`; break;
      case "down": op = clamp(p * 1.6); tf = `translateY(${-(1 - o) * d}px)`; break;
      case "left": op = clamp(p * 1.6); tf = `translateX(${(1 - o) * d}px)`; break;
      case "right": op = clamp(p * 1.6); tf = `translateX(${-(1 - o) * d}px)`; break;
      case "pop": op = clamp(p * 3); tf = `scale(${0.55 + 0.45 * ease.outBack(p)})`; break;
      case "wipe": clip = p >= 1 ? "" : `inset(-20% ${(1 - ease.inOut(p)) * 100}% -20% -2%)`; break; // done: no clip (tall lines, boxes)
      default: break;
    }
    if (it.exit === "fade") op *= ease.inOut(q);
    e.style.opacity = String(op);
    if (tf || it.base || e.style.transform) e.style.transform = `${it.base} ${tf}`.trim();
    if (it.enter === "wipe") e.style.clipPath = clip;
  }
  K.show = (el, o) => track(el, o);
  K.reveal = (el, at, how = "fade", o = {}) => track(typeof el === "string" ? document.querySelector(el) : el, { ...o, at, enter: how });

  /* draw-on for SVG strokes: every path/line/circle/... inside `target`, one after another, then fills fade in */
  const GEOM = "path,line,polyline,polygon,circle,ellipse,rect";
  K.draw = function (target, at, dur = 1.2, o = {}) {
    const root = typeof target === "string" ? document.querySelector(target) : target;
    if (!root) { misuse(`K.draw: nothing found for ${target}`); return; }
    let shapes = null;
    const texts = [];
    const prep = () => {
      shapes = (root.matches && root.matches(GEOM) ? [root] : []).concat([...root.querySelectorAll(GEOM)]).map((s) => {
        let len = 0; try { len = s.getTotalLength(); } catch (e) { len = 0; }
        const st = getComputedStyle(s);
        return { s, len: Math.max(1, len), fill: st.fill !== "none" ? parseFloat(st.fillOpacity || "1") : null, stroke: st.stroke !== "none" && parseFloat(st.strokeWidth) > 0 };
      });
      root.querySelectorAll && root.querySelectorAll("text").forEach((x) => texts.push(x));
    };
    const n = () => shapes.length || 1;
    tracks.push((t) => {
      if (!shapes) prep();
      const p = clamp((t - at) / dur);
      const span = o.together ? 1 : 0.55;
      shapes.forEach((sh, k) => {
        const s0 = o.together ? 0 : (k / n()) * (1 - span);
        const pk = clamp((p - s0) / span);
        if (sh.stroke) { sh.s.style.strokeDasharray = `${sh.len} ${sh.len}`; sh.s.style.strokeDashoffset = String(sh.len * (1 - ease.inOut(pk))); }
        if (sh.fill !== null) sh.s.style.fillOpacity = String(sh.fill * (sh.stroke ? clamp((pk - 0.55) / 0.45) : pk));
        if (pk >= 1 && sh.stroke) { sh.s.style.strokeDasharray = ""; sh.s.style.strokeDashoffset = ""; }
      });
      texts.forEach((x) => (x.style.opacity = String(clamp((p - 0.6) / 0.4))));
    });
  };

  /* ------------------------------------------------------------------ math (TeX-lite) */
  const SYM = { times: "×", cdot: "·", pm: "±", mp: "∓", div: "÷", Rightarrow: "⇒", rightarrow: "→", to: "→", leftarrow: "←", Leftrightarrow: "⇔", neq: "≠", ne: "≠", le: "≤", leq: "≤", ge: "≥", geq: "≥", approx: "≈", pi: "π", theta: "θ", alpha: "α", beta: "β", gamma: "γ", delta: "δ", Delta: "Δ", lambda: "λ", mu: "μ", sigma: "σ", Sigma: "Σ", omega: "ω", phi: "φ", infty: "∞", degree: "°", circ: "°", angle: "∠", triangle: "△", perp: "⊥", parallel: "∥", in: "∈", notin: "∉", subset: "⊂", cup: "∪", cap: "∩", therefore: "∴", because: "∵", sim: "∼", cong: "≅", ldots: "…", dots: "…", quad: " ", ",": " ", " ": " " };
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  function plain(s) {
    s = esc(s).replace(/(^|[\s(=+])-(?=[\s\d(a-zA-Z√])/g, "$1−").replace(/ - /g, " − ").replace(/\*/g, "×");
    return s.replace(/(^|[^A-Za-zऀ-ॿ])([a-zA-Z])(?![A-Za-z])/g, "$1<i>$2</i>");
  }
  let texParse = function (src) {
    let i = 0, out = "", buf = "";
    const flush = () => { if (buf) { out += plain(buf); buf = ""; } };
    const group = () => {
      if (src[i] === "{") { let depth = 1, j = i + 1; while (j < src.length && depth) { if (src[j] === "{") depth++; else if (src[j] === "}") depth--; j++; } const inner = src.slice(i + 1, j - 1); i = j; return texParse(inner); }
      if (src[i] === "\\") { const m = /^\\([a-zA-Z]+|.)/.exec(src.slice(i)); i += m[0].length; return SYM[m[1]] || m[1]; }
      const c = src[i++] || ""; return plain(c);
    };
    while (i < src.length) {
      const c = src[i];
      if (c === "\\") {
        const m = /^\\([a-zA-Z]+|.)/.exec(src.slice(i)); const name = m[1]; i += m[0].length;
        if (name === "frac") { flush(); const a = group(), b = group(); out += `<span class="k-frac"><span class="k-num">${a}</span><span class="k-den">${b}</span></span>`; }
        else if (name === "sqrt") { flush(); const a = group(); out += `<span class="k-sqrt">√<span class="k-sqrt-in">${a}</span></span>`; }
        else if (name === "text" || name === "mathrm") { flush(); const save = i; const g = src[i] === "{" ? (() => { let d = 1, j = i + 1; while (j < src.length && d) { if (src[j] === "{") d++; else if (src[j] === "}") d--; j++; } const r = src.slice(i + 1, j - 1); i = j; return r; })() : ""; out += esc(g); if (!g) i = save; }
        else if (name === "color") { flush(); const c1 = src[i] === "{" ? (() => { const j = src.indexOf("}", i); const r = src.slice(i + 1, j); i = j + 1; return r; })() : ""; const a = group(); out += `<span style="color:${col(c1)}">${a}</span>`; }
        else if (name === "box") { flush(); const a = group(); out += `<span style="border:.07em solid currentColor;border-radius:.15em;padding:0 .15em">${a}</span>`; }
        else buf += SYM[name] !== undefined ? SYM[name] : name;
      } else if (c === "^" || c === "_") { flush(); i++; const a = group(); out += c === "^" ? `<sup>${a}</sup>` : `<sub>${a}</sub>`; }
      else if (c === "{") { flush(); out += group(); }
      else if (c === "}") { i++; }
      else { buf += c; i++; }
    }
    flush();
    return out;
  };
  /* a TeX command written with ONE backslash in a JS string arrives as a control character (backslash-frac becomes
     form feed + "rac", backslash-times becomes tab + "imes"): put the backslash back, and say so */
  const fixTex = (src) => {
    const out = String(src).replace(/\f(?=[a-z])/g, "\\f").replace(/\t(?=[a-z])/g, "\\t").replace(/\x08(?=[a-z])/g, "\\b")
      .replace(/\v(?=[a-z])/g, "\\v").replace(/\r(?=[a-z])/g, "\\r").replace(/\n(?=eq|abla|ot[a-z]|u\b|i\b)/g, "\\n");
    if (out !== String(src)) warnings.push(`a TeX command was written with one backslash near "${out.slice(0, 40)}": write two backslashes in JS strings`);
    return out;
  };
  const texParse0 = texParse;
  texParse = (src) => texParse0(fixTex(src));
  K.mathHTML = (tex) => texParse(String(tex));
  K.math = (tex, o = {}) => { const e = K.el("span", { class: "k-math", html: texParse(String(tex)) }); if (o.color) e.style.color = col(o.color); if (o.size) e.style.fontSize = px(o.size * u); return e; };
  const rich = (x) => (x && x.nodeType ? x : K.el("span", { html: String(x).startsWith("$") ? `<span class="k-math">${texParse(String(x).replace(/^\$|\$$/g, ""))}</span>` : inline(String(x)) }));
  /* text with $...$ math inside: "Area $= \pi r^2$" */
  function inline(s) { return s.split(/(\$[^$]+\$)/g).map((p) => (p.startsWith("$") && p.endsWith("$") && p.length > 1 ? `<span class="k-math">${texParse(p.slice(1, -1))}</span>` : esc(p))).join(""); }
  K.inline = inline;

  /* ------------------------------------------------------------------ chrome: header, handle, caption, progress, title */
  const header = K.el("div", { class: "k-header", text: T.header || "" });
  place(header, { x: mx * 0.5, y: 26 * u });
  const handle = K.el("div", { class: "k-handle" }, T.handle ? [K.el("i"), T.handle] : []);
  handle.style.right = px(mx * 0.5); handle.style.top = px(24 * u);
  const capBox = K.el("div", { class: "k-caption" });
  const capW = W * (portrait ? 0.9 : 0.74);
  place(capBox, { x: (W - capW) / 2, y: H - capH + 14 * u, w: capW, h: capH - 36 * u });
  const capText = K.el("span");
  capText.style.fontSize = px((portrait ? 36 : 30) * u);
  capText.style.webkitLineClamp = portrait ? "4" : "2";
  capBox.append(capText);
  const progTrack = K.el("div", { class: "k-progress-track" });
  const prog = K.el("div", { class: "k-progress" });
  const title = K.el("div", { class: "k-titlecard" });
  place(title, { x: M.x, y: 0, w: M.w, h: H - capH });
  const h1 = K.el("h1", { text: T.title || "" }); h1.style.fontSize = px((portrait ? 84 : 76) * u);
  const bar = K.el("b");
  title.append(h1, bar);
  chrome.append(header, handle, capBox, progTrack, prog, title);
  let showCaptions = true, showProgress = true;
  K.config = (o = {}) => { if (o.captions === false) showCaptions = false; if (o.progress === false) showProgress = false; if (o.header === false) header.style.display = "none"; };

  let capCur = null;
  function chromeAt(t) {
    // caption: the sentence being spoken (kept through the pause after it)
    let cur = null;
    for (const s of scenes) for (const x of s.sentences) if (x.start - 0.05 <= t) cur = x;
    const tEnd = T.title && T.title_end ? T.title_end : 0;
    if (!showCaptions || !cur || t < tEnd) { capBox.style.visibility = "hidden"; }
    else {
      capBox.style.visibility = "visible";
      if (capCur !== cur) { capText.textContent = cur.text; capCur = cur; }
      capBox.style.opacity = String(ease.inOut(clamp((t - cur.start + 0.05) / 0.18)));
    }
    prog.style.width = px(Math.round(W * clamp(amb(t) / DUR))); // whole pixels: unchanged while the bar has not moved one
    prog.style.display = progTrack.style.display = showProgress ? "" : "none";
    if (T.title && t < T.title_end) {
      title.style.visibility = "visible";
      const a = ease.out(clamp(t / 0.5)) * clamp((T.title_end - t) / 0.35);
      title.style.opacity = String(a);
      h1.style.transform = `translateY(${(1 - ease.out(clamp(t / 0.6))) * 26 * u}px)`;
      bar.style.width = px(W * 0.18 * ease.inOut(clamp((t - 0.2) / 0.7)));
    } else { title.style.visibility = "hidden"; title.style.opacity = "0"; h1.style.transform = ""; bar.style.width = "0px"; }
  }

  /* ------------------------------------------------------------------ text pieces */
  const fs = (e, size) => { e.style.fontSize = px(size * u); return e; };
  K.text = function (content, o = {}) {
    const inner = rich(content);
    if (o.bg) Object.assign(inner.style, { display: "inline-block", background: o.bg === true ? pal.capBg : o.bg, borderRadius: px(12 * u), padding: `${px(6 * u)} ${px(18 * u)}` });
    const e = K.el("div", { class: "k-txt" }, [inner]);
    fs(e, o.size || 40);
    const tb = o.box || M;
    const b = { x: o.x != null ? o.x : tb.x, y: o.y != null ? o.y : tb.y, w: o.w != null ? o.w : o.x != null ? undefined : tb.w };
    place(e, b);
    if (o.color) e.style.color = col(o.color);
    if (o.weight) e.style.fontWeight = o.weight;
    e.style.textAlign = o.align || (o.x == null ? "center" : "left");
    (o.into || main).append(e);
    track(e, { ...o, enter: o.enter || "up" });
    return e;
  };
  K.heading = function (content, o = {}) {
    const e = K.el("div", { class: "k-txt k-heading" }, [rich(content)]);
    fs(e, o.size || (portrait ? 62 : 58));
    if (o.sub) { const s = K.el("small", {}, [rich(o.sub)]); s.style.fontSize = px((o.subSize || 30) * u); e.append(s); }
    const hb = o.box || M;
    place(e, { x: o.x != null ? o.x : hb.x, y: o.y != null ? o.y : hb.y + 18 * u, w: o.w || hb.w });
    if (o.color) e.style.color = col(o.color);
    (o.into || main).append(e);
    track(e, { ...o, enter: o.enter || "up" });
    return e;
  };
  K.formula = function (tex, o = {}) {
    const e = K.el("div", { class: "k-txt k-formula" });
    const box = K.el("div", { class: "k-fbox" + (o.box === false ? " k-plain" : ""), html: texParse(String(tex)) });
    fs(box, o.size || (portrait ? 70 : 78));
    if (o.color) { box.style.color = col(o.color); }
    if (o.border) box.style.borderColor = col(o.border);
    e.append(box);
    if (o.sub) { const s = K.el("div", { class: "k-fsub" }, [rich(o.sub)]); fs(s, o.subSize || 34); if (o.subColor) s.style.color = col(o.subColor); e.append(s); }
    const fb = o.box || M;
    place(e, { x: fb.x, y: o.y != null ? o.y : fb.y + fb.h * 0.28, w: fb.w });
    (o.into || main).append(e);
    const it = track(e, { ...o, enter: o.enter || "pop" });
    if (o.subAt != null && e.children[1]) track(e.children[1], { at: o.subAt, until: it.until, enter: "up" });
    return e;
  };
  K.steps = function (items, o = {}) {
    const ats = [].concat(o.at != null ? o.at : 0);
    const e = K.el("div", { class: "k-txt k-steps" });
    const size = o.size || (portrait ? 44 : 42);
    e.style.gap = px(size * 0.75 * u);
    const b = o.box || region(M.x + M.w * (portrait ? 0.04 : 0.14), M.y + M.h * 0.12, M.w * (portrait ? 0.92 : 0.72), M.h * 0.8);
    place(e, { x: b.x, y: b.y, w: b.w });
    (o.into || main).append(e);
    const until = o.until !== undefined ? o.until : sceneUntil(ats[0]);
    items.forEach((it, k) => {
      const num = K.el("span", { class: "k-num", text: String(k + 1) });
      const d = size * 1.15 * u; Object.assign(num.style, { width: px(d), height: px(d), fontSize: px(size * 0.62 * u) });
      if (o.colors) num.style.background = col(o.colors[k % o.colors.length]);
      const row = K.el("div", { class: "k-step" }, [num, rich(it)]);
      fs(row, size);
      e.append(row);
      track(row, { at: ats[k] != null ? ats[k] : ats[ats.length - 1] + 0.8 * (k - ats.length + 1), until, enter: "up" });
    });
    return e;
  };
  K.cards = function (items, o = {}) {
    const ats = [].concat(o.at != null ? o.at : 0);
    const n = items.length;
    const cols = portrait && n > 2 ? 2 : n;
    const b = o.box || region(M.x, o.y != null ? o.y : M.y + M.h * (portrait ? 0.2 : 0.28), M.w, M.h * 0.6);
    const gap = 22 * u;
    const cw = Math.min((o.width || (portrait ? 460 : 380)) * u, (b.w - gap * (cols - 1)) / cols);
    const e = K.el("div", { class: "k-txt k-cards" }); e.style.gap = px(gap);
    place(e, { x: b.x, y: b.y, w: b.w });
    (o.into || main).append(e);
    const until = o.until !== undefined ? o.until : sceneUntil(ats[0]);
    items.forEach((it, k) => {
      const [head, body, c] = Array.isArray(it) ? it : [it.head, it.body, it.color];
      const color = col(c || ["blue", "green", "orange", "pink", "yellow"][k % 5]);
      const hd = K.el("div", { class: "k-chead", html: texParse(String(head)) }); fs(hd, o.headSize || 58); hd.style.color = color;
      const bd = K.el("div", { class: "k-cbody" }, [rich(body || "")]); fs(bd, o.bodySize || 30);
      const card = K.el("div", { class: "k-card" }, [hd, bd]);
      Object.assign(card.style, { width: px(cw), minHeight: px((o.height || 180) * u), padding: px(20 * u), gap: px(8 * u), borderColor: color });
      e.append(card);
      track(card, { at: ats[k] != null ? ats[k] : ats[ats.length - 1] + 0.7 * (k - ats.length + 1), until, enter: "pop" });
    });
    return e;
  };
  K.chips = function (items, o = {}) {
    const e = K.el("div", { class: "k-txt k-chips" }); e.style.gap = px(16 * u);
    const cb = o.box || M;
    place(e, { x: cb.x, y: o.y != null ? o.y : cb.y + cb.h * 0.5, w: cb.w });
    (o.into || main).append(e);
    const ats = [].concat(o.at != null ? o.at : 0);
    const until = o.until !== undefined ? o.until : sceneUntil(ats[0]);
    items.forEach((it, k) => {
      const [text, c] = Array.isArray(it) ? it : [it, null];
      const color = col(c || "blue");
      const chip = K.el("span", { class: "k-chip", html: texParse(String(text)) });
      Object.assign(chip.style, { borderColor: color, color, padding: `${px(6 * u)} ${px(18 * u)}`, fontSize: px((o.size || 38) * u) });
      e.append(chip);
      track(chip, { at: ats[k] != null ? ats[k] : ats[ats.length - 1] + 0.4 * (k - ats.length + 1), until, enter: "pop" });
    });
    return e;
  };
  K.callout = function (content, o = {}) {
    const color = col(o.color || "yellow");
    const e = K.el("div", { class: "k-txt k-callout" }, [rich(content)]);
    fs(e, o.size || 32);
    Object.assign(e.style, { borderColor: color, padding: `${px(10 * u)} ${px(18 * u)}`, maxWidth: px((o.w || 520) * u) });
    place(e, { x: o.x != null ? o.x : M.x, y: o.y != null ? o.y : M.y });
    (o.into || main).append(e);
    track(e, { ...o, enter: o.enter || "pop" });
    return e;
  };

  /* ------------------------------------------------------------------ chalkboard */
  K.board = function (o = {}) {
    const b = o.box || K.split().board;
    const at = o.at != null ? o.at : 0;
    const frame = K.el("div", { class: "k-board" });
    place(frame, b);
    const pad = 16 * u, inner = region(pad, pad, b.w - 2 * pad, b.h - 2 * pad - 8 * u);
    const surf = place(K.el("div", { class: "k-surface" }), inner);
    const tray = K.el("div", { class: "k-tray" }); place(tray, { x: b.w * 0.18, y: b.h - 14 * u, w: b.w * 0.64 });
    frame.append(surf, tray);
    (o.into || main).append(frame);
    const it = track(frame, { at, until: o.until, keep: o.keep, enter: o.enter || "fade" });
    const size = (o.size || (portrait ? 50 : 52)) * u;
    const lineH = size * 1.42;
    const maxLines = Math.floor((inner.h - 24 * u) / lineH);
    const lines = [], clears = [];
    let built = false;
    const build = () => {
      built = true;
      clears.sort((a, b2) => a - b2);
      const pageOf = (t) => clears.filter((c) => c <= t + 1e-6).length;
      const counts = {};
      lines.sort((a, b2) => a.at - b2.at).forEach((ln) => {
        ln.page = pageOf(ln.at);
        ln.row = counts[ln.page] = (counts[ln.page] || 0) + 1;
        if (ln.row > maxLines) misuse(`board: more than ${maxLines} lines on one page (line "${ln.src}"); call board.clear(time) first`);
        const nextClear = clears.find((c) => c > ln.at + 1e-6);
        ln.until = nextClear !== undefined ? nextClear : it.until;
        ln.el.style.top = px(14 * u + (ln.row - 1) * lineH);
        ln.track = { el: ln.el, at: ln.at, until: ln.until, enter: "wipe", exit: "fade", dur: ln.dur, xdur: 0.3, base: "" };
        if (ln.note) ln.ntrack = { el: ln.note, at: ln.at + ln.dur * 0.7, until: ln.until, enter: "fade", exit: "fade", dur: 0.4, xdur: 0.3, base: "" };
      });
    };
    tracks.push((t) => {
      if (!built) build();
      lines.forEach((ln) => {
        vis(ln.track, t);
        if (ln.ntrack) vis(ln.ntrack, t);
        const boxed = ln.boxAt != null && t >= ln.boxAt;
        ln.text.style.outline = boxed ? `${3 * u}px solid ${ln.boxColor}` : "none";
        ln.text.style.outlineOffset = px(4 * u);
      });
    });
    const api = {
      el: frame, box: b, inner,
      line(content, at2, lo = {}) {
        if (!Number.isFinite(at2)) misuse(`board.line("${content}") needs a time, e.g. K.S(1, 0)`);
        const text = K.el("span", { class: "k-btext", html: lo.html ? content : texParse(String(content)) });
        text.style.fontSize = px((lo.size || o.size || (portrait ? 50 : 52)) * u);
        if (lo.color) text.style.color = col(lo.color);
        const row = K.el("div", { class: "k-bline" }, [text]);
        Object.assign(row.style, { left: px(20 * u), width: px(inner.w - 40 * u), height: px(lineH) });
        let note = null;
        if (lo.note) { note = K.el("span", { class: "k-bnote" }, [rich(lo.note)]); note.style.fontSize = px((lo.noteSize || 28) * u); row.append(note); }
        surf.append(row);
        const ln = { el: row, text, note, at: at2, src: content, dur: lo.dur || Math.min(1.8, 0.35 + 0.045 * String(content).length), boxAt: null };
        lines.push(ln);
        return lines.length - 1;
      },
      box(i, at2, color = "yellow") { const ln = lines[i]; if (!ln) return misuse(`board.box(${i}): no such line`); ln.boxAt = at2; ln.boxColor = col(color); },
      clear(at2) { clears.push(at2); },
    };
    return api;
  };

  /* ------------------------------------------------------------------ presenter (an original teacher character) */
  const POSES = { // [left upper, left fore, right upper, right fore] in degrees; 0 = hanging down; facing right
    idle: [12, 0, -12, 0], point: [12, 0, -98, -8], wave: [12, 0, -150, -35], think: [14, 0, -28, 128], cheer: [150, 25, -150, -25], explain: [20, 40, -60, -55],
  };
  K.presenter = function (o = {}) {
    const sp = K.split();
    const b = o.box || sp.presenter;
    const side = o.side || (b.cx < W / 2 ? "left" : "right");
    const hgt = Math.min(b.h, b.w * 2.3, (o.height || (portrait ? 1 : 0.86)) * b.h), wid = hgt * 200 / 420;
    const svg = sv("svg", { viewBox: "0 0 200 420", width: wid, height: hgt, class: "k-abs", style: `left:${b.x + (b.w - wid) / 2}px;top:${b.y + b.h - hgt}px;overflow:visible` });
    const skin = o.skin || "#B97A50", top = o.top || "#F26B21", pants = o.pants || "#23345C", hair = o.hair || "#2A1A12";
    const flip = sv("g", { transform: side === "right" ? "translate(200,0) scale(-1,1)" : "" });
    const body = sv("g");
    if (o.circle) flip.append(sv("circle", { cx: 100, cy: 210, r: 150, fill: pal.cardSolid, opacity: 0.9 }));
    // legs + shoes
    body.append(sv("rect", { x: 78, y: 262, width: 19, height: 118, rx: 8, fill: pants }), sv("rect", { x: 103, y: 262, width: 19, height: 118, rx: 8, fill: pants }),
      sv("ellipse", { cx: 84, cy: 384, rx: 17, ry: 8, fill: "#F2F2F2" }), sv("ellipse", { cx: 118, cy: 384, rx: 17, ry: 8, fill: "#F2F2F2" }));
    const upper = sv("g");
    upper.append(sv("path", { d: "M70 160 Q100 148 130 160 L134 270 Q100 280 66 270 Z", fill: top }), sv("path", { d: "M92 156 L100 172 L108 156", fill: "none", stroke: "#C2410C", "stroke-width": 3 }));
    upper.append(sv("rect", { x: 92, y: 132, width: 16, height: 22, rx: 6, fill: skin }));
    // head
    const head = sv("g");
    head.append(sv("ellipse", { cx: 100, cy: 104, rx: 33, ry: 37, fill: skin }),
      sv("path", { d: "M66 102 Q64 62 100 60 Q138 62 135 102 Q130 82 112 78 Q96 90 72 88 Z", fill: hair }),
      sv("circle", { cx: 100, cy: 56, r: 13, fill: hair }));
    const eyes = sv("g");
    eyes.append(sv("ellipse", { cx: 88, cy: 106, rx: 3.6, ry: 4.4, fill: "#1B1B1B" }), sv("ellipse", { cx: 112, cy: 106, rx: 3.6, ry: 4.4, fill: "#1B1B1B" }));
    head.append(eyes,
      sv("rect", { x: 77, y: 97, width: 21, height: 17, rx: 6, fill: "none", stroke: "#1B1B1B", "stroke-width": 2.6 }),
      sv("rect", { x: 102, y: 97, width: 21, height: 17, rx: 6, fill: "none", stroke: "#1B1B1B", "stroke-width": 2.6 }),
      sv("path", { d: "M98 104 L102 104", stroke: "#1B1B1B", "stroke-width": 2.6 }),
      sv("path", { d: "M80 92 Q87 88 95 91 M105 91 Q113 88 120 92", fill: "none", stroke: hair, "stroke-width": 2.6, "stroke-linecap": "round" }));
    const mouth = sv("ellipse", { cx: 100, cy: 126, rx: 7, ry: 1.6, fill: "#7A2E2E" });
    const smile = sv("path", { d: "M92 124 Q100 130 108 124", fill: "none", stroke: "#7A2E2E", "stroke-width": 2.4, "stroke-linecap": "round" });
    head.append(mouth, smile);
    const arm = (x) => {
      const g = sv("g"), fore = sv("g");
      g.append(sv("rect", { x: x - 8, y: 0, width: 16, height: 52, rx: 8, fill: top }));
      fore.append(sv("rect", { x: x - 7, y: 0, width: 14, height: 46, rx: 7, fill: skin }), sv("circle", { cx: x, cy: 50, r: 9, fill: skin }));
      g.append(fore);
      return { g, fore, x };
    };
    const L = arm(0), R = arm(0);
    const Lw = sv("g"), Rw = sv("g");
    Lw.append(L.g); Rw.append(R.g);
    body.append(upper, Lw, Rw, head);
    flip.append(body);
    svg.append(flip);
    (o.into || main).append(svg);
    track(svg, { at: o.at != null ? o.at : 0, until: o.until, keep: o.keep !== false, enter: o.enter || "up" });
    const poses = (o.poses || [{ at: 0, pose: o.pose || "idle" }]).slice().sort((a, b2) => a.at - b2.at);
    poses.forEach((p) => { if (!POSES[p.pose]) misuse(`presenter: unknown pose "${p.pose}" (use ${Object.keys(POSES).join(", ")})`); });
    const poseAt = (t) => { // eases from the previous pose over 0.4 s
      let k = -1; for (let i = 0; i < poses.length; i++) if (poses[i].at <= t) k = i;
      if (k <= 0) return POSES[poses[Math.max(0, k)].pose] || POSES.idle;
      const a = POSES[poses[k - 1].pose] || POSES.idle, bb = POSES[poses[k].pose] || POSES.idle, p = ease.inOut(clamp((t - poses[k].at) / 0.4));
      return a.map((v, i) => lerp(v, bb[i], p));
    };
    const blinkLen = AMB ? Math.max(0.13, 1.01 / AMB) : 0.13; // sampled at ambient_fps, a blink still shows
    tracks.push((t) => {
      const live = svg.style.visibility !== "hidden"; // set for this t just before (its track comes first)
      const ta = live ? amb(t) : 0; // the ambient motion's clock (t without TIMING.ambient_fps); still while hidden
      const [la, lf, ra, rf] = poseAt(t);
      const cur = poses.filter((p) => p.at <= t).pop();
      const waving = cur && cur.pose === "wave" ? Math.sin(ta * 7) * 14 : 0;
      Lw.setAttribute("transform", `translate(72 160) rotate(${f2(la)})`); L.fore.setAttribute("transform", `translate(0 48) rotate(${f2(lf)})`);
      Rw.setAttribute("transform", `translate(128 160) rotate(${f2(ra + waving * 0.3)})`); R.fore.setAttribute("transform", `translate(0 48) rotate(${f2(rf + waving)})`);
      const breathe = Math.sin(ta * 1.9) * 1.2;
      upper.setAttribute("transform", `translate(0 ${f2(breathe * 0.4)})`); head.setAttribute("transform", `translate(0 ${f2(breathe * 0.6)}) rotate(${f2(Math.sin(ta * 0.7) * 1.5)} 100 140)`);
      const blink = ((ta + 0.37) % 3.7) < blinkLen;
      eyes.setAttribute("transform", blink ? "translate(0 106) scale(1 0.12) translate(0 -106)" : "");
      let open = 0;
      for (const w of allWords) { // the lips follow the words on the ambient clock too (one step grid for all)
        if (w.start > ta) break;
        if (live && ta <= w.end) { const syl = Math.max(1, Math.round(w.text.length / 3)); open = 0.25 + 0.75 * Math.abs(Math.sin(Math.PI * syl * (ta - w.start) / Math.max(0.05, w.end - w.start))); }
      }
      mouth.setAttribute("ry", String(f2(1.6 + open * 7))); mouth.setAttribute("rx", String(f2(7 - open * 1.5)));
      smile.style.opacity = open > 0.05 ? "0" : "1"; mouth.style.opacity = open > 0.05 ? "1" : "0";
    });
    return { el: svg };
  };

  /* ------------------------------------------------------------------ diagrams (SVG in a box) */
  const svgBox = (b, o = {}) => { const s = sv("svg", { class: "k-abs", width: b.w, height: b.h, viewBox: `0 0 ${b.w} ${b.h}`, style: `left:${b.x}px;top:${b.y}px;overflow:visible` }); (o.into || main).append(s); return s; };
  const svText = (x, y, str, o = {}) => { const e = sv("text", { x, y, fill: col(o.color || "text"), "font-size": (o.size || 26) * u, "font-family": o.math ? "Cambria Math, Cambria, Nirmala UI, serif" : "Segoe UI, Nirmala UI, sans-serif", "text-anchor": o.anchor || "middle", "dominant-baseline": o.baseline || "middle", "font-weight": o.weight || 400 }); e.textContent = str; return e; };
  K.svgText = svText;
  K.svg = function (markup, o = {}) {
    const b = o.box || region(o.x != null ? o.x : M.x, o.y != null ? o.y : M.y, o.w || M.w, o.h || M.h);
    const s = sv("svg", { class: "k-abs", width: b.w, height: b.h, viewBox: o.viewBox || `0 0 ${b.w} ${b.h}`, style: `left:${b.x}px;top:${b.y}px;overflow:visible` });
    s.innerHTML = markup || "";
    (o.into || main).append(s);
    track(s, { ...o, enter: o.enter || "fade" });
    return s;
  };
  K.arrow = function (x1, y1, x2, y2, o = {}) {
    const c = col(o.color || "yellow"), wd = (o.width || 5) * u, hl = 18 * u;
    const ang = Math.atan2(y2 - y1, x2 - x1);
    const g = sv("g");
    const line = sv("path", { d: `M${x1} ${y1} L${x2 - Math.cos(ang) * hl * 0.6} ${y2 - Math.sin(ang) * hl * 0.6}`, stroke: c, "stroke-width": wd, fill: "none", "stroke-linecap": "round" });
    const head = sv("path", { d: `M${x2} ${y2} L${x2 - Math.cos(ang - 0.45) * hl} ${y2 - Math.sin(ang - 0.45) * hl} L${x2 - Math.cos(ang + 0.45) * hl} ${y2 - Math.sin(ang + 0.45) * hl} Z`, fill: c });
    g.append(line, head);
    ovl.append(g);
    track(g, { at: o.at || 0, until: o.until, keep: o.keep, enter: "fade", dur: 0.01 });
    K.draw(g, o.at || 0, o.dur || 0.6, { together: false });
    return g;
  };
  K.numberLine = function (o = {}) {
    const b = o.box || region(M.x + M.w * 0.05, M.y + M.h * 0.4, M.w * 0.9, M.h * 0.32);
    const s = svgBox(b, o);
    const from = o.from != null ? o.from : -3, to = o.to != null ? o.to : 3, step = o.step || 1;
    const X = (v) => 30 * u + ((v - from) / (to - from)) * (b.w - 60 * u), y0 = b.h * 0.45;
    const axis = sv("g");
    axis.append(sv("path", { d: `M${X(from) - 20 * u} ${y0} L${X(to) + 20 * u} ${y0}`, stroke: pal.text, "stroke-width": 4 * u, fill: "none", "stroke-linecap": "round" }));
    for (let v = from; v <= to + 1e-9; v += step) {
      axis.append(sv("path", { d: `M${X(v)} ${y0 - 12 * u} L${X(v)} ${y0 + 12 * u}`, stroke: pal.text, "stroke-width": 3 * u }));
      axis.append(svText(X(v), y0 + 46 * u, String(Math.round(v * 1000) / 1000).replace("-", "−"), { size: o.size || 34, color: "muted" }));
    }
    s.append(axis);
    const at = o.at || 0, until = o.until !== undefined ? o.until : sceneUntil(at);
    track(s, { at, until, enter: "fade", dur: 0.3 });
    K.draw(axis, at, o.dur || 1);
    (o.marks || []).forEach((m, k) => {
      const c = col(m.color || ["yellow", "pink", "green", "orange"][k % 4]);
      const g = sv("g");
      g.append(sv("circle", { cx: X(m.value), cy: y0, r: 14 * u, fill: c }));
      g.append(svText(X(m.value), y0 - (54 + (k % 2) * 46) * u, m.label != null ? m.label : String(m.value), { size: (o.size || 34) + 8, color: c, math: true, weight: 700 }));
      if (k % 2) g.append(sv("line", { x1: X(m.value), y1: y0 - 18 * u, x2: X(m.value), y2: y0 - 76 * u, stroke: c, "stroke-width": 2 * u }));
      s.append(g);
      track(g, { at: m.at != null ? m.at : at + 1 + k * 0.6, until, enter: "pop" });
    });
    return s;
  };
  K.plot = function (o = {}) {
    const b = o.box || region(M.x + M.w * 0.15, M.y + M.h * 0.02, M.w * 0.7, M.h * 0.96);
    const s = svgBox(b, o);
    const [x0, x1] = o.xr || [-5, 5], [y0, y1] = o.yr || [-5, 5];
    const X = (x) => ((x - x0) / (x1 - x0)) * b.w, Y = (y) => b.h - ((y - y0) / (y1 - y0)) * b.h;
    const at = o.at || 0, until = o.until !== undefined ? o.until : sceneUntil(at);
    const axes = sv("g");
    if (o.grid !== false) for (let x = Math.ceil(x0); x <= x1; x++) axes.append(sv("line", { x1: X(x), y1: 0, x2: X(x), y2: b.h, stroke: pal.muted, "stroke-opacity": 0.18, "stroke-width": 1.5 * u }));
    if (o.grid !== false) for (let y = Math.ceil(y0); y <= y1; y++) axes.append(sv("line", { x1: 0, y1: Y(y), x2: b.w, y2: Y(y), stroke: pal.muted, "stroke-opacity": 0.18, "stroke-width": 1.5 * u }));
    axes.append(sv("line", { x1: 0, y1: Y(0), x2: b.w, y2: Y(0), stroke: pal.text, "stroke-width": 3 * u }), sv("line", { x1: X(0), y1: 0, x2: X(0), y2: b.h, stroke: pal.text, "stroke-width": 3 * u }));
    s.append(axes);
    track(s, { at, until, enter: "fade", dur: 0.4 });
    const curves = o.curves || [{ fn: o.fn, points: o.points, color: o.color, label: o.label, at: o.curveAt }];
    curves.forEach((c, k) => {
      let pts = c.points;
      if (!pts && c.fn) { pts = []; for (let i = 0; i <= 200; i++) { const x = x0 + ((x1 - x0) * i) / 200; const y = c.fn(x); if (Number.isFinite(y)) pts.push([x, y]); } }
      if (!pts || !pts.length) return;
      const d = pts.map((p, i) => `${i ? "L" : "M"}${X(p[0]).toFixed(1)} ${clamp(Y(p[1]), -b.h, 2 * b.h).toFixed(1)}`).join(" ");
      const path = sv("path", { d, fill: "none", stroke: col(c.color || ["yellow", "pink", "green"][k % 3]), "stroke-width": 5 * u, "stroke-linecap": "round", "stroke-linejoin": "round" });
      s.append(path);
      K.draw(path, c.at != null ? c.at : at + 0.6, c.dur || 1.6);
      if (c.label) { const lb = svText(X(pts[pts.length - 1][0]) - 10 * u, Y(pts[pts.length - 1][1]) - 24 * u, c.label, { color: c.color || "yellow", anchor: "end", math: true, size: 30 }); s.append(lb); track(lb, { at: (c.at != null ? c.at : at + 0.6) + 1.2, until, enter: "fade" }); }
    });
    (o.dots || []).forEach((p) => { const g = sv("g"); g.append(sv("circle", { cx: X(p.x), cy: Y(p.y), r: 10 * u, fill: col(p.color || "pink") })); if (p.label) g.append(svText(X(p.x), Y(p.y) + 36 * u, p.label, { color: p.color || "pink", math: true, size: 26 })); s.append(g); track(g, { at: p.at != null ? p.at : at + 2, until, enter: "pop" }); });
    return s;
  };
  K.flow = function (items, o = {}) {
    const n = items.length, vertical = o.dir ? o.dir === "col" : portrait;
    const b = o.box || (vertical ? region(M.x + M.w * 0.1, M.y + M.h * 0.04, M.w * 0.8, M.h * 0.92) : region(M.x, M.y + M.h * 0.3, M.w, M.h * 0.34));
    const s = svgBox(b, o);
    const ats = [].concat(o.at != null ? o.at : 0);
    const until = o.until !== undefined ? o.until : sceneUntil(ats[0]);
    const gap = (vertical ? 50 : 70) * u;
    const bw = vertical ? Math.min(b.w, 620 * u) : (b.w - gap * (n - 1)) / n, bh = vertical ? Math.min((b.h - gap * (n - 1)) / n, 150 * u) : Math.min(b.h, 170 * u);
    const ox = vertical ? (b.w - bw) / 2 : 0, oy = vertical ? (b.h - (bh * n + gap * (n - 1))) / 2 : (b.h - bh) / 2;
    items.forEach((it, k) => {
      const text = typeof it === "string" ? it : it.text, c = col((it && it.color) || ["blue", "green", "orange", "pink", "yellow"][k % 5]);
      const x = ox + (vertical ? 0 : k * (bw + gap)), y = oy + (vertical ? k * (bh + gap) : 0);
      const g = sv("g");
      g.append(sv("rect", { x, y, width: bw, height: bh, rx: 16 * u, fill: pal.cardSolid, stroke: c, "stroke-width": 3 * u }));
      const fo = sv("foreignObject", { x, y, width: bw, height: bh });
      const d = K.el("div", { style: { width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", textAlign: "center", padding: px(10 * u), fontSize: px((o.size || 28) * u), color: pal.text, lineHeight: "1.25" } }, [rich(text)]);
      fo.append(d); g.append(fo);
      s.append(g);
      const t0 = ats[k] != null ? ats[k] : ats[ats.length - 1] + 0.9 * (k - ats.length + 1);
      track(g, { at: t0, until, enter: "pop" });
      if (k > 0) {
        const a = vertical ? [ox + bw / 2, y - gap + 8 * u, ox + bw / 2, y - 8 * u] : [x - gap + 8 * u, oy + bh / 2, x - 8 * u, oy + bh / 2];
        const ar = sv("g"); const ang = Math.atan2(a[3] - a[1], a[2] - a[0]), hl = 16 * u;
        ar.append(sv("path", { d: `M${a[0]} ${a[1]} L${a[2]} ${a[3]}`, stroke: pal.muted, "stroke-width": 4 * u, fill: "none" }),
          sv("path", { d: `M${a[2]} ${a[3]} L${a[2] - Math.cos(ang - 0.5) * hl} ${a[3] - Math.sin(ang - 0.5) * hl} L${a[2] - Math.cos(ang + 0.5) * hl} ${a[3] - Math.sin(ang + 0.5) * hl} Z`, fill: pal.muted }));
        s.append(ar); track(ar, { at: t0 - 0.3, until, enter: "fade", dur: 0.3 });
      }
    });
    return s;
  };
  K.timeline = function (items, o = {}) {
    const vertical = o.dir ? o.dir === "col" : portrait;
    const b = o.box || (vertical ? region(M.x + M.w * 0.08, M.y + M.h * 0.04, M.w * 0.84, M.h * 0.92) : region(M.x, M.y + M.h * 0.22, M.w, M.h * 0.56));
    const s = svgBox(b, o);
    const at = o.at || 0, until = o.until !== undefined ? o.until : sceneUntil(at);
    const n = items.length;
    const axis = vertical ? sv("path", { d: `M${b.w * 0.3} 0 L${b.w * 0.3} ${b.h}`, stroke: pal.muted, "stroke-width": 5 * u, fill: "none" }) : sv("path", { d: `M0 ${b.h / 2} L${b.w} ${b.h / 2}`, stroke: pal.muted, "stroke-width": 5 * u, fill: "none" });
    s.append(axis); track(axis, { at, until, enter: "fade", dur: 0.01 }); K.draw(axis, at, o.dur || 1);
    items.forEach((it, k) => {
      const c = col(it.color || ["yellow", "blue", "pink", "green", "orange"][k % 5]);
      const p = n === 1 ? 0.5 : (k + 0.5) / n;
      const g = sv("g");
      if (vertical) {
        const y = p * b.h, x = b.w * 0.3;
        g.append(sv("circle", { cx: x, cy: y, r: 13 * u, fill: c }), svText(x - 28 * u, y, String(it.year), { anchor: "end", color: it.color || c, weight: 700, size: 34 }));
        const fo = sv("foreignObject", { x: x + 30 * u, y: y - 60 * u, width: b.w * 0.68, height: 120 * u });
        fo.append(K.el("div", { style: { height: "100%", display: "flex", alignItems: "center", fontSize: px((o.size || 28) * u), color: pal.text, lineHeight: "1.25" } }, [rich(it.label)]));
        g.append(fo);
      } else {
        const x = p * b.w, y = b.h / 2, up = k % 2 === 0;
        g.append(sv("circle", { cx: x, cy: y, r: 13 * u, fill: c }), svText(x, up ? y + 44 * u : y - 44 * u, String(it.year), { color: it.color || c, weight: 700, size: 32 }));
        const lw = b.w / n - 20 * u;
        const fo = sv("foreignObject", { x: x - lw / 2, y: up ? y - 150 * u : y + 70 * u, width: lw, height: 110 * u });
        fo.append(K.el("div", { style: { height: "100%", display: "flex", alignItems: up ? "flex-end" : "flex-start", justifyContent: "center", textAlign: "center", fontSize: px((o.size || 26) * u), color: pal.text, lineHeight: "1.25" } }, [rich(it.label)]));
        g.append(fo);
      }
      s.append(g);
      track(g, { at: it.at != null ? it.at : at + 0.8 + k * 0.7, until, enter: "pop" });
    });
    return s;
  };
  K.factorTree = function (n, o = {}) {
    const steps = []; let m = n, p = 2;
    while (m > 1 && steps.length < 12) { while (m % p) p++; steps.push([p, m / p, m]); m = m / p; }
    const b = o.box || region(M.x + M.w * 0.25, M.y + M.h * 0.02, M.w * 0.5, M.h * 0.96);
    const s = svgBox(b, o);
    const at = o.at || 0, step = o.step || 0.8, until = o.until !== undefined ? o.until : sceneUntil(at);
    const levels = steps.length, dy = Math.min(b.h / (levels + 0.6), 150 * u), dx = Math.min(120 * u, b.w / (levels + 1.2));
    const R0 = Math.max(16 * u, Math.min(42 * u, dy * 0.4, dx * 0.62));   // node size follows the space
    const node = (x, y, v, prime, t0) => {
      const g = sv("g"), c = prime ? col(o.primeColor || "yellow") : pal.text;
      g.append(sv("circle", { cx: x, cy: y, r: R0, fill: prime ? "rgba(242,193,78,.14)" : "none", stroke: prime ? c : "none", "stroke-width": 3 * u }), svText(x, y, String(v), { color: prime ? c : "text", size: (R0 / u) * 1.05, weight: 700, math: true }));
      s.append(g); track(g, { at: t0, until, enter: "pop" });
    };
    let y = R0 + 8 * u, x = Math.max(R0 + dx * 0.8 + 4 * u, Math.min(b.w - R0 - 4 * u - dx * 0.8 * levels, b.w / 2 - dx * 0.4 * levels + 40 * u));
    node(x, y, n, steps.length === 0, at);
    steps.forEach(([pp, rest], k) => {
      const t0 = at + (k + 1) * step, ny = y + dy;
      const lx = x - dx * 0.8, rx = x + dx * 0.8;
      const lines = sv("g"); lines.append(sv("path", { d: `M${x} ${y + R0} L${lx} ${ny - R0} M${x} ${y + R0} L${rx} ${ny - R0}`, stroke: pal.muted, "stroke-width": 3 * u, fill: "none" }));
      s.append(lines); track(lines, { at: t0 - 0.2, until, enter: "fade", dur: 0.3 });
      node(lx, ny, pp, true, t0);
      if (k === steps.length - 1) node(rx, ny, rest, rest > 1, t0 + 0.15); else node(rx, ny, rest, false, t0 + 0.15);
      x = rx; y = ny;
    });
    if (steps[steps.length - 1] && steps[steps.length - 1][1] === 1) {/* n prime: tree of one */}
    s.factors = steps.map((x2) => x2[0]);
    return s;
  };

  /* ------------------------------------------------------------------ world + camera (history, places, big diagrams) */
  let lastWorld = null;
  K.world = function (o = {}) {
    const wb = o.full ? K.layout.stage : o.box || M;
    const ww = o.w || 1600, wh = o.h || 900;
    const host = K.el("div", { class: "k-world" }); place(host, wb);
    if (o.full) bgLayer.append(host); else (o.into || main).append(host);
    const svg = sv("svg", { width: wb.w, height: wb.h, style: "position:absolute;left:0;top:0" });
    const defs = sv("defs"), cam = sv("g"), g = sv("g");
    if (o.rounded !== false && !o.full) host.style.borderRadius = px(18 * u);
    cam.append(g); svg.append(defs, cam); host.append(svg);
    const pinLayer = K.el("div", { class: "k-layer" }); host.append(pinLayer);
    const pinSvg = sv("svg", { width: wb.w, height: wb.h, style: "position:absolute;left:0;top:0;overflow:visible" }); pinLayer.append(pinSvg);
    if (o.full) { const shade = K.el("div", { class: "k-layer", style: { background: "linear-gradient(180deg, rgba(0,0,0,.55), rgba(0,0,0,0) 9%, rgba(0,0,0,0) 80%, rgba(0,0,0,.45))" } }); host.append(shade); }
    const at = o.at || 0;
    track(host, { at, until: o.until, keep: o.keep, enter: o.enter || "fade", dur: o.dur || 0.6 });
    const s0 = Math.max(wb.w / ww, wb.h / wh) * (o.cover === false ? Math.min(wb.w / ww, wb.h / wh) / Math.max(wb.w / ww, wb.h / wh) : 1);
    let keys = [{ at: -1, x: ww / 2, y: wh / 2, zoom: 1, dur: 0 }];
    const view = (t) => {
      let st = { x: keys[0].x, y: keys[0].y, zoom: keys[0].zoom };
      for (let i = 1; i < keys.length; i++) {
        const k = keys[i]; if (t < k.at) break;
        const p = ease.inOut(clamp((t - k.at) / (k.dur || 1.4)));
        const z = Math.exp(lerp(Math.log(st.zoom), Math.log(k.zoom != null ? k.zoom : st.zoom), p));
        st = { x: lerp(st.x, k.x != null ? k.x : st.x, p), y: lerp(st.y, k.y != null ? k.y : st.y, p), zoom: z * (k.drift ? 1 + k.drift * Math.max(0, amb(t) - k.at - (k.dur || 1.4)) : 1) }; // drift: ambient
      }
      if (o.clamp !== false) { // never show past the edge of the world
        const s = s0 * st.zoom, hw = wb.w / (2 * s), hh = wb.h / (2 * s);
        st.x = hw * 2 >= ww ? ww / 2 : clamp(st.x, hw, ww - hw);
        st.y = hh * 2 >= wh ? wh / 2 : clamp(st.y, hh, wh - hh);
      }
      return st;
    };
    const project = (x, y, t) => { const v = view(t), s = s0 * v.zoom; return [wb.w / 2 + (x - v.x) * s, wb.h / 2 + (y - v.y) * s, s]; };
    const pins = [];
    tracks.push((t) => {
      const v = view(t), s = s0 * v.zoom;
      cam.setAttribute("transform", `translate(${wb.w / 2} ${wb.h / 2}) scale(${s}) translate(${-v.x} ${-v.y})`);
      pins.forEach((pn) => {
        const [x, y] = project(pn.x, pn.y, t);
        const inside = x > -20 && y > -20 && x < wb.w + 20 && y < wb.h + 20;
        const shown = inside && t >= pn.at && t < pn.until;
        const a = shown ? ease.inOut(clamp((t - pn.at) / 0.4)) * clamp((pn.until - t) / 0.3) : 0;
        const dx = pn.side === "left" ? -1 : pn.side === "right" ? 1 : 0, dy = pn.side === "top" ? -1 : pn.side === "bottom" ? 1 : 0;
        const L = pn.len * u, lx = x + dx * L, ly = y + dy * L;
        pn.dot.setAttribute("cx", x); pn.dot.setAttribute("cy", y); pn.ring.setAttribute("cx", x); pn.ring.setAttribute("cy", y);
        const pulse = a > 0 ? (amb(t) * 1.3) % 1 : 0; // the ring's pulse is ambient motion (still while hidden)
        pn.ring.setAttribute("r", String(f2((10 + 10 * pulse) * u))); pn.ring.style.opacity = String(a * (1 - pulse));
        pn.line.setAttribute("x1", x); pn.line.setAttribute("y1", y); pn.line.setAttribute("x2", lx); pn.line.setAttribute("y2", ly);
        [pn.dot, pn.line].forEach((e) => (e.style.opacity = String(a)));
        const r = pn.label.getBoundingClientRect(), lw = r.width / (stageScale || 1), lh = r.height / (stageScale || 1);
        let lxx = dx > 0 ? lx : dx < 0 ? lx - lw : lx - lw / 2, lyy = dy > 0 ? ly : dy < 0 ? ly - lh : ly - lh / 2;
        lxx = clamp(lxx, 6 * u, wb.w - lw - 6 * u); lyy = clamp(lyy, 6 * u, wb.h - lh - 6 * u);
        pn.label.style.left = px(lxx); pn.label.style.top = px(lyy); pn.label.style.opacity = String(a); pn.label.style.visibility = a > 0 ? "visible" : "hidden";
      });
    });
    const api = {
      el: host, svg, g, defs, w: ww, h: wh, box: wb,
      camera(list) { keys = [keys[0]].concat(list.slice().sort((a, b2) => a.at - b2.at)); const f = list[0]; if (f && f.at <= at + 0.01) keys[0] = { ...keys[0], x: f.x != null ? f.x : keys[0].x, y: f.y != null ? f.y : keys[0].y, zoom: f.zoom != null ? f.zoom : 1 }; return api; },
      pin(x, y, label, po = {}) {
        const c = col(po.color || "yellow");
        const dot = sv("circle", { r: 9 * u, fill: c }), ring = sv("circle", { fill: "none", stroke: c, "stroke-width": 3 * u }), line = sv("line", { stroke: c, "stroke-width": 3 * u });
        pinSvg.append(line, ring, dot);
        const lab = K.el("div", { class: "k-pin-label" }, [rich(label)]);
        if (po.sub) lab.append(K.el("small", {}, [rich(po.sub)]));
        lab.style.borderColor = c; lab.style.fontSize = px((po.size || (portrait ? 30 : 26)) * u);
        pinLayer.append(lab);
        const pat = po.at != null ? po.at : at;
        pins.push({ x, y, label: lab, dot, ring, line, at: pat, until: po.until !== undefined ? po.until : po.keep ? Infinity : sceneUntil(pat), side: po.side || "right", len: po.len || 70 });
        return api;
      },
      add(node) { g.append(node); return node; },
      project,
    };
    lastWorld = api;
    return api;
  };
  K.camera = (list) => { if (!lastWorld) return misuse("K.camera: make a K.world first"); lastWorld.camera(list); };
  K.pin = (x, y, label, o) => { if (!lastWorld) return misuse("K.pin: make a K.world first"); lastWorld.pin(x, y, label, o); };

  /* ------------------------------------------------------------------ art: flat illustration primitives (world units) */
  const A = (K.art = {});
  const INK = "#3B2A1E";
  const C = { marble: "#F3EEE4", marbleShade: "#D9D1C3", sand: "#D9A566", sandShade: "#B9854A", stone: "#C8B79B", stoneShade: "#A8977B", brick: "#B65A3C", brickShade: "#8E4128", wood: "#8B5A2B", roof: "#A23E2D", green: "#6A9E4F", greenDark: "#4C7A38", water: "#4D93C7", waterLight: "#8CC3E6", sky: "#8FCBEF", skyWarm: "#FCE2BE", gold: "#D9A520", dark: "#4A3A2E" };
  A.colors = C;
  const shade = (hex, f) => { const n = parseInt(hex.slice(1), 16); let r = n >> 16, g = (n >> 8) & 255, b = n & 255; r = Math.round(r * f); g = Math.round(g * f); b = Math.round(b * f); return `rgb(${clamp(r, 0, 255)},${clamp(g, 0, 255)},${clamp(b, 0, 255)})`; };
  A.shade = shade;
  const sw = (o, w) => o.stroke != null ? o.stroke : Math.max(1.4, (w || 100) * 0.012);
  const G = (o, cls) => {
    const g = sv("g", { class: "k-art" + (cls ? " k-art-" + cls : "") });
    const into = o.into || (lastWorld && lastWorld.g);
    if (!into) misuse("K.art: make a K.world first, or pass {into}"); else into.append(g);
    return g;
  };
  const finish = (g, o) => { if (o.at != null) track(g, { at: o.at, until: o.until, keep: o.keep !== false, enter: o.enter || "draw", dur: o.dur }); return g; };
  const P = (g, d, fill, o, extra = {}) => { const e = sv("path", { d, fill, stroke: o.ink || INK, "stroke-width": extra.sw != null ? extra.sw : sw(o, o.w), "stroke-linejoin": "round", "stroke-linecap": "round", ...extra.attrs }); g.append(e); return e; };
  const R = (g, x, y, w, h, fill, o, extra = {}) => P(g, `M${x} ${y} h${w} v${h} h${-w} Z`, fill, o, extra);

  A.sky = (o = {}) => { const g = G(o, "sky"); const w = o.w || (lastWorld ? lastWorld.w : 1600), h = o.h || (lastWorld ? lastWorld.h : 900); const id = uid("sky"); const lg = sv("linearGradient", { id, x1: 0, y1: 0, x2: 0, y2: 1 }); lg.append(sv("stop", { offset: "0", "stop-color": o.top || C.sky }), sv("stop", { offset: "1", "stop-color": o.bottom || C.skyWarm })); (lastWorld ? lastWorld.defs : g).append(lg); g.append(sv("rect", { x: o.x || 0, y: o.y || 0, width: w, height: h, fill: `url(#${id})` })); return finish(g, { ...o, enter: o.enter || "fade" }); };
  A.ground = (o = {}) => { const g = G(o, "ground"); const w = o.w || (lastWorld ? lastWorld.w : 1600), y = o.y != null ? o.y : 700, h = o.h || 300; R(g, o.x || 0, y, w, h, o.color || "#C9B48A", { ...o, w: 0, stroke: 0 }); if (o.grass !== false) R(g, o.x || 0, y, w, Math.min(18, h), o.grassColor || C.green, { ...o, stroke: 0 }); return finish(g, { ...o, enter: o.enter || "fade" }); };
  A.sun = (o = {}) => { const g = G(o, "sun"); const x = o.x || 1300, y = o.y || 160, r = o.r || 60; for (let k = 0; k < 12; k++) { const a = (k / 12) * Math.PI * 2; P(g, `M${x + Math.cos(a) * r * 1.3} ${y + Math.sin(a) * r * 1.3} L${x + Math.cos(a) * r * 1.65} ${y + Math.sin(a) * r * 1.65}`, "none", { ...o, ink: o.color || "#F6B93B" }, { sw: r * 0.08 }); } g.append(sv("circle", { cx: x, cy: y, r, fill: o.color || "#F9C74F", stroke: "#E9A23B", "stroke-width": r * 0.05 })); return finish(g, o); };
  A.cloud = (o = {}) => { const g = G(o, "cloud"); const x = o.x || 300, y = o.y || 180, w = o.w || 220, h = w * 0.38; P(g, `M${x - w / 2} ${y} a${h * 0.5} ${h * 0.5} 0 0 1 ${w * 0.22} ${-h * 0.55} a${h * 0.62} ${h * 0.62} 0 0 1 ${w * 0.42} ${-h * 0.2} a${h * 0.5} ${h * 0.5} 0 0 1 ${w * 0.36} ${h * 0.75} Z`, o.color || "#FFFFFF", { ...o, ink: "#E3EDF5" }); return finish(g, { ...o, enter: o.enter || "fade" }); };
  A.hills = (o = {}) => { const g = G(o, "hills"); const w = o.w || 1600, y = o.y || 650, h = o.h || 160, x0 = o.x || 0; const r = K.rand(o.seed || 7); let d = `M${x0} ${y}`; const n = o.n || 4; for (let k = 0; k < n; k++) { const x1 = x0 + (w * (k + 0.5)) / n, x2 = x0 + (w * (k + 1)) / n; d += ` Q${x1} ${y - h * (0.6 + 0.4 * r())} ${x2} ${y}`; } d += ` L${x0 + w} ${y + h} L${x0} ${y + h} Z`; P(g, d, o.color || "#9DB77A", { ...o, w, stroke: o.stroke != null ? o.stroke : 3 }); return finish(g, { ...o, enter: o.enter || "fade" }); };
  A.water = (o = {}) => { const g = G(o, "water"); const x = o.x || 0, y = o.y || 760, w = o.w || 1600, h = o.h || 140; R(g, x, y, w, h, o.color || C.water, { ...o, stroke: 0 }); const r = K.rand(o.seed || 3); for (let k = 0; k < Math.round(w / 90); k++) { const xx = x + r() * w, yy = y + 12 + r() * (h - 24), l = 30 + r() * 40; P(g, `M${xx} ${yy} q${l / 4} -6 ${l / 2} 0 t${l / 2} 0`, "none", { ...o, ink: C.waterLight }, { sw: 3 }); } return finish(g, { ...o, enter: o.enter || "fade" }); };
  A.tree = (o = {}) => { const g = G(o, "tree"); const x = o.x || 200, y = o.y || 700, h = o.h || 180; if (o.style === "cypress") { R(g, x - h * 0.03, y - h * 0.12, h * 0.06, h * 0.12, C.wood, o); P(g, `M${x} ${y - h} C${x + h * 0.14} ${y - h * 0.7} ${x + h * 0.12} ${y - h * 0.25} ${x} ${y - h * 0.1} C${x - h * 0.12} ${y - h * 0.25} ${x - h * 0.14} ${y - h * 0.7} ${x} ${y - h} Z`, o.color || C.greenDark, { ...o, w: h * 0.4 }); } else { R(g, x - h * 0.05, y - h * 0.45, h * 0.1, h * 0.45, C.wood, { ...o, w: h * 0.5 }); [[0, -0.7, 0.32], [-0.2, -0.55, 0.24], [0.2, -0.55, 0.24]].forEach(([dx, dy, r]) => g.append(sv("circle", { cx: x + dx * h, cy: y + dy * h, r: r * h, fill: o.color || C.green, stroke: INK, "stroke-width": sw(o, h * 0.5) }))); } return finish(g, o); };
  A.palm = (o = {}) => { const g = G(o, "palm"); const x = o.x || 200, y = o.y || 700, h = o.h || 220; P(g, `M${x} ${y} Q${x + h * 0.12} ${y - h * 0.5} ${x + h * 0.05} ${y - h}`, "none", { ...o, ink: C.wood }, { sw: h * 0.05 }); for (let k = 0; k < 6; k++) { const a = -Math.PI / 2 + (k - 2.5) * 0.5; const ex = x + h * 0.05 + Math.cos(a) * h * 0.4, ey = y - h + Math.sin(a) * h * 0.2 + h * 0.12; P(g, `M${x + h * 0.05} ${y - h} Q${(x + h * 0.05 + ex) / 2} ${y - h - h * 0.12} ${ex} ${ey}`, "none", { ...o, ink: C.greenDark }, { sw: h * 0.035 }); } return finish(g, o); };
  A.person = (o = {}) => { const g = G(o, "person"); const x = o.x || 400, y = o.y || 700, h = o.h || 80, c = o.color || "#5B4636"; g.append(sv("circle", { cx: x, cy: y - h * 0.88, r: h * 0.11, fill: c })); const pose = o.pose || "stand"; const legs = pose === "walk" ? `M${x} ${y - h * 0.42} L${x - h * 0.14} ${y} M${x} ${y - h * 0.42} L${x + h * 0.14} ${y}` : `M${x - h * 0.05} ${y - h * 0.42} L${x - h * 0.07} ${y} M${x + h * 0.05} ${y - h * 0.42} L${x + h * 0.07} ${y}`; P(g, `M${x - h * 0.12} ${y - h * 0.74} Q${x} ${y - h * 0.8} ${x + h * 0.12} ${y - h * 0.74} L${x + h * 0.1} ${y - h * 0.4} L${x - h * 0.1} ${y - h * 0.4} Z`, c, { ...o, ink: c, w: h }); P(g, legs, "none", { ...o, ink: c }, { sw: h * 0.07 }); const arms = pose === "point" ? `M${x + h * 0.1} ${y - h * 0.7} L${x + h * 0.4} ${y - h * 0.82}` : pose === "raise" ? `M${x - h * 0.1} ${y - h * 0.7} L${x - h * 0.2} ${y - h * 1.02} M${x + h * 0.1} ${y - h * 0.7} L${x + h * 0.2} ${y - h * 1.02}` : `M${x - h * 0.11} ${y - h * 0.7} L${x - h * 0.17} ${y - h * 0.44} M${x + h * 0.11} ${y - h * 0.7} L${x + h * 0.17} ${y - h * 0.44}`; P(g, arms, "none", { ...o, ink: c }, { sw: h * 0.06 }); if (pose === "carry") R(g, x - h * 0.16, y - h * 1.1, h * 0.32, h * 0.14, C.stone, o); return finish(g, o); };
  A.crowd = (o = {}) => { const g = G(o, "crowd"); const r = K.rand(o.seed || 11), n = o.n || 8, x = o.x || 400, y = o.y || 720, w = o.w || 400, h = o.h || 70; const cols = ["#5B4636", "#7A4E2D", "#3E5568", "#6B3E5A", "#4A5D3A"]; for (let k = 0; k < n; k++) A.person({ into: g, x: x - w / 2 + r() * w, y: y + r() * 10, h: h * (0.85 + r() * 0.3), color: cols[k % cols.length], pose: ["stand", "walk", "stand", "point"][Math.floor(r() * 4)] }); return finish(g, o); };
  A.brickWall = (o = {}) => { const g = G(o, "brickwall"); const x = o.x || 400, y = o.y || 700, w = o.w || 400, h = o.h || 200, c = o.color || C.brick; R(g, x - w / 2, y - h, w, h, c, o); const bh = o.brick || Math.max(14, h / 12), bw = bh * 2.4; const lines = sv("g", { stroke: shade(c.startsWith("#") ? c : C.brick, 0.7), "stroke-width": Math.max(1, bh * 0.08), fill: "none" }); for (let yy = y - bh, row = 0; yy > y - h; yy -= bh, row++) { lines.append(sv("line", { x1: x - w / 2, y1: yy, x2: x + w / 2, y2: yy })); for (let xx = x - w / 2 + (row % 2 ? bw / 2 : 0); xx < x + w / 2; xx += bw) lines.append(sv("line", { x1: xx, y1: yy, x2: xx, y2: yy + bh })); } g.append(lines); return finish(g, o); };
  A.block = (o = {}) => {
    const g = G(o, "block"); const x = o.x || 800, y = o.y || 700, w = o.w || 400, h = o.h || 300, c = o.color || C.marble, sh = o.shade || C.marbleShade;
    R(g, x - w / 2, y - h, w, h, c, o);
    if (o.chamfer) { P(g, `M${x - w / 2} ${y - h} h${w * 0.1} v${h} h${-w * 0.1} Z`, sh, o); P(g, `M${x + w / 2} ${y - h} h${-w * 0.1} v${h} h${w * 0.1} Z`, sh, o); }
    if (o.cornice !== false) R(g, x - w / 2 - w * 0.02, y - h - h * 0.05, w * 1.04, h * 0.05, sh, o);
    const ar = (cx, by, aw, ah) => { const st = o.archStyle || "pointed"; P(g, archPath(cx, by, aw, ah, st), o.opening || "#8C7B66", o); };
    if (o.iwan) { const iw = w * 0.34, ih = h * 0.86; R(g, x - iw / 2 - w * 0.03, y - ih - h * 0.06, iw + w * 0.06, ih + h * 0.06, sh, o); ar(x, y, iw * 0.78, ih * 0.88); }
    const tiers = o.tiers || 2, per = o.arches != null ? o.arches : 1;
    if (per > 0) { const sideW = (w * (o.iwan ? 0.33 : 1)) / (o.iwan ? 1 : 1); for (let s2 = -1; s2 <= 1; s2 += 2) { if (!o.iwan && s2 === 1) break; for (let t2 = 0; t2 < tiers; t2++) for (let k = 0; k < per; k++) { const span = o.iwan ? sideW : w * 0.9; const x0 = o.iwan ? (s2 < 0 ? x - w / 2 + w * (o.chamfer ? 0.1 : 0.03) : x + w * 0.2) : x - w * 0.45; const cw = span / per; const cx = x0 + cw * (k + 0.5) - (o.iwan && s2 > 0 ? 0 : 0); const th = (h * 0.86) / tiers; ar(cx, y - t2 * th - h * 0.04, cw * 0.55, th * 0.78); } } }
    if (o.windows) { const n = o.windows, r = Math.max(1, o.rows || 2); for (let rr = 0; rr < r; rr++) for (let k = 0; k < n; k++) if (!(o.door && rr === r - 1 && Math.abs(x - w / 2 + (w / n) * (k + 0.5) - x) < w * 0.16)) R(g, x - w / 2 + (w / n) * (k + 0.3), y - h + (h / r) * (rr + 0.25), (w / n) * 0.4, (h / r) * 0.45, "#5E7C96", o); }
    if (o.door) { P(g, archPath(x, y, w * 0.18, h * 0.42, o.archStyle || "round"), o.opening || C.dark, o); }
    return finish(g, o);
  };
  const archPath = (cx, by, w, h, st) => {
    const l = cx - w / 2, r = cx + w / 2;
    if (st === "round") return `M${l} ${by} V${by - h + w / 2} A${w / 2} ${w / 2} 0 0 1 ${r} ${by - h + w / 2} V${by} Z`;
    if (st === "horseshoe") return `M${l + w * 0.08} ${by} V${by - h + w * 0.55} A${w * 0.55} ${w * 0.55} 0 1 1 ${r - w * 0.08} ${by - h + w * 0.55} V${by} Z`;
    return `M${l} ${by} V${by - h * 0.62} Q${l} ${by - h * 0.9} ${cx} ${by - h} Q${r} ${by - h * 0.9} ${r} ${by - h * 0.62} V${by} Z`;
  };
  A.archPath = archPath;
  A.arch = (o = {}) => { const g = G(o, "arch"); const x = o.x || 800, y = o.y || 700, w = o.w || 160, h = o.h || 240; if (o.frame !== false) R(g, x - w * 0.62, y - h * 1.08, w * 1.24, h * 1.08, o.color || C.marble, o); P(g, archPath(x, y, w, h, o.style || "pointed"), o.opening || "#8C7B66", o); return finish(g, o); };
  A.dome = (o = {}) => {
    const g = G(o, "dome"); const x = o.x || 800, y = o.y || 400, w = o.w || 300, h = o.h || 320, c = o.color || C.marble, st = o.style || "onion";
    let base = y;
    if (o.drum !== false && st === "onion") { const dh = h * 0.16; R(g, x - w * 0.4, y - dh, w * 0.8, dh, o.shade || C.marbleShade, o); base = y - dh; }
    const hh = (st === "onion" && o.drum !== false) ? h * 0.84 : h;
    let d;
    if (st === "onion") d = `M${x - w * 0.4} ${base} C${x - w * 0.62} ${base - hh * 0.28} ${x - w * 0.56} ${base - hh * 0.66} ${x - w * 0.09} ${base - hh * 0.86} Q${x} ${base - hh * 0.93} ${x} ${base - hh} Q${x} ${base - hh * 0.93} ${x + w * 0.09} ${base - hh * 0.86} C${x + w * 0.56} ${base - hh * 0.66} ${x + w * 0.62} ${base - hh * 0.28} ${x + w * 0.4} ${base} Z`;
    else d = `M${x - w / 2} ${base} A${w / 2} ${hh} 0 0 1 ${x + w / 2} ${base} Z`;
    P(g, d, c, o);
    // shading crescent on the right
    if (st === "onion") P(g, `M${x + w * 0.12} ${base} C${x + w * 0.45} ${base - hh * 0.3} ${x + w * 0.36} ${base - hh * 0.66} ${x + w * 0.09} ${base - hh * 0.86} C${x + w * 0.56} ${base - hh * 0.66} ${x + w * 0.62} ${base - hh * 0.28} ${x + w * 0.4} ${base} Z`, o.shade || C.marbleShade, { ...o, stroke: 0 });
    if (st === "ribbed") for (let k = 1; k < 6; k++) { const f = k / 6 - 0.5; P(g, `M${x + f * w} ${base} Q${x + f * w * 0.6} ${base - hh * 0.8} ${x} ${base - hh}`, "none", o, { sw: sw(o, w) * 0.7 }); }
    if (o.finial !== false) { const top = base - hh; P(g, `M${x} ${top} L${x} ${top - h * 0.16}`, "none", { ...o, ink: C.gold }, { sw: w * 0.02 }); g.append(sv("circle", { cx: x, cy: top - h * 0.05, r: w * 0.025, fill: C.gold })); g.append(sv("circle", { cx: x, cy: top - h * 0.1, r: w * 0.02, fill: C.gold })); P(g, `M${x - w * 0.03} ${top - h * 0.17} Q${x} ${top - h * 0.12} ${x + w * 0.03} ${top - h * 0.17}`, "none", { ...o, ink: C.gold }, { sw: w * 0.012 }); }
    return finish(g, o);
  };
  A.chhatri = (o = {}) => { const g = G(o, "chhatri"); const x = o.x || 600, y = o.y || 500, w = o.w || 90, h = o.h || 130, c = o.color || C.marble; R(g, x - w / 2, y - h * 0.08, w, h * 0.08, o.shade || C.marbleShade, { ...o, w }); for (const f of [-0.38, -0.13, 0.13, 0.38]) R(g, x + f * w - w * 0.04, y - h * 0.5, w * 0.08, h * 0.42, c, { ...o, w }); R(g, x - w * 0.56, y - h * 0.56, w * 1.12, h * 0.07, o.shade || C.marbleShade, { ...o, w }); A.dome({ into: g, x, y: y - h * 0.56, w: w * 0.8, h: h * 0.46, color: c, drum: false, style: "onion", stroke: sw(o, w) }); return finish(g, o); };
  A.minaret = (o = {}) => { const g = G(o, "minaret"); const x = o.x || 300, y = o.y || 700, w = o.w || 60, h = o.h || 520, c = o.color || C.marble; const tiers = o.tiers || 3, top = y - h * 0.8; P(g, `M${x - w / 2} ${y} L${x - w * 0.38} ${top} L${x + w * 0.38} ${top} L${x + w / 2} ${y} Z`, c, { ...o, w }); P(g, `M${x + w * 0.12} ${y} L${x + w * 0.1} ${top} L${x + w * 0.38} ${top} L${x + w / 2} ${y} Z`, o.shade || C.marbleShade, { ...o, w, stroke: 0 }); for (let k = 1; k <= tiers; k++) { const yy = y - (h * 0.8 * k) / tiers; const ww = w * (1.45 - 0.08 * k); R(g, x - ww / 2, yy - h * 0.015, ww, h * 0.03, o.shade || C.marbleShade, { ...o, w }); } A.chhatri({ into: g, x, y: top, w: w * 1.3, h: h * 0.2, color: c, stroke: sw(o, w) }); return finish(g, o); };
  A.tower = (o = {}) => { const g = G(o, "tower"); const x = o.x || 400, y = o.y || 700, w = o.w || 120, h = o.h || 400, c = o.color || C.stone; R(g, x - w / 2, y - h, w, h, c, o); R(g, x + w * 0.15, y - h, w * 0.35, h, o.shade || C.stoneShade, { ...o, stroke: 0 }); const top = o.top || "battlement"; if (top === "cone") P(g, `M${x - w * 0.6} ${y - h} L${x} ${y - h - w * 1.1} L${x + w * 0.6} ${y - h} Z`, o.roof || C.roof, o); else if (top === "battlement") { for (let k = 0; k < 4; k++) R(g, x - w / 2 + (w / 4) * k + w * 0.03, y - h - w * 0.16, w / 4 - w * 0.06, w * 0.16, c, o); } else R(g, x - w * 0.56, y - h - w * 0.08, w * 1.12, w * 0.08, o.shade || C.stoneShade, o); for (let k = 0; k < Math.floor(h / (w * 1.4)); k++) P(g, archPath(x, y - h * 0.12 - k * w * 1.4, w * 0.22, w * 0.42, "round"), C.dark, o); return finish(g, o); };
  A.pyramid = (o = {}) => { const g = G(o, "pyramid"); const x = o.x || 800, y = o.y || 700, w = o.w || 600, h = o.h || 380, c = o.color || C.sand; P(g, `M${x - w / 2} ${y} L${x} ${y - h} L${x + w * 0.12} ${y} Z`, c, o); P(g, `M${x + w * 0.12} ${y} L${x} ${y - h} L${x + w / 2} ${y} Z`, o.shade || C.sandShade, o); if (o.detail !== false) { const lines = sv("g", { stroke: shade(C.sandShade, 0.85), "stroke-width": sw(o, w) * 0.5, fill: "none" }); for (let k = 1; k < 10; k++) { const f = k / 10, yy = y - h * f; lines.append(sv("line", { x1: x - (w / 2) * (1 - f), y1: yy, x2: x + (w / 2) * (1 - f), y2: yy })); } g.append(lines); } return finish(g, o); };
  A.ziggurat = (o = {}) => { const g = G(o, "ziggurat"); const x = o.x || 800, y = o.y || 700, w = o.w || 600, h = o.h || 300, n = o.tiers || 3, c = o.color || "#C49A6C"; let yy = y; for (let k = 0; k < n; k++) { const ww = w * (1 - k * 0.26), hh = h / n; P(g, `M${x - ww / 2} ${yy} L${x - ww / 2 + hh * 0.15} ${yy - hh} L${x + ww / 2 - hh * 0.15} ${yy - hh} L${x + ww / 2} ${yy} Z`, k % 2 ? shade(c, 0.9) : c, o); yy -= hh; } P(g, `M${x - w * 0.05} ${y} L${x - w * 0.04} ${y - h} L${x + w * 0.04} ${y - h} L${x + w * 0.05} ${y} Z`, shade(c, 0.78), o); return finish(g, o); };
  A.stupa = (o = {}) => { const g = G(o, "stupa"); const x = o.x || 800, y = o.y || 700, w = o.w || 500, h = o.h || 380, c = o.color || "#EDE6D6"; R(g, x - w / 2, y - h * 0.1, w, h * 0.1, C.stone, o); R(g, x - w * 0.42, y - h * 0.2, w * 0.84, h * 0.1, C.stoneShade, o); P(g, `M${x - w * 0.38} ${y - h * 0.2} A${w * 0.38} ${h * 0.45} 0 0 1 ${x + w * 0.38} ${y - h * 0.2} Z`, c, o); R(g, x - w * 0.06, y - h * 0.72, w * 0.12, h * 0.08, C.stone, o); P(g, `M${x} ${y - h * 0.72} L${x} ${y - h}`, "none", o, { sw: w * 0.012 }); for (let k = 0; k < 3; k++) R(g, x - w * (0.09 - k * 0.02), y - h * (0.8 + k * 0.07), w * (0.18 - k * 0.04), h * 0.025, C.gold, o); return finish(g, o); };
  A.templeShikhara = (o = {}) => { const g = G(o, "shikhara"); const x = o.x || 800, y = o.y || 700, w = o.w || 300, h = o.h || 500, c = o.color || "#D7A77A"; R(g, x - w * 0.6, y - h * 0.06, w * 1.2, h * 0.06, shade(c, 0.85), o); R(g, x - w * 0.45, y - h * 0.28, w * 0.9, h * 0.22, c, o); P(g, archPath(x, y - h * 0.06, w * 0.22, h * 0.17, "round"), C.dark, o); const by = y - h * 0.28; P(g, `M${x - w * 0.42} ${by} C${x - w * 0.44} ${by - h * 0.3} ${x - w * 0.26} ${by - h * 0.55} ${x - w * 0.12} ${by - h * 0.62} L${x + w * 0.12} ${by - h * 0.62} C${x + w * 0.26} ${by - h * 0.55} ${x + w * 0.44} ${by - h * 0.3} ${x + w * 0.42} ${by} Z`, c, o); if (o.detail !== false) for (let k = 1; k < 8; k++) { const f = k / 8, yy = by - h * 0.62 * f; const half = w * (0.42 - 0.3 * Math.pow(f, 1.6)); P(g, `M${x - half} ${yy} L${x + half} ${yy}`, "none", { ...o, ink: shade(c, 0.7) }, { sw: sw(o, w) * 0.6 }); } g.append(sv("ellipse", { cx: x, cy: by - h * 0.64, rx: w * 0.16, ry: h * 0.035, fill: shade(c, 0.9), stroke: INK, "stroke-width": sw(o, w) })); P(g, `M${x - w * 0.05} ${by - h * 0.67} Q${x} ${by - h * 0.76} ${x + w * 0.05} ${by - h * 0.67} Z`, C.gold, o); return finish(g, o); };
  A.gate = (o = {}) => { const g = G(o, "gate"); const x = o.x || 800, y = o.y || 700, w = o.w || 360, h = o.h || 360, c = o.color || "#B5523B"; R(g, x - w / 2, y - h, w, h, c, o); R(g, x - w / 2 - w * 0.03, y - h - h * 0.06, w * 1.06, h * 0.06, shade(c, 0.8), o); P(g, archPath(x, y, w * 0.42, h * 0.72, o.archStyle || "pointed"), C.dark, o); if (o.domes) for (const f of [-0.38, 0, 0.38]) A.chhatri({ into: g, x: x + f * w, y: y - h - h * 0.06, w: w * 0.16, h: h * 0.24, color: o.domeColor || C.marble }); return finish(g, o); };
  A.roof = (o = {}) => { const g = G(o, "roof"); const x = o.x || 800, y = o.y || 400, w = o.w || 400, h = o.h || 160, c = o.color || C.roof, st = o.style || "sloped"; if (st === "flat") R(g, x - w / 2, y - h * 0.2, w, h * 0.2, c, o); else if (st === "pagoda") { for (let k = 0; k < (o.tiers || 3); k++) { const ww = w * (1 - k * 0.22), yy = y - k * h * 0.33; P(g, `M${x - ww / 2} ${yy} Q${x - ww * 0.3} ${yy - h * 0.14} ${x - ww * 0.22} ${yy - h * 0.26} L${x + ww * 0.22} ${yy - h * 0.26} Q${x + ww * 0.3} ${yy - h * 0.14} ${x + ww / 2} ${yy} Z`, c, o); } } else P(g, `M${x - w / 2} ${y} L${x} ${y - h} L${x + w / 2} ${y} Z`, c, o); return finish(g, o); };
  A.window = (o = {}) => { const g = G(o, "window"); const x = o.x || 800, y = o.y || 500, w = o.w || 60, h = o.h || 90, st = o.style || "arch"; if (st === "rect") R(g, x - w / 2, y - h, w, h, o.color || "#5E7C96", o); else P(g, archPath(x, y, w, h, st === "jali" ? "pointed" : "round"), o.color || (st === "jali" ? C.marbleShade : "#5E7C96"), o); if (st === "jali") { const l = sv("g", { stroke: INK, "stroke-width": sw(o, w) * 0.5 }); for (let k = -3; k <= 3; k++) { l.append(sv("line", { x1: x - w / 2, y1: y - h * 0.5 + (k * h) / 8, x2: x + w / 2, y2: y - h * 0.5 + (k * h) / 8 + w })); } g.append(l); } return finish(g, o); };
  A.stairs = (o = {}) => { const g = G(o, "stairs"); const x = o.x || 800, y = o.y || 700, w = o.w || 200, h = o.h || 80, n = o.steps || 5; for (let k = 0; k < n; k++) R(g, x - w / 2 + (k * w * 0.06), y - (h / n) * (k + 1), w - k * w * 0.12, h / n, k % 2 ? C.stoneShade : C.stone, o); return finish(g, o); };
  A.boat = (o = {}) => { const g = G(o, "boat"); const x = o.x || 600, y = o.y || 780, w = o.w || 200; P(g, `M${x - w / 2} ${y - w * 0.12} L${x + w / 2} ${y - w * 0.12} Q${x + w * 0.4} ${y} ${x + w * 0.3} ${y} L${x - w * 0.3} ${y} Q${x - w * 0.4} ${y} ${x - w / 2} ${y - w * 0.12} Z`, C.wood, o); P(g, `M${x} ${y - w * 0.12} L${x} ${y - w * 0.75}`, "none", o, { sw: w * 0.02 }); P(g, `M${x + w * 0.02} ${y - w * 0.72} L${x + w * 0.32} ${y - w * 0.2} L${x + w * 0.02} ${y - w * 0.2} Z`, "#F4F1E8", o); return finish(g, o); };
  A.wheel = (o = {}) => { const g = G(o, "wheel"); const x = o.x || 800, y = o.y || 500, r = o.r || 120, n = o.spokes || 8, c = o.color || C.stone; g.append(sv("circle", { cx: x, cy: y, r, fill: "none", stroke: c, "stroke-width": r * 0.12 })); g.append(sv("circle", { cx: x, cy: y, r: r * 0.94, fill: "none", stroke: INK, "stroke-width": sw(o, r) })); for (let k = 0; k < n; k++) { const a = (k / n) * Math.PI * 2; P(g, `M${x} ${y} L${x + Math.cos(a) * r * 0.9} ${y + Math.sin(a) * r * 0.9}`, "none", { ...o, ink: shade(C.stoneShade, 0.8) }, { sw: r * 0.04 }); } g.append(sv("circle", { cx: x, cy: y, r: r * 0.14, fill: shade(C.stone, 0.9), stroke: INK, "stroke-width": sw(o, r) })); return finish(g, o); };
  A.column = (o = {}) => { const g = G(o, "column"); const x = o.x || 400, y = o.y || 700, w = o.w || 50, h = o.h || 300, c = o.color || C.marble, st = o.style || "doric"; R(g, x - w * 0.7, y - h * 0.05, w * 1.4, h * 0.05, o.shade || C.marbleShade, { ...o, w }); R(g, x - w / 2, y - h * 0.9, w, h * 0.85, c, { ...o, w }); if (st !== "indian") for (const f of [-0.25, 0, 0.25]) P(g, `M${x + f * w} ${y - h * 0.88} L${x + f * w} ${y - h * 0.07}`, "none", { ...o, ink: o.shade || C.marbleShade }, { sw: w * 0.05 }); if (st === "ionic") { R(g, x - w * 0.75, y - h * 0.97, w * 1.5, h * 0.07, c, { ...o, w }); g.append(sv("circle", { cx: x - w * 0.68, cy: y - h * 0.92, r: w * 0.16, fill: c, stroke: INK, "stroke-width": sw(o, w) })); g.append(sv("circle", { cx: x + w * 0.68, cy: y - h * 0.92, r: w * 0.16, fill: c, stroke: INK, "stroke-width": sw(o, w) })); } else if (st === "indian") { for (let k = 0; k < 3; k++) R(g, x - w * 0.62, y - h * (0.3 + k * 0.22), w * 1.24, h * 0.04, o.shade || C.marbleShade, { ...o, w }); P(g, `M${x - w / 2} ${y - h * 0.9} Q${x - w * 1.1} ${y - h * 0.92} ${x - w * 1.0} ${y - h} L${x + w * 1.0} ${y - h} Q${x + w * 1.1} ${y - h * 0.92} ${x + w / 2} ${y - h * 0.9} Z`, c, { ...o, w }); } else R(g, x - w * 0.68, y - h, w * 1.36, h * 0.1, c, { ...o, w }); return finish(g, o); };
  A.garden = (o = {}) => {
    const g = G(o, "garden"); const x = o.x || 800, y = o.y || 800, w = o.w || 700, h = o.h || 200;
    if ((o.view || "front") === "plan") {
      R(g, x - w / 2, y - h, w, h, C.green, o);
      const cw = w * 0.05;
      R(g, x - cw / 2, y - h, cw, h, C.water, o); R(g, x - w / 2, y - h / 2 - cw / 2, w, cw, C.water, o);
      for (const qx of [-1, 1]) for (const qy of [-1, 1]) { const cx = x + qx * w / 4, cy = y - h / 2 + qy * h / 4; P(g, `M${cx - w * 0.006} ${cy - h / 4 + h * 0.03} V${cy + h / 4 - h * 0.03} M${cx - w / 4 + w * 0.03} ${cy} H${cx + w / 4 - w * 0.03}`, "none", { ...o, ink: C.marbleShade }, { sw: w * 0.008 }); for (const tx of [-1, 1]) for (const ty of [-1, 1]) g.append(sv("circle", { cx: cx + tx * w * 0.12, cy: cy + ty * h * 0.12, r: w * 0.02, fill: C.greenDark })); }
      R(g, x - w * 0.07, y - h / 2 - w * 0.07, w * 0.14, w * 0.14, C.marble, o); R(g, x - w * 0.045, y - h / 2 - w * 0.045, w * 0.09, w * 0.09, C.waterLight, o);
    } else {
      P(g, `M${x - w / 2} ${y} L${x - w * 0.36} ${y - h} L${x + w * 0.36} ${y - h} L${x + w / 2} ${y} Z`, C.green, o);
      P(g, `M${x - w * 0.06} ${y} L${x - w * 0.025} ${y - h} L${x + w * 0.025} ${y - h} L${x + w * 0.06} ${y} Z`, C.water, o);
      P(g, `M${x - w * 0.04} ${y} L${x - w * 0.015} ${y - h}`, "none", { ...o, ink: C.waterLight }, { sw: w * 0.006 });
      for (let k = (o.trees || 6) - 1; k >= 0; k--) { const f = k / (o.trees || 6), yy = y - h * f * 0.92, sp = w * (0.13 + 0.1 * (1 - f)), th = Math.min(h * 0.42, w * 0.2) * (1 - 0.55 * f); for (const sd of [-1, 1]) A.tree({ into: g, x: x + sd * sp, y: yy, h: th, style: "cypress" }); }
    }
    return finish(g, o);
  };
  A.label = (text = "Illustrative reconstruction", o = {}) => { const e = K.el("div", { class: "k-tag", text }); e.style.right = px((o.right || mx * 0.5)); e.style.top = px(o.top != null ? o.top : 64 * u); chrome.append(e); track(e, { at: o.at != null ? o.at : 0, until: o.until, keep: o.keep, enter: "fade" }); return e; };

  /* ------------------------------------------------------------------ overflow check (for authors; not used in recordings) */
  K.check = function () {
    const out = [];
    const mb = M, capTop = K.layout.caption.y;
    const sc = stageScale || 1, sr = stage.getBoundingClientRect();
    const blocks = [];
    const label = (e) => (e.textContent || e.tagName).replace(/\s+/g, " ").trim().slice(0, 40);
    [...main.children].forEach((e) => {
      if (e.style.visibility === "hidden" || parseFloat(e.style.opacity || "1") < 0.05 || e.classList.contains("k-world")) return;
      // what is visible now: the union of the parts the timeline is showing (tracked parts have an inline visibility)
      const seen = (k) => { for (let n = k; n && n !== e.parentElement; n = n.parentElement) if (n.style && (n.style.visibility === "hidden" || parseFloat(n.style.opacity || "1") < 0.05)) return false; return true; };
      const shown = [e, ...e.querySelectorAll("*")].filter((k) => k.style && k.style.visibility === "visible" && seen(k));
      const tracked = [e, ...e.querySelectorAll("*")].some((k) => k.style && k.style.visibility);
      const pick = shown.length ? shown.filter((k) => !shown.some((o2) => o2 !== k && o2 !== e && o2.contains(k))) : tracked ? [] : [e];
      let rs = pick.map((k) => { const q = k.getBoundingClientRect(); return q; }).filter((q) => q.width && q.height);
      if (pick.length === 1 && pick[0] === e && e.classList.contains("k-txt")) { // text: its own extent, not the full-width box
        const kids = [...e.children].map((k) => k.getBoundingClientRect()).filter((q) => q.width);
        const inner = [...e.querySelectorAll(".k-fbox, .k-fsub, .k-step, .k-card, .k-chip")].map((k) => k.getBoundingClientRect()).filter((q) => q.width);
        if (inner.length) rs = inner; else if (kids.length) { const rr = document.createRange(); rr.selectNodeContents(e); const q = rr.getBoundingClientRect(); if (q.width) rs = [q]; }
      }
      if (!rs.length) return;
      const l = Math.min(...rs.map((q) => q.left)), t2 = Math.min(...rs.map((q) => q.top)), r2 = Math.max(...rs.map((q) => q.right)), b2 = Math.max(...rs.map((q) => q.bottom));
      const x = (l - sr.left) / sc, y = (t2 - sr.top) / sc, w = (r2 - l) / sc, h = (b2 - t2) / sc;
      if (e.tagName.toLowerCase() === "svg" && e.closest("#k-stage") && e.getAttribute("viewBox") === "0 0 200 420") return; // the presenter may stand beside things
      blocks.push({ e, x, y, w, h, name: label(e) });
    });
    for (let i = 0; i < blocks.length; i++) for (let j = i + 1; j < blocks.length; j++) {
      const a = blocks[i], b = blocks[j];
      const ix = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x), iy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
      if (ix > 6 * u && iy > 6 * u && ix * iy > 0.04 * Math.min(a.w * a.h, b.w * b.h)) out.push(`"${a.name}" overlaps "${b.name}"`);
    }
    main.querySelectorAll(".k-txt, .k-board, .k-cards, .k-steps, .k-formula").forEach((e) => {
      if (e.style.visibility === "hidden" || e.closest(".k-world")) return;
      const r = e.getBoundingClientRect(); if (!r.width) return;
      const x = (r.left - sr.left) / sc, y = (r.top - sr.top) / sc, w = r.width / sc, h = r.height / sc;
      if (y + h > capTop + 2) out.push(`"${(e.textContent || "").slice(0, 40)}" reaches into the caption bar (bottom ${Math.round(y + h)} > ${Math.round(capTop)})`);
      if (x < -2 || x + w > W + 2) out.push(`"${(e.textContent || "").slice(0, 40)}" is off the side of the stage`);
      if (y < mb.y - 40 * u && !e.classList.contains("k-board")) out.push(`"${(e.textContent || "").slice(0, 40)}" sits over the header`);
    });
    return out;
  };

  /* ------------------------------------------------------------------ seek, ready */
  let stageScale = 1;
  K.fit = function () { // dev only: scale the stage to the window
    const s = Math.min(innerWidth / W, (innerHeight - (document.getElementById("k-dev") ? 44 : 0)) / H, 1);
    stageScale = s; stage.style.transform = s < 1 ? `scale(${s})` : "";
    stage.style.left = px(Math.max(0, (innerWidth - W * s) / 2));
  };
  function seek(t) {
    t = clamp(+t || 0, 0, DUR);
    K.t = t;
    for (const f of tracks) { try { f(t); } catch (e) { errors.push("seek: " + e.message); } }
    for (const f of onFrame) { try { f(t); } catch (e) { errors.push("K.every: " + e.message); } }
    chromeAt(t);
    void stage.offsetHeight; // lay it out now
    return new Promise((res) => { let done = false; const fin = () => { if (!done) { done = true; res(t); } }; requestAnimationFrame(() => fin()); setTimeout(fin, 40); });
  }
  window.__seek = seek;
  K.seek = seek;
  let readyResolve;
  window.__ready = new Promise((r) => (readyResolve = r));
  function mount() { document.body.append(stage); }
  if (document.body) mount(); else document.addEventListener("DOMContentLoaded", mount);
  window.addEventListener("load", async () => {
    try {
      await Promise.race([Promise.all(["Segoe UI", "Nirmala UI", "Cambria Math"].map((f) => document.fonts.load(`32px "${f}"`, "Aaनमस्ते√"))), new Promise((r) => setTimeout(r, 1500))]);
      await document.fonts.ready;
    } catch (e) { /* fonts are local; carry on */ }
    if (!scenes.length) warnings.push("TIMING has no scenes");
    await seek(0);
    readyResolve(true);
  });
})();
