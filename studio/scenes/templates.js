/* Video Studio scene templates (global K.tpl, also window.T). Loaded right after kit.js.
 * Long videos: Claude fills these in as JSON (TEMPLATES.md) and the app writes scene.js as one call:
 *     K.tpl.chapter({ items: [...] }, { first: 3, last: 9 });
 * Built only on the public K API. Every template takes a plain JSON object and must never throw on odd input
 * (clamp, default, skip); a template that still fails becomes a heading card for its scene plus a warning in
 * window.__warnings, never a page error. Times come only from sentence references [scene, sentence(, "word")]. */
(function () {
  "use strict";
  const K = window.K;
  if (!K) return;
  const TM = K.timing || {}, SC = TM.scenes || [];
  const errors = (window.__errors = window.__errors || []);
  const warnings = (window.__warnings = window.__warnings || []);
  const warn = (m) => { warnings.push("templates: " + m); };
  const u = K.u, M = K.layout.main, PORT = K.portrait, LAND = K.landscape, region = K.region, clamp = K.clamp;
  const INK = "#3B2A1E";

  /* ------------------------------------------------------------------ small helpers */
  const isObj = (x) => !!x && typeof x === "object" && !Array.isArray(x);
  const arr = (x, n) => (Array.isArray(x) ? x : []).filter((y) => y != null).slice(0, n || 60);
  const str = (x, n = 90) => (x == null || typeof x === "object" ? "" : String(x).replace(/\s+/g, " ").trim().slice(0, n));
  const num = (x, d) => { const v = typeof x === "number" ? x : typeof x === "string" ? parseFloat(x) : NaN; return Number.isFinite(v) ? v : d; };
  const int = (x, d, a, b) => clamp(Math.round(num(x, d)), a, b);
  const px = (n) => `${n}px`;
  const place = (e, b) => { Object.assign(e.style, { left: px(b.x), top: px(b.y), width: b.w != null ? px(b.w) : "", height: b.h != null ? px(b.h) : "" }); return e; };
  const inset = (b, dx, dy) => region(b.x + dx, b.y + dy, Math.max(10, b.w - 2 * dx), Math.max(10, b.h - 2 * dy));
  const PALETTE = ["blue", "green", "orange", "pink", "yellow"];

  K.css(`
.t-bar { position: absolute; border-radius: 99px; background: linear-gradient(90deg, var(--k-accent), var(--k-yellow)); }
.t-kicker { position: absolute; text-align: center; color: var(--k-muted); font-weight: 700; letter-spacing: .14em; text-transform: uppercase; }
.t-panel { position: absolute; background: var(--k-card-bg); border: calc(2 * var(--u)) solid rgba(127,127,127,.22); border-radius: calc(18 * var(--u));
  box-shadow: 0 calc(10 * var(--u)) calc(30 * var(--u)) rgba(0,0,0,.25); }
.t-phead { font-weight: 800; line-height: 1.2; display: flex; align-items: center; gap: calc(14 * var(--u)); }
.t-rows { display: flex; flex-direction: column; }
.t-row { display: flex; align-items: center; line-height: 1.3; color: var(--k-text); }
.t-dot { flex: none; border-radius: 50%; display: flex; align-items: center; justify-content: center; }
.t-topic { position: absolute; display: flex; flex-direction: column; justify-content: center; background: var(--k-card-bg);
  border-left: calc(6 * var(--u)) solid var(--k-accent); border-radius: calc(14 * var(--u)); line-height: 1.25; }
.t-topic small { color: var(--k-muted); font-weight: 700; letter-spacing: .12em; text-transform: uppercase; }
.t-topic b { color: var(--k-text); font-weight: 800; }
.t-name { position: absolute; font-weight: 800; color: var(--k-text); background: var(--k-cap-bg); border-radius: calc(12 * var(--u));
  border-left: calc(6 * var(--u)) solid var(--k-yellow); white-space: nowrap; line-height: 1.2; }
`);

  /* one-time layout pass on the first frame (fonts are loaded by then): shrink what is too wide or tall, centre
     blocks vertically. It runs once, so every later frame (in any seek order) has the same layout. */
  const onceFns = [];
  let laidOut = false;
  K.every(() => {
    if (laidOut) return;
    laidOut = true;
    for (const f of onceFns) { try { f(); } catch (e) { warn("layout: " + e.message); } }
  });
  const once = (f) => onceFns.push(f);
  /* shrink the font of `targets` (default el) until el fits maxW x maxH (either may be null) */
  function fit(el, maxW, maxH, targets, min = 0.45) {
    once(() => {
      const ts = targets || [el];
      const base = ts.map((t) => parseFloat(t.style.fontSize || getComputedStyle(t).fontSize) || 30);
      for (let k = 0; k < 6; k++) {
        const w = Math.max(el.scrollWidth, el.offsetWidth), h = Math.max(el.scrollHeight, el.offsetHeight);
        const sw = maxW && w > maxW + 1 ? maxW / w : 1, sh = maxH && h > maxH + 1 ? maxH / h : 1;
        const s = Math.min(sw, sh);
        if (s >= 0.995) break;
        ts.forEach((t, i) => { const cur = parseFloat(t.style.fontSize) || base[i]; t.style.fontSize = px(Math.max(base[i] * min, cur * s * 0.98)); });
      }
    });
  }
  /* centre el vertically in box (after fitting) */
  const centreY = (el, b, bias = 0.5) => once(() => { const h = el.offsetHeight; if (h > 0 && h < b.h) el.style.top = px(b.y + (b.h - h) * bias); });

  /* TeX-lite to plain text for SVG labels */
  const SYM = { pi: "π", theta: "θ", alpha: "α", beta: "β", times: "×", cdot: "·", pm: "±", le: "≤", ge: "≥", neq: "≠", infty: "∞", approx: "≈", Delta: "Δ", to: "→", Rightarrow: "⇒", degree: "°", circ: "°" };
  const plainTex = (s) => String(s == null ? "" : s)
    .replace(/\\sqrt\{([^{}]*)\}/g, "√$1").replace(/\\frac\{([^{}]*)\}\{([^{}]*)\}/g, "$1/$2")
    .replace(/\\([a-zA-Z]+)/g, (m, n) => SYM[n] || "").replace(/\^\{?2\}?/g, "²").replace(/\^\{?3\}?/g, "³")
    .replace(/[{}$\\]/g, "").replace(/(^|[\s(=])-/g, "$1−").trim();
  const fmt = (v) => { const r = Math.round(v * 100) / 100; return String(r).replace("-", "−"); };

  /* ------------------------------------------------------------------ times: [scene, sentence] or [scene, sentence, "word"] */
  function ref(r, dflt) {
    if (!Array.isArray(r) || r.length < 1) return dflt;
    const s = Math.round(num(r[0], NaN));
    const sc = Number.isFinite(s) ? SC[s] : null;
    if (!sc || !Array.isArray(sc.sentences) || !sc.sentences.length) return dflt;
    const j = clamp(Math.round(num(r[1], 0)), 0, sc.sentences.length - 1);
    const w = typeof r[2] === "string" ? r[2].trim() : "";
    if (w && Array.isArray(sc.sentences[j].words) && sc.sentences[j].words.length) return K.findWord(s, j, w);
    return K.S(s, j);
  }
  const sceneAt = (t) => { let k = -1; for (let i = 0; i < SC.length; i++) if (SC[i].start - 0.45 <= t) k = i; return Math.max(0, k); };
  const sceneHeading = (s) => { const sc = SC[s]; if (!sc) return ""; return str(sc.heading, 80) || str(((sc.sentences[0] || {}).text || "").split(" ").slice(0, 8).join(" "), 80); };

  /* times of a list of parts: their own refs, or spread over the item's span; kept in order, inside the item */
  function partTimes(list, c, gap = 0.35) {
    const end = Math.min(c.until, c.at + 40);
    const n = list.length;
    const spread = (k) => c.at + 0.6 + (k * Math.max(0.6, Math.min(2.5, (end - c.at - 1.2) / Math.max(1, n))));
    let prev = -Infinity;
    return list.map((p, k) => {
      let t = ref(isObj(p) ? p.at : null, NaN);
      if (!Number.isFinite(t)) t = spread(k);
      t = Math.max(t, c.at + 0.25, prev + gap);
      prev = t;
      return t;
    });
  }
  const live = (t, c, tail = 0.3) => Number.isFinite(t) && t < c.until - tail;

  /* ------------------------------------------------------------------ safe maths expressions (no eval) */
  function compile(src) {
    if (typeof src === "number") return Number.isFinite(src) ? () => src : null;
    let s = String(src == null ? "" : src).toLowerCase().replace(/\s+/g, "").replace(/\*\*/g, "^").replace(/[×·]/g, "*").replace(/[−–]/g, "-").replace(/÷/g, "/").replace(/√/g, "sqrt").replace(/π/g, "pi");
    s = s.replace(/^y=|^f\(x\)=|^f\(t\)=/, "");
    if (!s || s.length > 160) return null;
    let i = 0;
    const FN = { sqrt: Math.sqrt, sin: Math.sin, cos: Math.cos, tan: Math.tan, abs: Math.abs, exp: Math.exp, ln: Math.log, log: Math.log10 };
    const fail = () => { throw new Error("bad expression"); };
    const expr = () => { let a = term(); for (;;) { const ch = s[i]; if (ch === "+" || ch === "-") { i++; const b = term(), f = a; a = ch === "+" ? (x) => f(x) + b(x) : (x) => f(x) - b(x); } else return a; } };
    const term = () => { let a = unary(); for (;;) { const ch = s[i]; if (ch === "*" || ch === "/") { i++; const b = unary(), f = a; a = ch === "*" ? (x) => f(x) * b(x) : (x) => f(x) / b(x); } else if (ch !== undefined && /[0-9a-z(.]/.test(ch)) { const b = power(), f = a; a = (x) => f(x) * b(x); } else return a; } };
    const unary = () => { const ch = s[i]; if (ch === "-") { i++; const a = unary(); return (x) => -a(x); } if (ch === "+") { i++; return unary(); } return power(); };
    const power = () => { const a = atom(); if (s[i] === "^") { i++; const b = unary(); return (x) => Math.pow(a(x), b(x)); } return a; };
    const atom = () => {
      const ch = s[i];
      if (ch === "(") { i++; const a = expr(); if (s[i] !== ")") fail(); i++; return a; }
      const m = /^(\d+\.?\d*|\.\d+)/.exec(s.slice(i));
      if (m) { i += m[0].length; const v = parseFloat(m[0]); return () => v; }
      for (const name of Object.keys(FN)) if (s.startsWith(name, i)) { i += name.length; const a = power(); const f = FN[name]; return (x) => f(a(x)); }
      if (s.startsWith("pi", i)) { i += 2; return () => Math.PI; }
      if (ch === "x" || ch === "t") { i++; return (x) => x; }
      if (ch === "e") { i++; return () => Math.E; }
      return fail();
    };
    try { const f = expr(); if (i !== s.length) return null; return (x) => { const y = f(x); return Number.isFinite(y) ? y : NaN; }; } catch (e) { return null; }
  }
  const value = (v) => { const f = compile(v); if (!f) return NaN; return f(0); };

  /* ------------------------------------------------------------------ shared pieces */
  /* an optional title strip over the item's area; returns the body region */
  function titled(it, c, o = {}) {
    const title = str(it.title, 70) || (o.dflt || "");
    if (!title) return inset(c.box, 0, 6 * u);
    const share = o.share || (PORT ? 0.13 : 0.15);
    const [hd, body] = K.stack(c.box, [share, 1 - share], 14);
    const size = o.size || (PORT ? 52 : 48);
    const h = K.heading(title, { at: c.at, until: c.until, box: hd, y: hd.y + 4 * u, size, color: o.color });
    fit(h, hd.w, hd.h - 4 * u);
    return body;
  }
  /* a panel (card) element in main */
  function panel(b, c, o = {}) {
    const e = K.el("div", { class: "k-txt t-panel" });
    place(e, { x: b.x, y: b.y, w: b.w });
    if (o.border) e.style.borderColor = K.color(o.border);
    e.style.padding = `${px((o.padY || 26) * u)} ${px((o.padX || 34) * u)}`;
    K.root.append(e);
    K.show(e, { at: o.at != null ? o.at : c.at, until: c.until, enter: o.enter || "up" });
    return e;
  }
  /* rows of text with a round marker, each revealed at its time */
  function rows(host, items, times, c, o = {}) {
    const list = K.el("div", { class: "t-rows" });
    const size = o.size || 40;
    list.style.gap = px(size * 0.55 * u);
    items.forEach((text, k) => {
      const colr = K.color(o.colors ? o.colors[k % o.colors.length] : o.color || "blue");
      const d = size * 1.1 * u;
      const dot = K.el("span", { class: "t-dot" });
      Object.assign(dot.style, { width: px(d), height: px(d), background: colr, color: "#fff", fontSize: px(size * 0.62 * u), fontWeight: "800" });
      if (o.tick) dot.innerHTML = `<svg viewBox="0 0 24 24" width="${d * 0.62}" height="${d * 0.62}"><path d="M5 12.5l4.2 4.2L19 7" fill="none" stroke="#fff" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
      else if (o.numbers) dot.textContent = String(k + 1);
      else { dot.style.width = dot.style.height = px(d * 0.42); }
      const txt = K.el("span", { html: K.inline(text) });
      const row = K.el("div", { class: "t-row" }, [dot, txt]);
      row.style.gap = px(size * 0.45 * u);
      row.style.fontSize = px(size * u);
      list.append(row);
      K.show(row, { at: times[k], until: c.until, enter: "up" });
    });
    host.append(list);
    return list;
  }

  /* ------------------------------------------------------------------ the templates: (item, context) */
  const TPL = {};

  TPL.title = (it, c) => {
    const text = str(it.text, 90) || sceneHeading(c.scene) || " ";
    const b = c.box;
    const size = PORT ? 70 : 72;
    const wrap = K.el("div", { class: "k-txt" });
    place(wrap, { x: b.x, y: b.y, w: b.w });
    const kick = str(it.kicker, 40);
    const parts = [];
    if (kick) { const k = K.el("div", { class: "t-kicker", text: kick }); k.style.position = "static"; k.style.fontSize = px(28 * u); k.style.marginBottom = px(18 * u); parts.push(k); }
    const h = K.el("div", { class: "k-heading", html: K.inline(text) });
    h.style.fontSize = px(size * u); h.style.lineHeight = "1.18";
    parts.push(h);
    const bar = K.el("div", { class: "t-bar" });
    Object.assign(bar.style, { position: "static", width: px(Math.min(b.w * 0.3, 220 * u)), height: px(8 * u), margin: `${px(28 * u)} auto 0` });
    parts.push(bar);
    if (it.sub) { const s = K.el("div", { html: K.inline(str(it.sub, 100)) }); Object.assign(s.style, { fontSize: px((PORT ? 38 : 36) * u), color: K.color("blue"), fontWeight: "600", marginTop: px(22 * u), textAlign: "center", lineHeight: "1.3" }); parts.push(s); }
    parts.forEach((p) => wrap.append(p));
    wrap.style.textAlign = "center";
    K.root.append(wrap);
    K.show(wrap, { at: c.at, until: c.until, enter: "up" });
    fit(wrap, b.w, b.h * 0.9, parts.filter((p) => p !== bar));
    centreY(wrap, b, 0.42);
    c.pose(c.at, c.first ? "wave" : "explain");
  };

  TPL.board = (it, c) => {
    const run = c.run;
    const inner = c.box.h - 32 * u - 8 * u;
    const rowsFor = (sz) => Math.max(2, Math.floor((inner - 24 * u) / (sz * u * 1.42)));
    if (!run.board) {
      // bigger chalk when every page of this board run is short (one size for the whole run: it is one board)
      const base = PORT ? 50 : 52;
      run.size = [1.3, 1.2, 1.1, 1].map((f) => Math.round(base * f)).find((sz) => rowsFor(sz) >= (run.need || 99)) || base;
      run.board = K.board({ at: c.at, until: run.until, box: c.box, size: run.size });
      run.rows = 0;
      run.max = rowsFor(run.size);
      run.lineW = c.box.w - 32 * u - 40 * u;
      run.last = -Infinity;
    } else { run.board.clear(c.at); run.rows = 0; run.last = Math.max(run.last, c.at); }
    const bd = run.board, size = run.size;
    const add = (tex, t, o = {}) => {
      if (!live(t, c, 0.4)) return -1;
      t = Math.max(t, run.last + 0.3);
      if (!live(t, c, 0.4)) return -1;
      if (run.rows >= run.max || (o.page && run.rows > 0)) { bd.clear(t); run.rows = 0; }
      const k = bd.line(tex, t, o.opts || {});
      run.rows++; run.last = t;
      const rowsEl = bd.el.querySelectorAll(".k-bline");
      const row = rowsEl[rowsEl.length - 1];
      if (row) fit(row, run.lineW, null, [...row.children]);
      return k;
    };
    const title = str(it.title, 60);
    if (title) add(`\\text{${title.replace(/[{}\\]/g, "")}}`, c.at + 0.1, { opts: { color: "yellow", size: size * 0.78 } });
    const lines = arr(it.lines, 16).filter(isObj).filter((l) => str(l.x, 140));
    const times = partTimes(lines, c, 0.3);
    lines.forEach((l, k) => {
      const tex = str(l.x, 140);
      const opts = {};
      if (str(l.note, 50)) opts.note = str(l.note, 50);
      if (l.color && K.colors[l.color]) opts.color = l.color;
      if (l.hl) opts.color = opts.color || "yellow";
      const i = add(tex, times[k], { page: !!l.page, opts });
      if (i < 0) { warn(`board line "${tex.slice(0, 30)}" starts after its item ended; skipped`); return; }
      const wrote = Math.min(1.8, 0.35 + 0.045 * tex.length);
      if (l.hl) {
        const tb = run.last + wrote + 0.2;
        // a tall line (a fraction) is taller than its row, and the board's wipe clip would cut the box's top and
        // bottom: there the yellow colour alone marks the answer
        if (live(tb, c, 0.2)) { if (!/\\frac/.test(tex)) bd.box(i, tb, "yellow"); c.pose(tb, "cheer"); c.pose(tb + 1.6, "point"); }
      } else c.pose(run.last, k % 3 === 2 ? "explain" : "point");
    });
    if (!lines.length && !title) warn("board without lines");
  };

  TPL.formula = (it, c) => {
    const body = titled(it, c);
    const tex = str(it.tex, 140) || "?";
    const subAt = ref(it.subAt, NaN);
    const o = { at: c.at + (it.title ? 0.4 : 0.1), until: c.until, box: body, y: body.y + body.h * 0.3, size: PORT ? 92 : 104 };
    if (str(it.sub, 90)) { o.sub = str(it.sub, 90); o.subSize = PORT ? 42 : 40; if (live(subAt, c) && subAt > o.at) o.subAt = subAt; }
    const e = K.formula(tex, o);
    const fb = e.querySelector(".k-fbox");
    if (fb) fit(fb, body.w * 0.94, body.h * 0.5);
    const fs = e.querySelector(".k-fsub");
    if (fs) { fs.style.maxWidth = px(body.w * 0.9); }
    centreY(e, body, 0.42);
    c.pose(c.at, "explain");
  };

  TPL.numberline = (it, c) => {
    const body = titled(it, c);
    let from = num(it.from, -3), to = num(it.to, 3);
    if (!(to > from)) { from = -3; to = 3; }
    if (to - from > 1e6) to = from + 1e6;
    const span = to - from;
    let step = num(it.step, 0);
    if (!(step > 0) || span / step > 16 || span / step < 1) {
      const raw = span / 10, p10 = Math.pow(10, Math.floor(Math.log10(raw)));
      step = [1, 2, 5, 10].map((m) => m * p10).find((s2) => span / s2 <= 12) || span / 10;
    }
    const marks = arr(it.marks, 8).filter(isObj);
    const times = partTimes(marks, c, 0.4).map((t) => Math.max(t, c.at + 1.1));
    const ms = [];
    marks.forEach((m, k) => {
      const v = value(m.v);
      if (!Number.isFinite(v) || v < from - 1e-9 || v > to + 1e-9) { warn(`number line mark ${str(m.v, 20)} is outside ${from}..${to}`); return; }
      if (!live(times[k], c)) return;
      ms.push({ value: v, label: plainTex(m.label) || fmt(v), at: times[k], color: m.color && K.colors[m.color] ? m.color : undefined });
    });
    const h = Math.min(body.h * 0.62, 330 * u);
    const b = region(body.x + body.w * 0.03, body.y + (body.h - h) * 0.55, body.w * 0.94, h);
    K.numberLine({ at: c.at + 0.2, until: c.until, box: b, from, to, step, marks: ms, size: PORT ? 38 : 36 });
    c.pose(c.at, "point");
  };

  const primeFactors = (n) => { const out = []; let m = n, p = 2; while (m > 1 && out.length < 12) { while (m % p) p++; out.push(p); m = m / p; } return out; };
  TPL.tree = (it, c) => {
    const n = int(it.n, 0, 0, 999999);
    if (n < 2) throw new Error("tree needs a whole number n >= 2");
    const body = titled(it, c);
    const fs = primeFactors(n);
    const [tb, rb] = LAND ? K.row(body, [1.25, 1], 30) : K.stack(body, [1.5, 1], 20);
    const step = clamp((Math.min(c.until, c.at + 14) - c.at - 1.5) / (fs.length + 1), 0.35, 0.9);
    K.factorTree(n, { at: c.at + 0.2, until: c.until, box: tb, step });
    const counts = {};
    fs.forEach((p) => { counts[p] = (counts[p] || 0) + 1; });
    const tex = `${n} = ` + Object.keys(counts).map(Number).sort((a, b) => a - b).map((p) => (counts[p] > 1 ? `${p}^${counts[p]}` : `${p}`)).join(" \\times ");
    let at = ref(it.then, NaN);
    if (!Number.isFinite(at)) at = c.at + 0.2 + (fs.length + 1) * step + 0.3;
    at = Math.max(at, c.at + 0.6);
    if (live(at, c)) {
      const e = K.formula(tex, { at, until: c.until, box: rb, y: rb.y + rb.h * 0.3, size: PORT ? 58 : 62, sub: "primes: " + fs.join(", "), subSize: 32 });
      const fb = e.querySelector(".k-fbox");
      if (fb) fit(fb, rb.w * 0.94, null);
      centreY(e, rb, 0.45);
      c.pose(at, "cheer");
    }
    c.pose(c.at, "point");
  };

  const niceStep = (span, maxTicks) => { const raw = span / maxTicks, p10 = Math.pow(10, Math.floor(Math.log10(raw))); return [1, 2, 5, 10].map((m) => m * p10).find((s2) => span / s2 <= maxTicks) || raw; };
  TPL.plot = (it, c) => {
    const body = titled(it, c);
    let x0 = num(arr(it.x)[0], -5), x1 = num(arr(it.x)[1], 5);
    if (!(x1 > x0) || x1 - x0 > 1e5) { x0 = -5; x1 = 5; }
    const curves = arr(it.curves, 3).filter(isObj).map((cv, k) => ({ f: compile(cv.fn), src: str(cv.fn, 80), label: str(cv.label, 40), at: cv.at, color: cv.color && K.colors[cv.color] ? cv.color : ["yellow", "pink", "green"][k] }))
      .filter((cv) => { if (!cv.f) warn(`plot: cannot read the function "${cv.src}"`); return !!cv.f; });
    if (!curves.length) throw new Error("plot has no function it can draw");
    let y0 = num(arr(it.y)[0], NaN), y1 = num(arr(it.y)[1], NaN);
    if (!(y1 > y0)) {
      const ys = [];
      curves.forEach((cv) => { for (let k = 0; k <= 120; k++) { const y = cv.f(x0 + ((x1 - x0) * k) / 120); if (Number.isFinite(y)) ys.push(y); } });
      ys.sort((a, b) => a - b);
      const lo = ys.length ? ys[Math.floor(ys.length * 0.02)] : -5, hi = ys.length ? ys[Math.ceil(ys.length * 0.98) - 1] : 5;
      y0 = Math.min(lo, 0); y1 = Math.max(hi, 0);
      const pad = (y1 - y0 || 2) * 0.12; y0 -= pad; y1 += pad;
    }
    if (y1 - y0 > 1e6) { y0 = -5; y1 = 5; }
    // keep the axes in view when 0 is near the range
    if (x0 > 0 && x0 < (x1 - x0) * 0.6) x0 = 0; if (x1 < 0 && -x1 < (x1 - x0) * 0.6) x1 = 0;
    if (y0 > 0 && y0 < (y1 - y0) * 0.6) y0 = 0; if (y1 < 0 && -y1 < (y1 - y0) * 0.6) y1 = 0;
    const ratio = LAND ? 1.55 : 1.05;
    let w = Math.min(body.w * 0.96, body.h * ratio), h = Math.min(body.h * 0.96, w / ratio);
    w = Math.min(w, h * ratio);
    const b = region(body.x + (body.w - w) / 2, body.y + (body.h - h) / 2, w, h);
    const times = partTimes(curves, c, 1.2).map((t) => Math.max(t, c.at + 0.6));
    const dots = arr(it.dots, 6).filter(isObj).map((d) => {
      const x = num(d.x, NaN); let y = num(d.y, NaN);
      if (!Number.isFinite(y) && Number.isFinite(x)) y = curves[0].f(x);
      return { x, y, label: plainTex(d.label), at: d.at };
    }).filter((d) => Number.isFinite(d.x) && Number.isFinite(d.y) && d.x >= x0 && d.x <= x1 && d.y >= y0 && d.y <= y1);
    const dTimes = partTimes(dots, { ...c, at: times[0] + 1 }, 0.4);
    const grid = x1 - x0 <= 24 && y1 - y0 <= 24;
    const s = K.plot({ at: c.at + 0.1, until: c.until, box: b, xr: [x0, x1], yr: [y0, y1], grid,
      curves: curves.map((cv, k) => ({ fn: cv.f, color: cv.color, at: times[k] })),
      dots: dots.map((d, k) => ({ x: d.x, y: d.y, label: d.label, at: dTimes[k] })).filter((d) => live(d.at, c)) });
    s.style.overflow = "hidden";
    s.style.borderRadius = px(10 * u);
    const X = (x) => ((x - x0) / (x1 - x0)) * w, Y = (y) => h - ((y - y0) / (y1 - y0)) * h;
    // tick numbers along the axes (inside the box)
    const ax = clamp(Y(0), 0, h), ay = clamp(X(0), 0, w);
    const ticks = K.sv("g");
    const xs = niceStep(x1 - x0, LAND ? 10 : 6), ysStep = niceStep(y1 - y0, 6);
    for (let v = Math.ceil(x0 / xs) * xs; v <= x1 + 1e-9; v += xs) { if (Math.abs(v) < 1e-9 || X(v) < 18 * u || X(v) > w - 18 * u) continue; ticks.append(K.svgText(X(v), ax > h - 30 * u ? ax - 18 * u : ax + 22 * u, fmt(v), { size: 26, color: "muted" })); }
    for (let v = Math.ceil(y0 / ysStep) * ysStep; v <= y1 + 1e-9; v += ysStep) { if (Math.abs(v) < 1e-9 || Y(v) < 14 * u || Y(v) > h - 14 * u) continue; ticks.append(K.svgText(ay < 50 * u ? ay + 10 * u : ay - 10 * u, Y(v), fmt(v), { size: 26, color: "muted", anchor: ay < 50 * u ? "start" : "end" })); }
    if (str(it.xlabel, 12)) ticks.append(K.svgText(w - 10 * u, ax > h - 30 * u ? ax - 44 * u : ax - 18 * u, str(it.xlabel, 12), { size: 28, anchor: "end", weight: 700, math: true }));
    if (str(it.ylabel, 12)) ticks.append(K.svgText(ay + 14 * u, 22 * u, str(it.ylabel, 12), { size: 28, anchor: "start", weight: 700, math: true }));
    s.append(ticks);
    // a legend in the top corner instead of labels at the curve ends (those can fall outside)
    curves.forEach((cv, k) => {
      if (!cv.label || !live(times[k] + 1, c)) return;
      const lx = ay > w * 0.5 ? 24 * u : w - 24 * u;
      const tx = K.svgText(lx, (34 + 42 * k) * u, plainTex(cv.label), { size: 32, color: cv.color, anchor: ay > w * 0.5 ? "start" : "end", weight: 700, math: true });
      s.append(tx);
      K.show(tx, { at: times[k] + 1, until: c.until, enter: "fade" });
    });
    c.pose(c.at, "point");
  };

  TPL.timeline = (it, c) => {
    const body = titled(it, c);
    const ev = arr(it.events, 6).filter(isObj).filter((e) => str(e.year, 16) || str(e.label, 50));
    if (!ev.length) throw new Error("timeline without events");
    const times = partTimes(ev, c, 0.5).map((t) => Math.max(t, c.at + 0.9));
    const items = ev.map((e, k) => ({ year: str(e.year, 16), label: str(e.label, 50), at: times[k] })).filter((e) => live(e.at, c));
    const vertical = PORT || (!LAND && items.length > 4);
    const b = vertical ? inset(body, body.w * 0.02, 0) : region(body.x, body.y + body.h * 0.12, body.w, Math.min(body.h * 0.8, 520 * u));
    K.timeline(items, { at: c.at + 0.2, until: c.until, box: b, dir: vertical ? "col" : "row", size: vertical ? 36 : (items.length > 4 ? 28 : 34) });
    c.pose(c.at, "explain");
  };

  TPL.flow = (it, c) => {
    const body = titled(it, c);
    const steps = arr(it.steps, 6).filter((s2) => str(isObj(s2) ? s2.text : s2, 60));
    if (!steps.length) throw new Error("flow without steps");
    const times = partTimes(steps.map((s2) => (isObj(s2) ? s2 : {})), c, 0.5);
    const items = steps.map((s2, k) => ({ text: str(isObj(s2) ? s2.text : s2, 60), at: times[k] })).filter((s2) => live(s2.at, c));
    const vertical = PORT || items.length > 4 || (!LAND && items.length > 3);
    const b = vertical ? body : region(body.x, body.y + body.h * 0.2, body.w, body.h * 0.5);
    K.flow(items.map((s2) => s2.text), { at: items.map((s2) => s2.at), until: c.until, box: b, dir: vertical ? "col" : "row", size: vertical ? (PORT ? 36 : 32) : (items.length > 3 ? 30 : 34) });
    c.pose(c.at, "explain");
  };

  TPL.points = (it, c) => {
    const body = titled(it, c);
    const list = arr(it.items, 6).filter((p) => str(isObj(p) ? p.text : p, 90));
    if (!list.length) throw new Error("points without items");
    const times = partTimes(list.map((p) => (isObj(p) ? p : {})), c, 0.5);
    const keep = list.map((p, k) => [str(isObj(p) ? p.text : p, 90), times[k]]).filter((p) => live(p[1], c));
    const n = keep.length;
    const size = PORT ? (n <= 3 ? 48 : n <= 4 ? 44 : 40) : (n <= 3 ? 54 : n <= 4 ? 50 : 44);
    const b = inset(body, body.w * (LAND && !c.teacher ? 0.08 : 0.03), 0);
    const e = K.steps(keep.map((p) => p[0]), { at: keep.map((p) => p[1]), until: c.until, box: b, size, colors: PALETTE });
    fit(e, b.w, b.h, [...e.children]);
    centreY(e, b, 0.4);
    c.pose(c.at, "explain");
  };

  TPL.cards = (it, c) => {
    const body = titled(it, c);
    const list = arr(it.items, 4).filter(isObj).filter((p) => str(p.head, 40) || str(p.text, 60));
    if (!list.length) throw new Error("cards without items");
    const times = partTimes(list, c, 0.5);
    const keep = list.map((p, k) => [str(p.head, 40) || " ", str(p.text, 60), p.color && K.colors[p.color] ? p.color : PALETTE[k % 5], times[k]]).filter((p) => live(p[3], c));
    const n = keep.length, cols = PORT && n > 2 ? 2 : n;
    const width = Math.min(PORT ? 460 : 440, (body.w / u - 22 * (cols - 1)) / cols);
    const e = K.cards(keep.map((p) => [p[0], p[1], p[2]]), { at: keep.map((p) => p[3]), until: c.until, box: body, width, headSize: PORT ? 64 : 68, bodySize: PORT ? 34 : 36, height: 220 });
    [...e.children].forEach((card) => { const hd = card.querySelector(".k-chead"); if (hd) { hd.style.whiteSpace = "nowrap"; fit(hd, width * u - 40 * u, null); } });
    fit(e, body.w, body.h, [...e.querySelectorAll(".k-chead, .k-cbody")]);
    centreY(e, body, 0.42);
    c.pose(c.at, "explain");
  };

  TPL.compare = (it, c) => {
    const body = titled(it, c);
    const sides = [isObj(it.left) ? it.left : {}, isObj(it.right) ? it.right : {}];
    const [lb, rb] = K.pair(body, [1, 1], 28);
    const colours = ["blue", "pink"];
    let any = false;
    const made = [];
    [lb, rb].forEach((b, k) => {
      const sd = sides[k];
      const items = arr(sd.items, 5).filter((p) => str(isObj(p) ? p.text : p, 70));
      const head = str(sd.head, 40);
      if (!head && !items.length) return;
      any = true;
      const sideAt = Math.max(c.at + 0.15, ref(sd.at, -Infinity));
      const sc = { ...c, at: sideAt };
      if (!live(sideAt, c)) return;
      const times = partTimes(items.map((p) => (isObj(p) ? p : {})), sc, 0.45);
      const p = panel(b, sc, { border: colours[k], at: sideAt, padY: PORT ? 24 : 30 });
      p.style.minHeight = px(Math.min(b.h, (PORT ? 260 : 340) * u));
      made.push([p, b]);
      const hd = K.el("div", { class: "t-phead", html: K.inline(head || " ") });
      Object.assign(hd.style, { fontSize: px((PORT ? 48 : 52) * u), color: K.color(colours[k]), marginBottom: px(22 * u) });
      p.append(hd);
      const n = items.length;
      const size = PORT ? (n <= 3 ? 40 : 36) : (n <= 3 ? 44 : 38);
      const keep = items.map((q, j) => [str(isObj(q) ? q.text : q, 70), times[j]]).filter((q) => live(q[1], c));
      rows(p, keep.map((q) => q[0]), keep.map((q) => q[1]), sc, { size, color: colours[k] });
      fit(p, b.w, b.h, [hd, ...p.querySelectorAll(".t-row")]);
    });
    if (!any) throw new Error("compare without sides");
    once(() => { // same height side by side, centred in the space
      if (LAND && made.length === 2) {
        const h = Math.min(body.h, Math.max(...made.map(([p]) => p.offsetHeight)));
        made.forEach(([p, b]) => { p.style.height = px(h); p.style.top = px(b.y + (b.h - h) * 0.4); });
      } else made.forEach(([p, b]) => { const h = p.offsetHeight; if (h < b.h) p.style.top = px(b.y + (b.h - h) * 0.5); });
    });
    c.pose(c.at, "explain");
  };

  TPL.summary = (it, c) => {
    const list = arr(it.items, 6).filter((p) => str(isObj(p) ? p.text : p, 90));
    if (!list.length) throw new Error("summary without items");
    const b = inset(c.box, LAND && !c.teacher ? c.box.w * 0.12 : 0, 0);
    const p = panel(b, c, { border: "yellow" });
    const head = str(it.title, 40) || "Yaad rakho";
    const hd = K.el("div", { class: "t-phead" });
    hd.innerHTML = `<svg viewBox="0 0 24 24" width="${46 * u}" height="${46 * u}"><path d="M12 2.6l2.8 6.1 6.6.7-4.9 4.5 1.4 6.5L12 17.1l-5.9 3.3 1.4-6.5-4.9-4.5 6.6-.7z" fill="${K.color("yellow")}"/></svg>`;
    hd.append(K.el("span", { html: K.inline(head) }));
    Object.assign(hd.style, { fontSize: px((PORT ? 56 : 58) * u), color: K.color("yellow"), marginBottom: px(30 * u) });
    p.append(hd);
    const times = partTimes(list.map((q) => (isObj(q) ? q : {})), c, 0.5);
    const keep = list.map((q, k) => [str(isObj(q) ? q.text : q, 90), times[k]]).filter((q) => live(q[1], c));
    const n = keep.length;
    const size = PORT ? (n <= 3 ? 46 : n <= 4 ? 42 : 38) : (n <= 3 ? 50 : n <= 4 ? 46 : 40);
    rows(p, keep.map((q) => q[0]), keep.map((q) => q[1]), c, { size, tick: true, color: "green" });
    fit(p, b.w, b.h, [hd, ...p.querySelectorAll(".t-row")]);
    centreY(p, b, 0.42);
    c.pose(c.at, "cheer");
  };

  /* ------------------------------------------------------------------ building tour (a K.world) */
  const MATERIAL = {
    marble: ["#F3EEE4", "#D9D1C3"], white: ["#F7F5F0", "#DCD8CF"], sandstone: ["#C8643F", "#A44F30"], red: ["#B5523B", "#8E3F2C"],
    stone: ["#C8B79B", "#A8977B"], sand: ["#D9A566", "#B9854A"], brick: ["#B65A3C", "#8E4128"], gold: ["#E0B040", "#B8892A"],
    pink: ["#E8967A", "#C87560"], grey: ["#B8B6B0", "#94928C"], ochre: ["#D7A77A", "#B58358"], blue: ["#7FA7C9", "#5F86A8"],
  };
  const material = (name, dflt) => {
    const s = str(name, 12).toLowerCase();
    if (/^#[0-9a-f]{6}$/.test(s)) return [s, K.art.shade(s, 0.82)];
    return MATERIAL[s] || MATERIAL[dflt];
  };
  const KINDS = {};
  /* each kind draws into world group g at centre cx on ground gy with scale S (design width 1000) and returns
     its parts: name -> [x, y, w, h] in design units (x from the centre, y up from the ground is negative) */
  const rectP = (g, x, y, w, h, fill, sw = 2) => { const e = K.sv("path", { d: `M${x} ${y} h${w} v${h} h${-w} Z`, fill, stroke: INK, "stroke-width": sw, "stroke-linejoin": "round" }); g.append(e); return e; };
  const pathP = (g, d, fill, sw = 2, stroke = INK) => { const e = K.sv("path", { d, fill, stroke, "stroke-width": sw, "stroke-linejoin": "round", "stroke-linecap": "round" }); g.append(e); return e; };
  KINDS.mughal_tomb = (A, d) => {
    const { X, Y, S, at, main, trim, dome, mins, into } = d;
    if (mins >= 4) for (const sx of [-1, 1]) A.minaret({ into, x: X(sx * 360), y: Y(-50), w: 42 * S, h: 470 * S, color: trim[0], shade: trim[1], at: at + 1.44 });
    A.block({ into, x: X(0), y: Y(0), w: 1000 * S, h: 70 * S, color: main[1], shade: main[1], arches: 0, cornice: false, at: at + 0.18 });
    A.block({ into, x: X(0), y: Y(-70), w: 560 * S, h: 330 * S, color: main[0], shade: main[1], iwan: true, chamfer: true, arches: 1, tiers: 2, at: at + 0.54 });
    if (dome !== "none") {
      A.dome({ into, x: X(0), y: Y(-400), w: 330 * S, h: (dome === "onion" ? 420 : 300) * S, style: dome, color: trim[0], shade: trim[1], at: at + 0.96 });
      if (dome === "onion") for (const sx of [-1, 1]) A.chhatri({ into, x: X(sx * 200), y: Y(-400), w: 80 * S, h: 120 * S, color: trim[0], shade: trim[1], at: at + 1.2 });
    }
    if (mins >= 2) for (const sx of [-1, 1]) A.minaret({ into, x: X(sx * 470), y: Y(0), w: 54 * S, h: 600 * S, color: trim[0], shade: trim[1], at: at + 1.32 });
    const top = dome === "none" ? -420 : dome === "onion" ? -820 : -700;
    return { whole: [0, (top - 20) / 2, 1080, -top + 60], dome: [0, (top - 400) / 2 - 10, 420, -top - 360], top: [0, top + 40, 260, 260], gate: [0, -230, 300, 360], base: [0, -150, 1050, 400], minaret: [mins >= 2 ? -470 : -250, -300, 200, 640],
      pin: { dome: [0, dome === "none" ? -400 : -560], top: [0, top + 30], gate: [0, -210], base: [-300, -35], minaret: [mins >= 2 ? -470 : 0, -380], whole: [0, -300] } };
  };
  KINDS.fort = (A, d) => {
    const { X, Y, S, at, main, trim, dome, into } = d;
    const g = A.block({ into, x: X(0), y: Y(0), w: 1000 * S, h: 230 * S, color: main[0], shade: main[1], arches: 0, windows: 10, rows: 1, at: at + 0.18 });
    for (let k = 0; k < 18; k++) rectP(g, X(-500 + k * (1000 / 18) + 8), Y(-230) - 26 * S, 1000 / 18 * S - 16 * S, 26 * S, main[0], 2 * S);
    for (const sx of [-1, 1]) {
      A.tower({ into, x: X(sx * 440), y: Y(0), w: 130 * S, h: 330 * S, color: main[0], shade: main[1], top: "battlement", at: at + 0.54 });
      if (dome !== "none") A.chhatri({ into, x: X(sx * 440), y: Y(-350), w: 110 * S, h: 150 * S, color: trim[0], shade: trim[1], at: at + 1.08 });
      A.tower({ into, x: X(sx * 150), y: Y(0), w: 100 * S, h: 300 * S, color: main[0], shade: main[1], top: "battlement", at: at + 0.66 });
    }
    A.gate({ into, x: X(0), y: Y(0), w: 200 * S, h: 270 * S, color: main[0], domes: dome !== "none", domeColor: trim[0], at: at + 0.84 });
    return { whole: [0, -230, 1080, 520], gate: [0, -170, 380, 380], minaret: [-440, -230, 240, 480], top: [0, -330, 1000, 220], base: [0, -140, 1050, 380], dome: [440, -420, 260, 220],
      pin: { gate: [0, -120], minaret: [-440, -200], top: [0, -245], base: [-250, -30], dome: [440, -430], whole: [0, -150] } };
  };
  KINDS.temple = (A, d) => {
    const { X, Y, S, at, main, into, tiers } = d;
    A.block({ into, x: X(0), y: Y(0), w: 820 * S, h: 60 * S, color: main[1], shade: main[1], arches: 0, cornice: false, at: at + 0.18 });
    A.stairs({ into, x: X(-280), y: Y(0), w: 180 * S, h: 60 * S, steps: 4, at: at + 0.3 });
    A.block({ into, x: X(-250), y: Y(-60), w: 320 * S, h: 190 * S, color: main[0], shade: main[1], arches: 3, tiers: 1, archStyle: "round", at: at + 0.54 });
    A.roof({ into, x: X(-250), y: Y(-250), w: 360 * S, h: 150 * S, style: tiers > 2 ? "pagoda" : "sloped", color: main[1], tiers: Math.min(4, tiers), at: at + 0.78 });
    A.templeShikhara({ into, x: X(170), y: Y(-60), w: 380 * S, h: 680 * S, color: main[0], at: at + 0.96 });
    const fx = X(170), fy = Y(-60 - 680 * 0.97);
    const flag = K.sv("g");
    pathP(flag, `M${fx} ${fy} L${fx} ${fy - 110 * S}`, "none", 4 * S);
    pathP(flag, `M${fx} ${fy - 110 * S} L${fx + 80 * S} ${fy - 88 * S} L${fx} ${fy - 66 * S} Z`, "#E8742A", 2 * S);
    into.append(flag); K.show(flag, { at: at + 1.44, until: d.until, enter: "fade" });
    return { whole: [0, -380, 1000, 860], top: [170, -700, 300, 320], dome: [170, -560, 380, 380], minaret: [170, -400, 420, 700], gate: [-250, -170, 400, 330], base: [0, -150, 900, 380],
      pin: { top: [170, -730], dome: [170, -500], minaret: [170, -420], gate: [-250, -110], base: [-100, -30], whole: [170, -400] } };
  };
  KINDS.stupa = (A, d) => {
    const { X, Y, S, at, main, into } = d;
    A.stupa({ into, x: X(0), y: Y(0), w: 720 * S, h: 520 * S, color: main[0], at: at + 0.24 });
    const rail = K.sv("g");
    for (let k = 0; k <= 24; k++) rectP(rail, X(-360 + k * 30) - 4 * S, Y(-70), 8 * S, 70 * S, "#C8B79B", 1.5 * S);
    rectP(rail, X(-365), Y(-74), 730 * S, 12 * S, "#C8B79B", 1.5 * S); rectP(rail, X(-365), Y(-40), 730 * S, 10 * S, "#C8B79B", 1.5 * S);
    into.append(rail); K.show(rail, { at: at + 0.72, until: d.until, enter: "fade" });
    for (const sx of [-1, 1]) {
      const g = K.sv("g"), x = sx * 440;
      for (const px2 of [-55, 55]) rectP(g, X(x + px2) - 10 * S, Y(-300), 20 * S, 300 * S, "#B79C78", 2 * S);
      for (let b = 0; b < 3; b++) pathP(g, `M${X(x - 95)} ${Y(-300 + b * 45)} Q${X(x)} ${Y(-312 + b * 45)} ${X(x + 95)} ${Y(-300 + b * 45)} L${X(x + 95)} ${Y(-282 + b * 45)} Q${X(x)} ${Y(-294 + b * 45)} ${X(x - 95)} ${Y(-282 + b * 45)} Z`, "#B79C78", 2 * S);
      into.append(g); K.show(g, { at: at + 1.08, until: d.until, enter: "fade" });
    }
    return { whole: [0, -270, 1080, 600], dome: [0, -260, 600, 360], top: [0, -470, 200, 200], gate: [440, -170, 260, 360], minaret: [440, -170, 260, 360], base: [0, -130, 820, 320],
      pin: { dome: [0, -260], top: [0, -470], gate: [440, -200], minaret: [440, -200], base: [-200, -40], whole: [0, -260] } };
  };
  KINDS.pyramid = (A, d) => {
    const { X, Y, S, at, main, into } = d;
    A.pyramid({ into, x: X(330), y: Y(-20), w: 440 * S, h: 290 * S, color: main[0], shade: main[1], at: at + 0.18 });
    A.pyramid({ into, x: X(-60), y: Y(0), w: 760 * S, h: 500 * S, color: main[0], shade: main[1], at: at + 0.48 });
    A.pyramid({ into, x: X(-470), y: Y(0), w: 220 * S, h: 140 * S, color: main[0], shade: main[1], at: at + 0.84 });
    A.palm({ into, x: X(520), y: Y(0), h: 170 * S, at: at + 1.08 });
    return { whole: [0, -260, 1080, 560], top: [-60, -430, 260, 220], dome: [-60, -400, 300, 260], base: [-60, -140, 820, 320], gate: [-60, -90, 300, 200], minaret: [330, -150, 460, 320],
      pin: { top: [-60, -480], dome: [-60, -300], base: [-60, -30], gate: [-60, -60], minaret: [330, -170], whole: [-60, -250] } };
  };
  KINDS.minar = (A, d) => {
    const { X, Y, S, at, main, trim, into, tiers } = d;
    const n = clamp(tiers || 5, 2, 7), H = 900, w0 = 190, w1 = 86;
    A.block({ into, x: X(-330), y: Y(0), w: 300 * S, h: 230 * S, color: "#C8B79B", shade: "#A8977B", arches: 3, tiers: 1, archStyle: "pointed", at: at + 0.18 });
    A.block({ into, x: X(330), y: Y(0), w: 260 * S, h: 160 * S, color: "#C8B79B", shade: "#A8977B", arches: 2, tiers: 1, archStyle: "round", at: at + 0.24 });
    const g = K.sv("g");
    rectP(g, X(-130), Y(-30), 260 * S, 30 * S, main[1], 2 * S);
    for (let k = 0; k < n; k++) {
      const ya = -30 - (H * k) / n, yb = -30 - (H * (k + 1)) / n;
      const wa = w0 + (w1 - w0) * (k / n), wb = w0 + (w1 - w0) * ((k + 1) / n);
      const fill = k >= n - 2 && n > 3 ? trim[0] : main[0];
      pathP(g, `M${X(-wa / 2)} ${Y(ya)} L${X(-wb / 2)} ${Y(yb)} L${X(wb / 2)} ${Y(yb)} L${X(wa / 2)} ${Y(ya)} Z`, fill, 2.4 * S);
      for (let f = -2; f <= 2; f++) pathP(g, `M${X((f * wa) / 6)} ${Y(ya)} L${X((f * wb) / 6)} ${Y(yb)}`, "none", 1.6 * S, K.art.shade(main[1].startsWith("#") ? main[1] : "#A44F30", 0.85));
      if (k < n - 1) {
        pathP(g, `M${X(-wb / 2 - 26)} ${Y(yb + 6)} L${X(wb / 2 + 26)} ${Y(yb + 6)} L${X(wb / 2 + 16)} ${Y(yb + 30)} L${X(-wb / 2 - 16)} ${Y(yb + 30)} Z`, main[1], 2 * S);
        rectP(g, X(-wb / 2 - 28), Y(yb - 12), (wb + 56) * S, 18 * S, trim[0], 1.8 * S);
      }
    }
    const top = -30 - H;
    pathP(g, `M${X(-40)} ${Y(top)} Q${X(0)} ${Y(top - 90)} ${X(40)} ${Y(top)} Z`, trim[0], 2 * S);
    into.append(g); K.draw(g, at + 0.5, 1.6); K.show(g, { at: at + 0.48, until: d.until, enter: "none" });
    return { whole: [0, -490, 900, 1020], top: [0, top + 40, 240, 260], dome: [0, top + 40, 240, 260], minaret: [0, -480, 300, 980], base: [0, -180, 600, 420], gate: [-330, -120, 360, 300],
      pin: { top: [0, top + 30], dome: [0, top + 30], minaret: [0, -500], base: [0, -60], gate: [-330, -120], whole: [0, -500] } };
  };
  KINDS.palace = (A, d) => {
    const { X, Y, S, at, main, trim, dome, into, tiers } = d;
    const n = clamp(tiers || 5, 2, 7), th = 640 / n;
    A.block({ into, x: X(0), y: Y(0), w: 1000 * S, h: 70 * S, color: main[1], shade: main[1], arches: 0, cornice: false, at: at + 0.12 });
    let topW = 940, first = null;
    for (let k = 0; k < n; k++) {
      const wk = 940 * (1 - (0.5 * k) / Math.max(1, n - 1)), y0 = -70 - k * th;
      topW = wk;
      const g = (A.block({ into, x: X(0), y: Y(y0), w: wk * S, h: th * S, color: main[0], shade: main[1], arches: 0, at: at + 0.24 + 0.2 * k }));
      first = first || g;
      const m = Math.max(3, Math.floor(wk / 66));
      for (let i = 0; i < m; i++) {
        const cx = -wk / 2 + ((i + 0.5) * wk) / m, ww = Math.min(34, (wk / m) * 0.5), wh2 = th * 0.46, by = y0 - th * 0.14;
        pathP(g, K.art.archPath(X(cx), Y(by), ww * S, wh2 * S, "round"), "#6E4B3E", 1.6 * S);
        pathP(g, `M${X(cx - ww * 0.75)} ${Y(by - wh2)} Q${X(cx)} ${Y(by - wh2 - ww * 0.9)} ${X(cx + ww * 0.75)} ${Y(by - wh2)} Z`, trim[0], 1.6 * S);
      }
    }
    if (first) pathP(first, K.art.archPath(X(0), Y(-70), 90 * S, th * 0.86 * S, "pointed"), "#4A3A2E", 2 * S);
    const topY = -70 - n * th;
    for (const f of [-0.32, 0, 0.32]) A.chhatri({ into, x: X(f * topW), y: Y(topY), w: 70 * S, h: 100 * S, color: trim[0], shade: trim[1], at: at + 0.96 });
    if (dome !== "none") for (const sx of [-1, 1]) A.dome({ into, x: X(sx * 400), y: Y(-70 - th), w: 110 * S, h: 120 * S, style: dome, color: trim[0], shade: trim[1], at: at + 1.08 });
    return { whole: [0, (topY - 120) / 2, 1080, -topY + 200], gate: [0, -110, 300, 260], top: [0, topY + 20, 520, 280], dome: [0, topY + 20, 520, 280], minaret: [-330, -70 - th, 380, 3 * th], base: [0, -140, 1050, 330],
      pin: { gate: [0, -35], top: [0, topY - 40], dome: [0, topY - 40], minaret: [-380, -70 - th * 0.5], base: [-300, -35], whole: [0, topY / 2] } };
  };
  KINDS.house = (A, d) => {
    const { X, Y, S, at, main, trim, into } = d;
    A.block({ into, x: X(0), y: Y(0), w: 520 * S, h: 290 * S, color: main[0], shade: main[1], arches: 0, windows: 3, rows: 2, door: true, archStyle: "round", at: at + 0.18 });
    A.roof({ into, x: X(0), y: Y(-290), w: 620 * S, h: 220 * S, style: "sloped", color: trim[0] === MATERIAL.marble[0] ? "#A23E2D" : trim[0], at: at + 0.54 });
    A.tree({ into, x: X(-400), y: Y(0), h: 260 * S, at: at + 0.84 });
    A.tree({ into, x: X(410), y: Y(0), h: 200 * S, at: at + 0.96 });
    return { whole: [0, -260, 1000, 600], gate: [0, -70, 200, 200], top: [0, -400, 640, 260], dome: [0, -400, 640, 260], base: [0, -120, 700, 320], minaret: [-400, -150, 300, 300],
      pin: { gate: [0, -60], top: [0, -380], dome: [0, -380], base: [-200, -20], minaret: [-400, -180], whole: [0, -200] } };
  };
  KINDS.bridge = (A, d) => {
    const { X, Y, S, at, main, into, tiers } = d;
    const n = clamp(tiers || 3, 1, 6), W = 1100, top = -260;
    A.water({ into, x: X(-W / 2 - 200), y: Y(-60), w: (W + 400) * S, h: 140 * S, at: at + 0.06, enter: "fade" });
    const g = K.sv("g");
    let dd = `M${X(-W / 2)} ${Y(top)} L${X(W / 2)} ${Y(top)} L${X(W / 2)} ${Y(40)} L${X(-W / 2)} ${Y(40)} Z`;
    pathP(g, dd, main[0], 2.4 * S);
    const aw = W / n;
    for (let k = 0; k < n; k++) {
      const cx = -W / 2 + aw * (k + 0.5), r = aw * 0.38;
      pathP(g, `M${X(cx - r)} ${Y(40)} L${X(cx - r)} ${Y(-40)} A${r * S} ${r * S} 0 0 1 ${X(cx + r)} ${Y(-40)} L${X(cx + r)} ${Y(40)} Z`, "#5E8FB8", 2.4 * S);
    }
    rectP(g, X(-W / 2 - 10), Y(top - 20), (W + 20) * S, 24 * S, main[1], 2 * S);
    for (let k = 0; k <= 22; k++) rectP(g, X(-W / 2 + (k * W) / 22) - 3 * S, Y(top - 70), 6 * S, 50 * S, main[1], 1.4 * S);
    rectP(g, X(-W / 2), Y(top - 74), W * S, 8 * S, main[1], 1.4 * S);
    into.append(g); K.draw(g, at + 0.3, 1.6); K.show(g, { at: at + 0.3, until: d.until, enter: "none" });
    return { whole: [0, -150, 1200, 520], top: [0, -300, 1100, 200], gate: [0, -40, aw + 60, 280], dome: [0, -40, aw + 60, 280], base: [0, -100, 1100, 360], minaret: [-W / 2 + aw / 2, -40, aw + 60, 280],
      pin: { gate: [0, -40], dome: [0, -40], top: [0, -270], base: [-W / 2 + aw, 10], minaret: [-W / 2 + aw, -100], whole: [0, -150] } };
  };
  const FOCUS = new Set(["whole", "dome", "minaret", "gate", "base", "top"]);

  TPL.building = (it, c) => {
    const A = K.art;
    let kind = str(it.kind, 20).toLowerCase().replace(/[\s-]+/g, "_");
    if (!KINDS[kind]) { if (kind) warn(`building kind "${kind}" is not known; drawing a palace`); kind = "palace"; }
    const ww = LAND ? 1600 : 1200, wh = Math.round(ww * K.H / K.W);
    const w = K.world({ full: true, w: ww, h: wh, at: c.at, until: c.until, dur: 0.6 });
    const into = w.g;
    const desert = kind === "pyramid";
    const gy = wh * (LAND ? 0.78 : PORT ? 0.75 : 0.76);
    A.sky({ into, w: ww, h: wh, top: desert ? "#86BFE6" : "#7FC2EA", bottom: desert ? "#F8D9A8" : "#FCE3C2" });
    A.sun({ into, x: ww * 0.83, y: wh * 0.16, r: 46 });
    const rnd = K.rand(7 + kind.length);
    for (let k = 0; k < 3; k++) A.cloud({ into, x: ww * (0.12 + 0.3 * k + 0.08 * rnd()), y: wh * (0.12 + 0.12 * rnd()), w: 160 + 90 * rnd() });
    if (!desert) A.hills({ into, x: 0, w: ww, y: gy - 10, h: 120, color: "#9DB77A", seed: 5 });
    A.ground({ into, y: gy, h: wh - gy, w: ww, color: desert ? "#E2BF83" : "#D8C7A0", grass: !desert });
    const S = Math.min((ww * (LAND ? 0.6 : 0.86)) / 1000, (gy - wh * 0.12) / 1000);
    const cx = ww / 2;
    const X = (x) => cx + x * S, Y = (y) => gy + y * S;
    const dflt = { mughal_tomb: "marble", fort: "sandstone", temple: "ochre", stupa: "white", pyramid: "sand", minar: "sandstone", palace: "pink", house: "white", bridge: "stone" }[kind];
    const main = material(it.color, dflt);
    const trim = material(it.accent, kind === "mughal_tomb" || kind === "fort" || kind === "minar" ? "marble" : dflt === "pink" ? "white" : dflt);
    let dome = str(it.dome, 12).toLowerCase();
    if (!["onion", "hemisphere", "ribbed", "none"].includes(dome)) dome = kind === "palace" ? "none" : "onion";
    const mins = int(it.minarets, kind === "mughal_tomb" ? 2 : 0, 0, 4);
    const tiers = int(it.tiers, 0, 0, 7);
    const parts = KINDS[kind](A, { X, Y, S, at: c.at, until: c.until, main, trim, dome, mins, tiers, into });
    // people for scale
    for (let k = 0; k < 3; k++) A.person({ into, x: X(-430 + k * 170 + 60 * rnd()), y: Y(10 + 16 * k), h: 64 * S + 20, color: ["#5B4636", "#3E5568", "#6B3E5A"][k], pose: k === 1 ? "walk" : "stand", at: c.at + 2.6 });
    A.label("Illustrative reconstruction", { at: c.at + 0.3, until: c.until });
    const name = str(it.name, 40);
    if (name) {
      const e = K.el("div", { class: "k-txt t-name", html: K.inline(name) });
      Object.assign(e.style, { fontSize: px((PORT ? 40 : 36) * u), padding: `${px(8 * u)} ${px(18 * u)}` });
      place(e, { x: M.x, y: M.y + 4 * u });
      K.root.append(e);
      K.show(e, { at: c.at + 0.5, until: c.until, enter: "left" });
      fit(e, M.w * 0.7, null);
    }
    // camera: frame a part so it fills most of the visible stage (between the header and the caption bar)
    const s0 = K.W / ww;
    const visTop = K.layout.main.y, visBot = K.layout.caption.y;
    const frame = (p) => {
      const [px0, py0, pw, ph] = p;
      const z = clamp(Math.min((ww * 0.82) / (pw * S), ((visBot - visTop) / s0) * 0.82 / (ph * S)), 1, 3.4);
      const shift = (K.H / 2 - (visTop + visBot) / 2) / (s0 * z);
      return { x: X(px0), y: Y(py0) + shift, zoom: z };
    };
    const whole = frame(parts.whole);
    const keys = [{ at: c.at, ...whole, zoom: whole.zoom * 1.0, dur: 0.1 }, { at: c.at + 0.2, ...whole, zoom: whole.zoom * 1.08, dur: 6, drift: 0.002 }];
    const stops = arr(it.stops, 12).filter(isObj);
    const stimes = partTimes(stops, c, 1.0);
    stops.forEach((st, k) => {
      const f = FOCUS.has(str(st.focus, 12)) ? str(st.focus, 12) : "whole";
      if (!live(stimes[k], c, 0.8)) return;
      keys.push({ at: stimes[k], ...frame(parts[f] || parts.whole), dur: 1.6, drift: 0.003 });
    });
    w.camera(keys);
    const pins = arr(it.pins, 8).filter(isObj).filter((p) => str(p.label, 40));
    const ptimes = partTimes(pins, c, 0.5);
    const events = stimes.concat(ptimes).filter(Number.isFinite).sort((a2, b2) => a2 - b2);
    pins.forEach((p, k) => {
      if (!live(ptimes[k], c)) return;
      const name = FOCUS.has(str(p.part, 12)) ? str(p.part, 12) : "whole";
      const part = parts[name] || parts.whole;
      const [ax, ay] = (parts.pin && parts.pin[name]) || [part[0], part[1]];
      const side = ax > 60 ? "right" : ax < -60 ? "left" : (k % 2 ? "left" : "right");
      const next = events.find((e) => e > ptimes[k] + 0.3);
      const until = Math.min(next !== undefined ? next : Infinity, c.until);
      w.pin(X(ax), Y(ay), str(p.label, 40), { at: ptimes[k], until, side, len: 90, color: ["yellow", "green", "pink", "blue"][k % 4], sub: str(p.sub, 50) || undefined, size: PORT ? 34 : 28 });
    });
    c.pose(c.at, "explain");
  };

  /* ------------------------------------------------------------------ the chapter */
  const TEACH = new Set(["board", "formula", "numberline", "tree", "plot"]);
  function fallback(it, c) {
    const text = sceneHeading(c.scene) || str(it.title, 80) || str(it.text, 80) || " ";
    const b = c.box;
    const e = K.heading(text, { at: c.at, until: c.until, box: b, y: b.y + b.h * 0.36, size: PORT ? 64 : 66 });
    fit(e, b.w, b.h * 0.6);
  }
  function snapshot() { return [K.root, K.overlay, document.getElementById("k-bgfx"), document.getElementById("k-chrome")].filter(Boolean).map((p) => [p, new Set(p.children)]); }
  function rollback(snap) { snap.forEach(([p, had]) => { [...p.children].forEach((ch) => { if (!had.has(ch)) ch.remove(); }); }); }

  function chapter(plan, meta) {
    plan = isObj(plan) ? plan : {};
    meta = isObj(meta) ? meta : {};
    const first = int(meta.first, 0, 0, Math.max(0, SC.length - 1));
    const t0 = ref([first, 0], 0);
    let list = arr(plan.items, 300).map((it, k) => ({ it, k })).filter(({ it }) => {
      if (!isObj(it) || !TPL[it.t]) { warn(`unknown template "${isObj(it) ? str(it.t, 20) : typeof it}" skipped`); return false; }
      return true;
    });
    let prev = t0;
    list.forEach((x) => { x.at = ref(x.it.at, NaN); if (!Number.isFinite(x.at)) x.at = prev + 1; prev = x.at; });
    list.sort((a, b) => a.at - b.at || a.k - b.k);
    for (let k = 1; k < list.length; k++) if (list[k].at < list[k - 1].at + 0.6) list[k].at = list[k - 1].at + 0.6;
    list.forEach((x, k) => { x.until = k + 1 < list.length ? list[k + 1].at : Infinity; });
    const teacher = plan.presenter === false ? false : plan.presenter === true ? true : list.some((x) => TEACH.has(x.it.t));
    const sp = K.split();
    const area = teacher ? sp.board : M;
    // presenter runs (everything but a building tour) and board runs (consecutive boards share one board)
    const runs = [], boards = [];
    let run = null, brun = null;
    list.forEach((x, k) => {
      const world = x.it.t === "building";
      if (teacher && !world) { if (!run) { run = { at: x.at, until: x.until, poses: [] }; runs.push(run); } run.until = x.until; x.prun = run; } else run = null;
      if (x.it.t === "board") {
        if (!brun) { brun = { until: x.until, board: null, need: 0 }; boards.push(brun); }
        brun.until = x.until; x.brun = brun;
        // the longest page: lines between "page" breaks, plus the title line
        let page = str(x.it.title, 60) ? 1 : 0, most = page;
        arr(x.it.lines, 16).filter(isObj).forEach((l) => { if (l.page && page > (str(x.it.title, 60) ? 1 : 0)) page = 0; page++; most = Math.max(most, page); });
        brun.need = Math.max(brun.need, most);
      } else brun = null;
    });
    list.forEach((x, k) => {
      const c = {
        at: x.at, until: x.until, box: x.it.t === "building" ? M : area, teacher, scene: sceneAt(x.at), first: k === 0, index: k,
        run: x.brun || {}, pose: (t, name) => { if (x.prun && Number.isFinite(t)) x.prun.poses.push({ at: t, pose: name }); },
      };
      const e0 = errors.length, snap = snapshot();
      try {
        TPL[x.it.t](x.it, c);
      } catch (e) {
        errors.splice(e0);
        rollback(snap);
        if (x.brun) x.brun.board = null;
        warn(`${x.it.t} at scene ${c.scene} could not be drawn (${e && e.message}); it shows a heading instead`);
        try { fallback(x.it, c); } catch (e2) { warn("fallback: " + e2.message); }
      }
      if (errors.length > e0) errors.splice(e0).forEach((m) => warn(`${x.it.t} at scene ${c.scene}: ${m}`));
    });
    runs.forEach((r) => {
      const poses = r.poses.filter((p) => p.at >= r.at - 0.01).sort((a, b) => a.at - b.at);
      if (!poses.length || poses[0].at > r.at + 0.01) poses.unshift({ at: r.at, pose: "idle" });
      K.presenter({ at: r.at, until: r.until, box: sp.presenter, poses });
      if (sp.aside) topics(r, sp.aside);
    });
    if (!list.length) warn("no items in this chapter");
  }
  /* portrait: the scene's heading in the free space beside the presenter */
  function topics(r, b) {
    SC.forEach((sc, i) => {
      const a = Math.max(sc.start, r.at), z = Math.min(i + 1 < SC.length ? SC[i + 1].start : Infinity, r.until);
      const text = str(sc.heading, 80);
      if (!text || !(z > a + 0.5)) return;
      const e = K.el("div", { class: "k-txt t-topic" });
      const h = Math.min(b.h * 0.72, 300 * u);
      place(e, { x: b.x, y: b.y + (b.h - h) / 2, w: b.w, h });
      e.style.padding = `${px(18 * u)} ${px(26 * u)}`;
      const sm = K.el("small", { text: "Topic" }); sm.style.fontSize = px(24 * u);
      const bb = K.el("b", { html: K.inline(text) }); bb.style.fontSize = px(40 * u); bb.style.marginTop = px(8 * u);
      e.append(sm, bb);
      K.root.append(e);
      K.show(e, { at: a, until: z, enter: "left" });
      fit(e, b.w, h, [sm, bb]);
    });
  }

  const api = { chapter, compile, ref, templates: Object.keys(TPL), kinds: Object.keys(KINDS), TPL };
  K.tpl = api;
  window.T = api;
})();
