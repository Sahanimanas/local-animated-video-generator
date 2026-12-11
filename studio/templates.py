"""AI scenes, "templates" mode (long videos): Claude fills in ready-made, tested scene templates as JSON in ONE turn
(no tools, no checking rounds) and the app turns that JSON into scene.js deterministically.

    visuals.draw_chapter(mode="templates") -> draw_chapter(cdir, t, chapter, data, ...)
        prompt()   the compact reference (studio/scenes/TEMPLATES.md) + content rules + the chapter's sentences
        claude -p --tools "" --json-schema schema()   one turn, the plan comes back as structured output
        validate() cleans the plan (unknown templates/fields dropped, every [scene, sentence] clamped into the
                   chapter, every scene covered, lists capped); scene_js() writes `K.tpl.chapter(plan, meta);`
        the page draws it with studio/scenes/templates.js (loaded after kit.js by template.html)

Times in the plan are only sentence references [scene, sentence] or [scene, sentence, "word"]; the page resolves
them with K.S / K.findWord, so a re-voiced video stays in sync.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable

KIT = Path(__file__).resolve().parent / "scenes"
TEMPLATES_JS = KIT / "templates.js"
TEMPLATES_MD = KIT / "TEMPLATES.md"
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

KINDS = ("mughal_tomb", "fort", "temple", "stupa", "pyramid", "minar", "palace", "house", "bridge")
FOCUS = ("whole", "dome", "minaret", "gate", "base", "top")
COLORS = ("blue", "pink", "yellow", "orange", "green", "red", "text", "muted")
MATERIALS = ("marble", "white", "sandstone", "red", "stone", "sand", "brick", "gold", "pink", "grey", "ochre", "blue")

# field specs: ("text", n) plain text | ("tex", n) TeX | "ref" | "num" | ("int", lo, hi) | "bool" | ("enum", values)
# | "expr" (safe maths) | "value" (number or expr) | "pair" ([a, b] numbers) | ("list", n, {spec}) | ("obj", {spec})
PART = {"text": ("text", 70), "at": "ref"}
SIDE = {"head": ("text", 40), "at": "ref", "items": ("list", 5, PART)}
SPEC: dict[str, dict] = {
    "title": {"text": ("text", 90), "sub": ("text", 100), "kicker": ("text", 40)},
    "board": {"title": ("text", 60), "lines": ("list", 12, {"x": ("tex", 140), "at": "ref", "note": ("text", 50),
                                                             "hl": "bool", "page": "bool", "color": ("enum", COLORS)})},
    "formula": {"title": ("text", 60), "tex": ("tex", 140), "sub": ("text", 90), "subAt": "ref"},
    "numberline": {"title": ("text", 60), "from": "num", "to": "num", "step": "num",
                   "marks": ("list", 8, {"v": "value", "label": ("tex", 24), "at": "ref", "color": ("enum", COLORS)})},
    "tree": {"title": ("text", 60), "n": ("int", 2, 99999), "then": "ref"},
    "plot": {"title": ("text", 60), "x": "pair", "y": "pair", "xlabel": ("text", 12), "ylabel": ("text", 12),
             "curves": ("list", 3, {"fn": "expr", "label": ("tex", 40), "at": "ref", "color": ("enum", COLORS)}),
             "dots": ("list", 6, {"x": "num", "y": "num", "label": ("tex", 20), "at": "ref"})},
    "building": {"kind": ("enum", KINDS), "name": ("text", 40), "color": "material", "accent": "material",
                 "dome": ("enum", ("onion", "hemisphere", "ribbed", "none")), "minarets": ("int", 0, 4),
                 "tiers": ("int", 1, 7), "stops": ("list", 12, {"at": "ref", "focus": ("enum", FOCUS)}),
                 "pins": ("list", 8, {"part": ("enum", FOCUS), "label": ("text", 40), "sub": ("text", 50), "at": "ref"})},
    "timeline": {"title": ("text", 60), "events": ("list", 6, {"year": ("text", 16), "label": ("text", 50), "at": "ref"})},
    "flow": {"title": ("text", 60), "steps": ("list", 6, {"text": ("text", 60), "at": "ref"})},
    "points": {"title": ("text", 60), "items": ("list", 6, {"text": ("text", 90), "at": "ref"})},
    "cards": {"title": ("text", 60), "items": ("list", 4, {"head": ("tex", 40), "text": ("text", 60), "at": "ref",
                                                            "color": ("enum", COLORS)})},
    "compare": {"title": ("text", 60), "left": ("obj", SIDE), "right": ("obj", SIDE)},
    "summary": {"title": ("text", 40), "items": ("list", 6, {"text": ("text", 90), "at": "ref"})},
}
# what an item must have to be drawn (else it becomes a title card)
REQUIRED = {"board": "lines", "formula": "tex", "tree": "n", "plot": "curves", "timeline": "events", "flow": "steps",
            "points": "items", "cards": "items", "summary": "items"}
MIN_GAP = 1.2  # seconds between two items' starts (else the later one moves to the next sentence)

_RULES = """You are the visual director of a narrated educational video. The narration, its timing and the captions
are done; the app draws the background, header, progress bar and the caption bar with the spoken sentence. You
choose WHAT the picture shows and WHEN, by filling in ready-made scene templates as JSON. You do not write code.

What good looks like:
- The picture EXPLAINS what is being said and changes as the narration moves on (a new part every 1-3 sentences),
  like a good teacher's board or a documentary.
- Maths and science: worked steps line by line on a chalkboard (board) on the sentences that say them, boxed rules
  (formula), number lines, factor trees, plots, processes (flow), A vs B (compare), and a recap (summary) where the
  narration sums up.
- History, places, buildings: show the place (building, the closest kind, with its real colours, dome style and
  minaret count) and tour it: camera stops on the parts as the narration names them, pins naming them; a timeline
  for dates.
- Never invent facts, numbers, dates or quotes the narration does not state. Dates only from the narration.
- On-screen words are short: keywords, numbers, formulas, labels, in Roman letters (English or Hinglish), never a
  sentence copied from the caption. TeX backslashes are doubled in JSON ("\\\\frac{a}{b}" is written "\\\\frac").
- Answer with the JSON object only."""


def version() -> str:
    h = hashlib.sha256()
    for p in (TEMPLATES_JS, TEMPLATES_MD):
        h.update(p.read_bytes() if p.exists() else b"-")
    h.update(_RULES.encode("utf-8"))
    h.update(_TASK.encode("utf-8"))
    return h.hexdigest()[:12]


# ---------------------------------------------------------------------- the prompt
_TASK = """Return {{"items": [...]}} for scenes {first} to {last} only (use these real scene numbers in every R). Start
with an item at [{first}, 0]. Every scene gets at least one item; every line, mark, point, stop and pin gets the
`at` of the sentence (or word) that says it."""


def prompt(t: dict, chapter: dict) -> tuple[str, str]:
    doc = TEMPLATES_MD.read_text(encoding="utf-8") if TEMPLATES_MD.exists() else ""
    system = _RULES + "\n\n" + doc
    first, last = chapter["first"], chapter["last"]
    scenes = t["scenes"]
    lines = [f"Video: {t.get('ratio', '')} ({t['width']}x{t['height']}), title: {t.get('title') or '(none)'}"]
    if chapter.get("of", 1) > 1:
        lines.append(f"You draw chapter {chapter['index']} of {chapter['of']}: scenes {first} to {last}. Other chapters "
                     "are drawn separately with the same look; draw only yours.")
    outline = t.get("outline")
    if isinstance(outline, list) and outline:
        lines += ["", "The whole video, one line a scene (context only):"]
        lines += [("  > " if first <= i <= last else "    ") + f"{i}: {str(x)[:90]}" for i, x in enumerate(outline)]
    lines += ["", "Narration you draw, S(scene,sentence): text"]
    for sc in scenes[first:last + 1]:
        i = sc.get("index", scenes.index(sc))
        lines.append(f"\nScene {i}" + (f" - heading: {sc['heading']}" if sc.get("heading") else ""))
        for j, se in enumerate(sc["sentences"]):
            lines.append(f"S({i},{j}): {se['text']}")
    lines += ["", _TASK.format(first=first, last=last)]
    return system, "\n".join(lines)


def schema() -> dict:
    ref = {"type": "array", "minItems": 2, "maxItems": 3, "items": {"type": ["integer", "string"]}}
    return {"type": "object", "required": ["items"], "properties": {
        "presenter": {"type": "boolean"},
        "items": {"type": "array", "items": {"type": "object", "required": ["t", "at"],
                                             "properties": {"t": {"type": "string", "enum": list(SPEC)}, "at": ref}}}}}


# ---------------------------------------------------------------------- safe maths (the same grammar as templates.js)
_FN = ("sqrt", "sin", "cos", "tan", "abs", "exp", "ln", "log")


def expr_value(src, x: float = 0.0) -> float | None:
    """Evaluate a whitelisted expression (numbers, x or t, + - * / ^ ( ), sqrt sin cos tan abs exp ln log, pi, e) at
    x. None when it cannot be read. Never evals."""
    import math

    if isinstance(src, bool):
        return None
    if isinstance(src, (int, float)):
        return float(src) if math.isfinite(src) else None
    s = str(src or "").lower()
    s = re.sub(r"\s+", "", s).replace("**", "^").replace("×", "*").replace("·", "*").replace("−", "-") \
        .replace("–", "-").replace("÷", "/").replace("√", "sqrt").replace("π", "pi")
    s = re.sub(r"^(y=|f\(x\)=|f\(t\)=)", "", s)
    if not s or len(s) > 160:
        return None
    fns = {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan, "abs": abs, "exp": math.exp,
           "ln": math.log, "log": math.log10}
    pos = [0]

    def peek():
        return s[pos[0]] if pos[0] < len(s) else ""

    def expr():
        a = term()
        while peek() in ("+", "-"):
            op = peek()
            pos[0] += 1
            b = term()
            a = a + b if op == "+" else a - b
        return a

    def term():
        a = unary()
        while True:
            c = peek()
            if c in ("*", "/"):
                pos[0] += 1
                b = unary()
                a = a * b if c == "*" else (a / b if b else float("nan"))
            elif c and re.match(r"[0-9a-z(.]", c):
                a = a * power()
            else:
                return a

    def unary():
        c = peek()
        if c == "-":
            pos[0] += 1
            return -unary()
        if c == "+":
            pos[0] += 1
            return unary()
        return power()

    def power():
        a = atom()
        if peek() == "^":
            pos[0] += 1
            b = unary()
            try:
                return float(a ** b) if not (a < 0 and b != int(b)) else float("nan")
            except (OverflowError, ZeroDivisionError, ValueError):
                return float("nan")
        return a

    def atom():
        c = peek()
        if c == "(":
            pos[0] += 1
            a = expr()
            if peek() != ")":
                raise ValueError
            pos[0] += 1
            return a
        m = re.match(r"\d+\.?\d*|\.\d+", s[pos[0]:])
        if m:
            pos[0] += len(m.group(0))
            return float(m.group(0))
        for name in _FN:
            if s.startswith(name, pos[0]):
                pos[0] += len(name)
                a = power()
                try:
                    return float(fns[name](a))
                except (ValueError, OverflowError):
                    return float("nan")
        if s.startswith("pi", pos[0]):
            pos[0] += 2
            return math.pi
        if c in ("x", "t"):
            pos[0] += 1
            return float(x)
        if c == "e":
            pos[0] += 1
            return math.e
        raise ValueError

    try:
        v = expr()
        if pos[0] != len(s):
            return None
        return v
    except (ValueError, RecursionError, OverflowError, TypeError):
        return None


def expr_ok(src) -> bool:
    """True when the expression can be read and gives a number somewhere on -5..5."""
    import math

    if expr_value(src, 0.5) is None:
        return False
    return any((v := expr_value(src, x / 4)) is not None and math.isfinite(v) for x in range(-20, 21))


# ---------------------------------------------------------------------- validation
_CTRL = {"\x0c": "\\f", "\t": "\\t", "\x08": "\\b", "\x0b": "\\v", "\r": "\\r"}


# TeX the kit's TeX-lite does not know, as the nearest thing it shows well (unknown commands would print their name)
_TEX_SYM = {"Leftarrow": "⇐", "Longrightarrow": "⟹", "implies": "⟹", "iff": "⟺", "Longleftrightarrow": "⟺",
            "longrightarrow": "→", "leftrightarrow": "↔", "uparrow": "↑", "downarrow": "↓", "mapsto": "↦",
            "int": "∫", "oint": "∮", "sum": "Σ", "prod": "Π", "partial": "∂", "nabla": "∇", "propto": "∝",
            "cdots": "⋯", "vdots": "⋮", "ell": "ℓ", "hbar": "ℏ", "prime": "′", "equiv": "≡", "neg": "¬",
            "forall": "∀", "exists": "∃", "lt": "<", "gt": ">", "leqslant": "≤", "geqslant": "≥", "ast": "*",
            "star": "⋆", "square": "□", "checkmark": "✓", "varepsilon": "ε", "epsilon": "ε", "rho": "ρ", "tau": "τ",
            "eta": "η", "zeta": "ζ", "kappa": "κ", "nu": "ν", "xi": "ξ", "psi": "ψ", "chi": "χ", "Omega": "Ω",
            "Phi": "Φ", "Psi": "Ψ", "Lambda": "Λ", "Theta": "Θ", "Pi": "Π", "Gamma": "Γ", "varphi": "φ",
            "vartheta": "θ", "ohm": "Ω", "qquad": " ", "displaystyle": "", "limits": "", "left": "", "right": "",
            "big": "", "Big": "", "bigg": "", "Bigg": "", "middle": ""}
_TEX_BB = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ"}
_TEX_ACCENT = {"vec": "\u20d7", "hat": "\u0302", "bar": "\u0304", "overline": "\u0305", "dot": "\u0307", "tilde": "\u0303"}


def tex_fix(s: str) -> str:
    r"""Map TeX the kit does not know onto what it does (or Unicode): \dfrac -> \frac, \mathbb{R} -> ℝ,
    \vec{v} -> v⃗, \xrightarrow{a} -> →^{a}, \Leftarrow -> ⇐, \mathbf{x} -> {x}."""
    s = re.sub(r"\\[dt]frac(?![a-zA-Z])", lambda m: "\\frac", s)
    s = re.sub(r"\\mathbb\{?([A-Z])\}?", lambda m: _TEX_BB.get(m.group(1), m.group(1)), s)
    s = re.sub(r"\\(?:mathbf|mathit|boldsymbol|bm|mathsf|mathcal|operatorname|textbf|textit)\{([^{}]*)\}",
               lambda m: "{" + m.group(1) + "}", s)
    s = re.sub(r"\\(vec|hat|bar|overline|dot|tilde)\{?([A-Za-z0-9])\}?", lambda m: m.group(2) + _TEX_ACCENT[m.group(1)], s)
    s = re.sub(r"\\x(right|left)arrow\{([^{}]*)\}",
               lambda m: ("→" if m.group(1) == "right" else "←") + "^{" + m.group(2) + "}", s)
    return re.sub(r"\\([a-zA-Z]+)", lambda m: _TEX_SYM.get(m.group(1), m.group(0)), s)


def _plain_fix(s: str) -> str:
    """Text fields: the TeX fixes inside $...$, and ^2 / ^3 outside it as ² / ³."""
    parts = re.split(r"(\$[^$]+\$)", s)
    return "".join(tex_fix(x) if len(x) > 1 and x.startswith("$") and x.endswith("$")
                   else re.sub(r"\^\{?2\}?", "²", re.sub(r"\^\{?3\}?", "³", x)) for x in parts)


def _text(v, n: int, tex: bool = False, fix: bool = True) -> str:
    if v is None or isinstance(v, (dict, list, bool)):
        return ""
    s = str(v)
    if tex:  # a TeX command written with one backslash arrives as a control character: put the backslash back
        for k, r in _CTRL.items():
            s = re.sub(re.escape(k) + r"(?=[a-zA-Z])", lambda m, r=r: r, s)
        s = re.sub(r"\n(?=(eq|abla|ot[a-z]|u\b|i\b))", lambda m: "\\n", s)
    s = re.sub(r"[\x00-\x1f\x7f]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if fix:
        s = tex_fix(s) if tex else _plain_fix(s)
    if len(s) > n:
        cut = s[:n].rsplit(" ", 1)[0] if " " in s[:n] else s[:n]
        s = cut.rstrip(" ,;:-")
    return s


def _num(v) -> float | None:
    import math

    if isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _norm(w: str) -> str:
    return "".join(ch for ch in str(w).lower() if ch.isalnum())


class _Chapter:
    """Sentence references of one chapter: cleaning and their times."""

    def __init__(self, t: dict, chapter: dict):
        self.t = t
        sc = t["scenes"]
        last = min(int(chapter["last"]), len(sc) - 1)
        self.first = max(0, min(int(chapter["first"]), last))
        self.last = last
        self.scenes = sc

    def n(self, s: int) -> int:
        return len(self.scenes[s]["sentences"])

    def clean(self, r, warn: Callable[[str], None] | None = None):
        if isinstance(r, dict):  # {"scene": 3, "sentence": 1}
            r = [r.get("scene", r.get("s")), r.get("sentence", r.get("j", 0)), r.get("word", r.get("w"))]
        if isinstance(r, (int, float)) and not isinstance(r, bool):
            r = [r, 0]
        if not isinstance(r, (list, tuple)) or not r:
            return None
        s, j = _num(r[0]), _num(r[1]) if len(r) > 1 else 0.0
        if s is None:
            return None
        s0 = int(round(s))
        s = max(self.first, min(self.last, s0))
        if s != s0 and warn:
            warn(f"scene {s0} is outside this chapter ({self.first}-{self.last}); moved to scene {s}")
        while self.n(s) == 0 and s > self.first:
            s -= 1
        if self.n(s) == 0:
            return None
        j = max(0, min(self.n(s) - 1, int(round(j if j is not None else 0)) if s == s0 else (0 if s0 < s else self.n(s) - 1)))
        out = [s, j]
        w = r[2] if len(r) > 2 and isinstance(r[2], str) else ""
        w = _text(w, 30)
        if w:
            key = _norm(w)
            for jj in (j, j + 1, j - 1):
                if 0 <= jj < self.n(s) and key and any(_norm(x.get("text", "")).startswith(key)
                                                      for x in self.scenes[s]["sentences"][jj].get("words") or []):
                    out = [s, jj, w]
                    break
            else:
                if warn:
                    warn(f'word "{w}" is not in S({s},{j}); timed to the sentence')
        return out

    def time(self, r) -> float:
        s, j = r[0], r[1]
        se = self.scenes[s]["sentences"][j]
        if len(r) > 2:
            key = _norm(r[2])
            for w in se.get("words") or []:
                if _norm(w.get("text", "")).startswith(key):
                    return float(w["start"])
        return float(se["start"])

    def scene_of(self, tm: float) -> int:
        k = self.first
        for i in range(self.first, self.last + 1):
            if self.scenes[i]["start"] - 0.45 <= tm:
                k = i
        return k

    def heading(self, s: int) -> str:
        sc = self.scenes[s]
        h = _text(sc.get("heading"), 80)
        if h:
            return h
        first = (sc["sentences"][0]["text"] if sc["sentences"] else "")
        return _text(" ".join(str(first).split()[:8]), 80)


def _clean_value(kind, v, ch: _Chapter, warn):
    if kind == "ref":
        return ch.clean(v, warn)
    if kind == "num":
        return _num(v)
    if kind == "bool":
        return True if v is True or v in (1, "true", "yes") else None
    if kind == "pair":
        if isinstance(v, (list, tuple)) and len(v) >= 2:
            a, b = _num(v[0]), _num(v[1])
            if a is not None and b is not None and b > a and b - a <= 1e5:
                return [a, b]
        return None
    if kind == "expr":
        if isinstance(v, (str, int, float)) and not isinstance(v, bool) and expr_ok(v):
            return v if isinstance(v, (int, float)) else _text(v, 120, fix=False)
        if v not in (None, ""):
            warn(f'cannot read the expression "{str(v)[:40]}"')
        return None
    if kind == "value":
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return _num(v)
        if isinstance(v, str) and expr_value(v) is not None:
            return _text(v, 60, fix=False)
        return None
    if kind == "material":
        s = _text(v, 12, fix=False).lower()
        return s if s in MATERIALS or re.fullmatch(r"#[0-9a-f]{6}", s) else None
    if isinstance(kind, tuple):
        if kind[0] in ("text", "tex"):
            s = _text(v, kind[1], kind[0] == "tex")
            return s or None
        if kind[0] == "int":
            f = _num(v)
            return None if f is None else max(kind[1], min(kind[2], int(round(f))))
        if kind[0] == "enum":
            s = _text(v, 20).lower().replace(" ", "_").replace("-", "_") if isinstance(v, str) else None
            return s if s in kind[1] else None
        if kind[0] == "list":
            if isinstance(v, (str, int, float)) and not isinstance(v, bool):
                v = [v]
            if not isinstance(v, list):
                return None
            spec = kind[2]
            out = []
            for x in v:
                if not isinstance(x, dict):  # a bare string for a {text, at} part
                    key = "text" if "text" in spec else "x" if "x" in spec else None
                    x = {key: x} if key and isinstance(x, (str, int, float)) else None
                if x is None:
                    continue
                y = _clean_obj(spec, x, ch, warn)
                if y:
                    out.append(y)
            if len(out) > kind[1]:
                warn(f"a list of {len(out)} was cut to {kind[1]}")
            return out[:kind[1]] or None
        if kind[0] == "obj":
            return _clean_obj(kind[1], v, ch, warn) if isinstance(v, dict) else None
    return None


def _clean_obj(spec: dict, obj: dict, ch: _Chapter, warn) -> dict:
    out = {}
    for k, v in obj.items():
        if k not in spec:
            continue
        cv = _clean_value(spec[k], v, ch, warn)
        if cv is not None and cv != []:
            out[k] = cv
    return out


def _parts(item: dict):
    """Every inner time reference of an item, as (container, key) pairs."""
    for k in ("subAt", "then"):
        if k in item:
            yield item, k
    for v in item.values():
        if isinstance(v, list):
            for x in v:
                if isinstance(x, dict) and "at" in x:
                    yield x, "at"
        elif isinstance(v, dict):
            if "at" in v:
                yield v, "at"
            for x in v.get("items") or []:
                if isinstance(x, dict) and "at" in x:
                    yield x, "at"


def validate(plan: dict, t: dict, chapter: dict) -> tuple[dict, list[str]]:
    """Clean Claude's plan: drop unknown templates/fields, clamp every [scene, sentence] into the chapter's real
    scenes, make sure every scene of the chapter has at least one template (add a heading card), cap list sizes.
    Returns (clean plan, warnings). Never raises on bad content."""
    warnings: list[str] = []
    ch = _Chapter(t, chapter)
    if isinstance(plan, list):
        plan = {"items": plan}
    if not isinstance(plan, dict):
        warnings.append("the plan is not a JSON object")
        plan = {}
    raw = plan.get("items")
    if not isinstance(raw, list):
        raw = []
        warnings.append("the plan has no items list")
    n_scenes = ch.last - ch.first + 1
    cap = max(12, 8 * n_scenes)
    items = []
    for k, it in enumerate(raw):
        if not isinstance(it, dict):
            warnings.append(f"item {k} is not an object; skipped")
            continue
        tname = _text(it.get("t") or it.get("template") or it.get("type"), 20).lower()
        if tname not in SPEC:
            warnings.append(f'unknown template "{tname}" skipped')
            continue
        wl = lambda m, k=k, tname=tname: warnings.append(f"{tname} (item {k}): {m}")  # noqa: E731
        at = ch.clean(it.get("at"), wl)
        clean = {"t": tname, "at": at}
        clean.update(_clean_obj(SPEC[tname], it, ch, wl))
        if tname == "plot" and clean.get("curves"):
            clean["curves"] = [c for c in clean["curves"] if c.get("fn") is not None] or None
            if not clean["curves"]:
                clean.pop("curves")
        if tname == "compare" and not any((clean.get(s) or {}).get("items") or (clean.get(s) or {}).get("head")
                                          for s in ("left", "right")):
            clean = {"t": "title", "at": at, "text": _text(it.get("title"), 90)}
        need = REQUIRED.get(tname)
        if need and not clean.get(need):
            wl(f'it has no usable "{need}"; it shows a title card instead')
            clean = {"t": "title", "at": at, "text": clean.get("title") or ""}
        if tname == "numberline":
            _fix_numberline(clean)
        items.append(clean)
    if len(items) > cap:
        warnings.append(f"{len(items)} items cut to {cap}")
        items = items[:cap]
    # every item has a start: missing ones follow the previous item
    prev = [ch.first, 0]
    for it in items:
        if it["at"] is None:
            it["at"] = list(prev)
        prev = it["at"]
    items.sort(key=lambda it: ch.time(it["at"]))  # stable: equal times keep Claude's order
    # starts too close together: the later one moves on a sentence (a title card just before a board yields)
    out: list[dict] = []
    for it in items:
        if out and ch.time(it["at"]) - ch.time(out[-1]["at"]) < MIN_GAP:
            s, j = it["at"][0], it["at"][1]
            if out[-1]["t"] == "title" and it["t"] != "title" and (len(out) < 2 or ch.time(out[-2]["at"]) <= ch.time(it["at"]) - MIN_GAP):
                warnings.append(f"title card at S({s},{j}) replaced by the {it['t']} starting with it")
                out[-1] = it
                continue
            if j + 1 < ch.n(s):
                it["at"] = [s, j + 1]
                if ch.time(it["at"]) - ch.time(out[-1]["at"]) >= MIN_GAP:
                    warnings.append(f"{it['t']} moved to S({s},{j + 1}): two items started together")
                    out.append(it)
                    continue
            warnings.append(f"{it['t']} at S({s},{j}) dropped: another item starts at the same time")
            continue
        out.append(it)
    items = out
    # inner times: inside the item's own span
    for k, it in enumerate(items):
        a = ch.time(it["at"])
        b = ch.time(items[k + 1]["at"]) if k + 1 < len(items) else float("inf")
        _clip_parts(it, a, b, ch, warnings)
    # every scene: its first item starts at its first sentence, and a scene with no item of its own gets a heading
    # card unless the item running into it still has parts timed in it (a building tour going on, say)
    starts = {}
    for it in items:
        starts.setdefault(it["at"][0], it)
    added = []
    for s in range(ch.first, ch.last + 1):
        if ch.n(s) == 0:
            continue
        s0 = ch.time([s, 0])
        running = [it for it in items if ch.time(it["at"]) < s0 - 0.01]
        carried = running and any(s0 - 0.01 <= ch.time(c[k]) and c[k][0] == s for c, k in _parts(running[-1]))
        if s in starts:
            it = starts[s]
            if it["at"][1] != 0 and not carried:
                it["at"] = [s, 0]
            continue
        if carried:
            continue
        added.append({"t": "title", "at": [s, 0], "text": ch.heading(s)})
        warnings.append(f"scene {s} had no template; it shows its heading")
    if added:
        items = sorted(items + added, key=lambda it: ch.time(it["at"]))
    # title cards without text show the scene heading
    for it in items:
        if it["t"] == "title" and not it.get("text"):
            it["text"] = ch.heading(it["at"][0])
    clean = {"items": items}
    if isinstance(plan.get("presenter"), bool):
        clean["presenter"] = plan["presenter"]
    return clean, warnings


def _clip_parts(it: dict, a: float, b: float, ch: _Chapter, warnings: list[str]) -> None:
    def keep(x) -> bool:
        r = x.get("at")
        return r is None or ch.time(r) < b - 0.3
    for key in ("lines", "marks", "curves", "dots", "stops", "pins", "events", "steps", "items"):
        lst = it.get(key)
        if isinstance(lst, list):
            kept = [x for x in lst if keep(x)]
            if len(kept) < len(lst):
                warnings.append(f"{it['t']}: {len(lst) - len(kept)} part(s) timed after the item ends were dropped")
            for x in kept:
                if x.get("at") is not None and ch.time(x["at"]) < a:
                    x["at"] = list(it["at"])
            if kept:
                it[key] = kept
            else:
                it.pop(key)
    for side in ("left", "right"):
        sd = it.get(side)
        if isinstance(sd, dict):
            if sd.get("at") is not None and not keep(sd):
                it.pop(side)
                continue
            lst = sd.get("items") or []
            kept = [x for x in lst if keep(x)]
            for x in kept:
                if x.get("at") is not None and ch.time(x["at"]) < a:
                    x["at"] = list(it["at"])
            if kept:
                sd["items"] = kept
            else:
                sd.pop("items", None)
    for k in ("subAt", "then"):
        if k in it and (ch.time(it[k]) >= b - 0.3 or ch.time(it[k]) < a):
            it.pop(k)
    if it["t"] in REQUIRED and not it.get(REQUIRED[it["t"]]):  # everything was too late: a title card
        warnings.append(f"{it['t']} at S({it['at'][0]},{it['at'][1]}) had nothing left inside its time; a title card")
        title, at = it.get("title") or "", it.get("at") or [ch.first, 0]
        it.clear()
        it.update({"t": "title", "at": at, "text": title})


def _fix_numberline(it: dict) -> None:
    a, b = it.get("from"), it.get("to")
    if a is None or b is None or not b > a:
        a, b = -3.0, 3.0
    vals = [expr_value(m["v"]) for m in it.get("marks") or [] if m.get("v") is not None]
    vals = [v for v in vals if v is not None]
    if vals:
        import math
        a, b = min(a, math.floor(min(vals))), max(b, math.ceil(max(vals)))
    if b - a > 1e6:
        b = a + 1e6
    it["from"], it["to"] = a, b
    it["marks"] = [m for m in it.get("marks") or [] if m.get("v") is not None]
    if not it["marks"]:
        it.pop("marks")


# ---------------------------------------------------------------------- scene.js
def scene_js(plan: dict, t: dict, chapter: dict) -> str:
    """Deterministic scene.js text from a validated plan."""
    meta = {"first": int(chapter["first"]), "last": int(chapter["last"])}
    body = json.dumps(plan, ensure_ascii=False, sort_keys=True, indent=1)
    return ("// Written by Video Studio from scenes.json (Claude filled in the scene templates; studio/scenes/TEMPLATES.md).\n"
            f"K.tpl.chapter({body}, {json.dumps(meta, sort_keys=True)});\n")


# ---------------------------------------------------------------------- Claude
def _plan_from(result: dict, tool_input: dict | None):
    so = result.get("structured_output")
    if isinstance(so, dict):
        return so
    if isinstance(tool_input, dict) and tool_input:
        return tool_input
    text = str(result.get("result") or "")
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    cand = m.group(1) if m else text[text.find("{"):text.rfind("}") + 1] if "{" in text else ""
    if cand:
        try:
            v = json.loads(cand)
            return v if isinstance(v, (dict, list)) else None
        except ValueError:
            return None
    return None


def draw_chapter(cdir: Path, t: dict, chapter: dict, data: dict, *, on_log: Callable[[str], None],
                 register: Callable[[subprocess.Popen], None], timeout_s: float = 600) -> dict:
    """Run claude once (no tools, --json-schema, --output-format stream-json), parse its JSON, validate,
    write cdir/scenes.json and cdir/scene.js, append Claude's raw output to cdir/claude.log.
    Returns {"warnings": [...], "seconds": float}. Raises visuals.VisualsError on failure (no CLI, non-zero exit
    without a result, no parsable JSON)."""
    from . import visuals  # visuals imports this module inside a function; importing it here is safe

    exe = visuals.claude_exe(data)
    if not exe:
        raise visuals.VisualsError("The claude CLI was not found. Install Claude Code or set its path in Settings.")
    cdir = Path(cdir)
    cdir.mkdir(parents=True, exist_ok=True)
    if TEMPLATES_JS.exists() and not (cdir / "templates.js").exists():
        shutil.copyfile(TEMPLATES_JS, cdir / "templates.js")
    system, user = prompt(t, chapter)
    sys_path = cdir / "system_prompt.md"
    sys_path.write_text(system, encoding="utf-8")
    cmd = [exe, "-p", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
           "--strict-mcp-config", "--tools", "", "--json-schema", json.dumps(schema(), separators=(",", ":")),
           # a file, not an argument: Windows command lines stop at 32K characters
           "--append-system-prompt-file", str(sys_path)]
    model = (data.get("claude_model") or "").strip()
    if model:
        cmd += ["--model", model]
    env = {**os.environ, "PYTHONUTF8": "1"}
    if data.get("claude_config_dir"):
        env["CLAUDE_CONFIG_DIR"] = data["claude_config_dir"]
    t0 = time.time()
    result, tool_input, timed_out = {}, None, [False]
    with open(cdir / "claude.log", "a", encoding="utf-8") as lf:
        lf.write(f"\n=== templates mode, {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
        proc = subprocess.Popen(cmd, cwd=str(cdir), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env,
                                creationflags=_NO_WINDOW)
        register(proc)

        def kill():
            timed_out[0] = True
            try:
                proc.kill()
            except OSError:
                pass
        watchdog = threading.Timer(timeout_s, kill)
        watchdog.daemon = True
        watchdog.start()
        try:
            try:
                proc.stdin.write(user)
                proc.stdin.close()
            except OSError:
                pass
            said = False
            for line in proc.stdout:
                lf.write(line)
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if ev.get("type") == "assistant":
                    for part in ev.get("message", {}).get("content", []) or []:
                        if part.get("type") == "tool_use" and part.get("name") == "StructuredOutput":
                            tool_input = part.get("input")
                    if not said:
                        said = True
                        on_log("Claude is filling in the templates")
                elif ev.get("type") == "result":
                    result = ev
            code = proc.wait()
        finally:
            watchdog.cancel()
    secs = time.time() - t0
    if timed_out[0]:
        raise visuals.VisualsError(f"Claude took too long filling in the templates ({secs:.0f} s).")
    raw = _plan_from(result, tool_input) if (result or tool_input) else None
    if raw is None:
        if code != 0 and not result:
            raise visuals.VisualsError(f"Claude stopped (exit {code}); see claude.log.")
        if result.get("is_error"):
            raise visuals.VisualsError("Claude reported an error: " + str(result.get("result", ""))[:300])
        raise visuals.VisualsError("Claude's answer had no JSON plan; see claude.log.")
    plan, warnings = validate(raw, t, chapter)
    (cdir / "scenes.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    (cdir / "scene.js").write_text(scene_js(plan, t, chapter), encoding="utf-8")
    on_log(f"Claude filled in {len(plan['items'])} templates in {secs:.0f} s")
    return {"warnings": warnings, "seconds": secs}
