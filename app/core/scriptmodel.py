"""The video script: loading, the sample template, and validation against what the engine accepts.

A script (script.json in a project) is what engine/explainer.py renders:

    {"concept": ..., "header": ..., "voice": "af_heart", "font": "Segoe UI", "language": "english",
     "segments": [{"id", "say": [sentences], "show": caption, "layout"?, "tail"?, "keep"?, "visual": [pieces]}]}

The app adds two keys the engine ignores: "speed" (narration speed for Kokoro) and "brand" (the words
beside the logo in the top-right corner).
"""
from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass

from . import pieces as P
from . import sources as S
from .voices import ALL_VOICES, DEFAULT_SPEED, DEFAULT_VOICE, has_devanagari

ID_RE = re.compile(r"^[A-Za-z0-9_\-]+$")
CUE_RE = re.compile(r"^(at|[a-z]+_at)$")


@dataclass
class Problem:
    level: str        # "error" (the render would fail) or "warning" (renders, but probably not what you meant)
    message: str
    segment: int | None = None   # index into segments, None for the script itself
    piece: int | None = None     # index into the segment's visual list

    def where(self, script: dict | None = None) -> str:
        if self.segment is None:
            return "Script"
        sid = ""
        if script:
            try:
                sid = script["segments"][self.segment].get("id", "")
            except (KeyError, IndexError, AttributeError, TypeError):
                pass
        loc = f"Segment {self.segment + 1}" + (f" ({sid})" if sid else "")
        if self.piece is not None:
            loc += f", piece {self.piece + 1}"
        return loc


def template(title: str = "The Pythagorean theorem") -> dict:
    """The sample a new project starts from: a host intro, a title, two narrated segments and a summary."""
    return {
        "concept": title,
        "header": title,
        "language": "english",
        "voice": DEFAULT_VOICE,
        "speed": DEFAULT_SPEED,
        "font": "Segoe UI",
        "brand": "",
        "segments": [
            {"id": "s01_intro",
             "say": ["Hi, I'm Riya!", "Today we look at right triangles.", "One simple rule connects their three sides."],
             "show": "Right triangles: one rule connects the three sides",
             "layout": "split",
             "visual": [{"t": "host", "pose": "wave", "at": 0},
                        {"t": "title", "text": title, "sub": "One rule for every right triangle", "glow": False,
                         "at": 1, "sub_at": 2}]},
            {"id": "s02_rule",
             "say": ["In a right triangle, the longest side is called the hypotenuse.",
                     "Square each of the two shorter sides, and add them.",
                     "The total is the square of the hypotenuse."],
             "show": "Square the two shorter sides and add them: you get the square of the hypotenuse",
             "visual": [{"t": "text", "text": "The longest side is the hypotenuse, c", "color": "muted", "size": 30, "at": 0},
                        {"t": "chips", "items": [["a", "blue"], ["b", "orange"], ["c", "green"]], "at": 1},
                        {"t": "math", "text": "a² + b² = c²", "color": "blue", "size": 60, "box": True, "at": 2}]},
            {"id": "s03_example",
             "say": ["Take a triangle whose shorter sides are three and four.",
                     "Three squared is nine, and four squared is sixteen.",
                     "Nine plus sixteen is twenty five, so the hypotenuse is five."],
             "show": "3² + 4² = 9 + 16 = 25 = 5², so the hypotenuse is 5",
             "visual": [{"t": "steps", "items": ["Sides a = 3 and b = 4", "3² = 9 and 4² = 16", "9 + 16 = 25 = 5²"],
                         "at": [0, 1, 2]},
                        {"t": "math", "text": "c = 5", "color": "orange", "box": True, "at": 2}]},
            {"id": "s04_summary",
             "say": ["So whenever you see a right angle, remember this rule.", "a squared plus b squared equals c squared."],
             "show": "a² + b² = c² for every right triangle",
             "layout": "split",
             "tail": 1.2,
             "visual": [{"t": "host", "pose": "cheer", "at": 0, "act_at": 1},
                        {"t": "math", "text": "a² + b² = c²", "color": "blue", "size": 60, "box": True, "at": 0},
                        {"t": "text", "text": "Works for every right triangle", "color": "amber", "size": 30, "at": 1}]},
        ],
    }


def new_segment(existing_ids: list[str]) -> dict:
    n = len(existing_ids) + 1
    sid = f"s{n:02d}_new"
    while sid in existing_ids:
        n += 1
        sid = f"s{n:02d}_new"
    return {"id": sid, "say": ["A new sentence for the narrator."], "show": "A caption for this segment", "visual": []}


def unique_id(base: str, existing: list[str]) -> str:
    if base not in existing:
        return base
    i = 2
    while f"{base}_{i}" in existing:
        i += 1
    return f"{base}_{i}"


def loads(text: str) -> dict:
    """Parse script JSON; raises ValueError with a line/column message on bad JSON."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON error at line {e.lineno}, column {e.colno}: {e.msg}") from None
    if not isinstance(data, dict):
        raise ValueError("The script must be a JSON object ({ ... }).")
    return data


def dumps(script: dict) -> str:
    return json.dumps(script, indent=2, ensure_ascii=False) + "\n"


def clone(script: dict) -> dict:
    return copy.deepcopy(script)


# ---------------------------------------------------------------------------------------- validation
def _is_text(v) -> bool:
    return isinstance(v, str)


def _check_color(val, problems, si, pi, what="colour"):
    if not isinstance(val, str):
        problems.append(Problem("error", f"{what} must be a string, got {type(val).__name__}", si, pi))
    elif val not in P.COLOR_NAMES and not re.fullmatch(r"#[0-9A-Fa-f]{6}", val):
        problems.append(Problem("warning", f'unknown {what} "{val}" (use {", ".join(P.COLOR_NAMES)} or #RRGGBB)', si, pi))


def validate_piece(v, n_sentences: int, si: int | None = None, pi: int | None = None) -> list[Problem]:
    out: list[Problem] = []
    if not isinstance(v, dict):
        return [Problem("error", "a piece must be a JSON object", si, pi)]
    kind = v.get("t")
    if kind is None:
        return [Problem("error", 'a piece needs "t", its type', si, pi)]
    spec = P.BY_KIND.get(kind)
    if spec is None:
        if kind in P.ENGINE_KINDS:
            return [Problem("warning", f'"{kind}" is drawn by the engine but the app has no template for it, so its keys are not checked', si, pi)]
        return [Problem("error", f'unknown piece type "{kind}"', si, pi)]
    for key in spec.required:
        if key not in v:
            out.append(Problem("error", f'"{kind}" needs "{key}"', si, pi))
    last = max(n_sentences - 1, 0)
    for key, val in v.items():
        if not CUE_RE.match(key):
            continue
        vals = val if isinstance(val, list) else [val]
        for x in vals:
            if isinstance(x, bool) or not isinstance(x, int):
                out.append(Problem("error", f'"{key}" must be a sentence number (0, 1, 2, ...), got {json.dumps(x)}', si, pi))
            elif x < 0 or x > last:
                out.append(Problem("warning", f'"{key}": {x} is past the last sentence ({last}); it will appear at sentence {min(max(x, 0), last)}', si, pi))
        if isinstance(val, list) and key == "at" and not spec.per_item_at:
            out.append(Problem("error", f'"{kind}" takes one sentence number in "at", not a list', si, pi))
    ik = spec.items_key
    items = v.get(ik)
    if ik in v and not isinstance(items, list):
        out.append(Problem("error", f'"{ik}" must be a list', si, pi))
        items = None
    if spec.per_item_at and isinstance(items, list) and isinstance(v.get("at"), list) and len(v["at"]) < len(items):
        out.append(Problem("error", f'"at" lists {len(v["at"])} sentence numbers for {len(items)} {ik}', si, pi))
    if kind == "board" and isinstance(v.get("at"), list) and not v["at"]:
        out.append(Problem("error", '"at" needs a sentence number per step', si, pi))
    if kind == "board" and "box" in v and not (isinstance(v["box"], list) and all(isinstance(b, int) for b in v["box"])):
        out.append(Problem("error", '"box" must list step numbers (0 = the first step)', si, pi))
    if isinstance(items, list):
        shape = {"chips": 2, "cards": 3, "roadmap": 4, "crew": 3, "people": 3, "board": 2}.get(kind)
        for k, it in enumerate(items):
            if kind == "board" and isinstance(it, dict):
                if "m" not in it:
                    out.append(Problem("error", f'step {k + 1} written as an object needs "m" (its maths)', si, pi))
                continue
            if shape and (not isinstance(it, list) or len(it) != shape):
                out.append(Problem("error", f'item {k + 1} of "{kind}" must be a list of {shape} values', si, pi))
                continue
            if kind == "steps" and not _is_text(it):
                out.append(Problem("error", f"step {k + 1} must be text", si, pi))
            if kind in ("chips",):
                _check_color(it[1], out, si, pi, f"item {k + 1} colour")
            if kind in ("cards",):
                _check_color(it[2], out, si, pi, f"item {k + 1} colour")
            if kind == "roadmap":
                _check_color(it[3], out, si, pi, f"item {k + 1} colour")
            if kind == "crew" and it[2] not in P.CAST:
                out.append(Problem("error", f'item {k + 1}: "{it[2]}" is not a character ({", ".join(P.CAST)})', si, pi))
            if kind == "people" and it[0] not in P.CAST:
                out.append(Problem("error", f'item {k + 1}: "{it[0]}" is not a character ({", ".join(P.CAST)})', si, pi))
    if "color" in v:
        _check_color(v["color"], out, si, pi)
    if kind == "host" and v.get("pose", "wave") not in P.POSES:
        out.append(Problem("warning", f'pose "{v.get("pose")}" does nothing (use {", ".join(P.POSES)})', si, pi))
    if kind == "graph":
        for key in ("a", "b", "c"):
            if key in v and (isinstance(v[key], bool) or not isinstance(v[key], (int, float))):
                out.append(Problem("error", f'"{key}" must be a number', si, pi))
        if v.get("a") == 0:
            out.append(Problem("error", '"a" must not be 0 (it is a quadratic)', si, pi))
        for key in ("xr", "yr"):
            r = v.get(key)
            if r is not None and not (isinstance(r, list) and len(r) == 2 and all(isinstance(x, (int, float)) for x in r) and r[0] < r[1]):
                out.append(Problem("error", f'"{key}" must be [low, high] with low < high', si, pi))
    if kind == "area":
        cols, rows, cells = v.get("cols"), v.get("rows"), v.get("cells")
        if isinstance(cols, list) and isinstance(rows, list) and isinstance(cells, list):
            if not (1 <= len(cols) <= 2 and 1 <= len(rows) <= 2):
                out.append(Problem("error", '"cols" and "rows" take one or two entries each', si, pi))
            elif len(cells) < len(rows) or any(not isinstance(r, list) or len(r) < len(cols) for r in cells[:len(rows)]):
                out.append(Problem("error", '"cells" needs a row per entry in "rows", each with a cell per entry in "cols"', si, pi))
    if kind in ("path",):
        for key in ("inner", "outer"):
            if key in v and not (isinstance(v[key], list) and len(v[key]) == 2):
                out.append(Problem("error", f'"{key}" must be [width, height]', si, pi))
    if kind == "journey" and "rows" in v and not (isinstance(v["rows"], list) and len(v["rows"]) == 2):
        out.append(Problem("error", '"rows" must be two [speed, time] pairs', si, pi))
    if "labels" in v and not isinstance(v["labels"], dict):
        out.append(Problem("error", '"labels" must be an object of words', si, pi))
    return out


def validate(script) -> list[Problem]:
    """Everything that would stop the engine, as errors, and likely mistakes, as warnings."""
    out: list[Problem] = []
    if not isinstance(script, dict):
        return [Problem("error", "The script must be a JSON object.")]
    segs = script.get("segments")
    if not isinstance(segs, list) or not segs:
        return [Problem("error", 'The script needs "segments": a list with at least one segment.')]
    voice = script.get("voice", DEFAULT_VOICE)
    if voice not in ALL_VOICES:
        out.append(Problem("warning", f'voice "{voice}" is not in the app\'s list of Kokoro voices'))
    speed = script.get("speed", DEFAULT_SPEED)
    if isinstance(speed, bool) or not isinstance(speed, (int, float)) or not 0.5 <= speed <= 2.0:
        out.append(Problem("error", '"speed" must be a number from 0.5 to 2.0'))
    font = script.get("font", "Segoe UI")
    out += [Problem(level, msg) for level, msg in S.validate_script(script)]
    seen: dict[str, int] = {}
    any_devanagari = False
    for si, seg in enumerate(segs):
        if not isinstance(seg, dict):
            out.append(Problem("error", "a segment must be a JSON object", si))
            continue
        sid = seg.get("id")
        if not isinstance(sid, str) or not sid:
            out.append(Problem("error", 'needs an "id"', si))
        elif not ID_RE.match(sid):
            out.append(Problem("error", f'id "{sid}" may use only letters, digits, _ and - (it names the narration file)', si))
        elif sid in seen:
            out.append(Problem("error", f'id "{sid}" is used by segment {seen[sid] + 1} too', si))
        else:
            seen[sid] = si
        say = seg.get("say")
        if not isinstance(say, list) or not say or not all(isinstance(s, str) and s.strip() for s in say):
            out.append(Problem("error", 'needs "say": at least one sentence, none empty', si))
            n = 1
        else:
            n = len(say)  # narration is heard, not shown: only captions and pieces need the font
        show = seg.get("show")
        if not isinstance(show, str):
            out.append(Problem("error", 'needs "show": the caption text', si))
        elif has_devanagari(show):
            any_devanagari = True
        layout = seg.get("layout", "stack")
        if layout not in P.LAYOUTS:
            out.append(Problem("warning", f'layout "{layout}" is not stack, split or row; it will stack', si))
        tail = seg.get("tail", 0.35)
        if isinstance(tail, bool) or not isinstance(tail, (int, float)) or tail < 0:
            out.append(Problem("error", '"tail" must be a number of seconds, 0 or more', si))
        vis = seg.get("visual", [])
        if not isinstance(vis, list):
            out.append(Problem("error", '"visual" must be a list of pieces', si))
            continue
        for pi, v in enumerate(vis):
            out += validate_piece(v, n, si, pi)
            if isinstance(v, dict) and has_devanagari(json.dumps(v, ensure_ascii=False)):
                any_devanagari = True
        if layout == "split" and len(vis) == 1:
            out.append(Problem("warning", '"split" needs two or more pieces (the first goes on the left)', si))
        out += [Problem(level, msg, si) for level, msg in S.validate_source(seg, n)]
    if any_devanagari and font != "Nirmala UI":
        out.append(Problem("warning", f'the script has Devanagari text but the caption font is {font}; use Nirmala UI'))
    return out


def errors(problems: list[Problem]) -> list[Problem]:
    return [p for p in problems if p.level == "error"]
