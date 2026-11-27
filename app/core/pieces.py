"""Every visual piece the engine draws (engine/explainer.py docstring and Explainer.build, plus the
illustrated scenes in engine/characters.py), with a template snippet and what the validator checks.

A piece is a JSON object with "t" (its type) and "at" (the sentence it appears at, 0 = the segment's
first sentence). Keys ending in "_at" cue a later part of the piece to a later sentence.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

COLOR_NAMES = ("ink", "muted", "night", "blue", "orange", "green", "amber", "violet")


def _cast() -> tuple:
    """The characters engine/characters.py can draw (its CAST), read from the file so a re-synced engine's new
    people are accepted without changing the app."""
    try:
        text = (Path(__file__).resolve().parents[2] / "engine" / "characters.py").read_text(encoding="utf-8")
        block = text[text.index("CAST = {"):]
        block = block[:block.index("\n}")]
        names = tuple(re.findall(r'^\s+"([a-z_]+)": dict\(', block, re.M))
        if names:
            return names
    except (OSError, ValueError):
        pass
    return ("riya", "ramesh", "engineer", "architect", "economist", "programmer")


CAST = _cast()


def engine_kinds() -> frozenset:
    """Every piece type engine/explainer.py's Explainer.build() draws, read from the file. A piece the engine
    gained after the app was written is still accepted (with a warning that the app has no template for it)."""
    try:
        text = (Path(__file__).resolve().parents[2] / "engine" / "explainer.py").read_text(encoding="utf-8")
        body = text[text.index("def build(self, v):"):text.index('raise ValueError(f"unknown visual')]
    except (OSError, ValueError):
        return frozenset()
    kinds = set(re.findall(r'kind == "([a-z_]+)"', body))
    for group in re.findall(r"kind in \(([^)]*)\)", body):
        kinds |= set(re.findall(r'"([a-z_]+)"', group))
    return frozenset(kinds)


ENGINE_KINDS = engine_kinds()
LAYOUTS = ("stack", "split", "row")
POSES = ("wave", "point", "cheer")


@dataclass(frozen=True)
class Piece:
    kind: str
    group: str
    summary: str
    snippet: dict
    required: tuple = ()
    # "at" is a list with one sentence per item for these (steps, cards, roadmap, crew)
    per_item_at: bool = False
    notes: str = ""
    items_key: str = "items"
    labels: tuple = field(default=())


GROUPS = ("Words and formulas", "Graphs and figures", "Worked examples", "Characters and scenes")

PIECES: tuple[Piece, ...] = (
    # ------------------------------------------------------------------ words and formulas
    Piece("title", "Words and formulas", "The opening card: a title and a subtitle",
          {"t": "title", "text": "Your title", "sub": "A short subtitle", "at": 0, "sub_at": 1},
          ("text",), notes='Beside the host, add "glow": false (she has her own spotlight).'),
    Piece("math", "Words and formulas", "A formula line, written stroke by stroke (Cambria Math)",
          {"t": "math", "text": "a² + b² = c²", "color": "blue", "at": 0}, ("text",),
          notes='Optional: "size" (default 50), "box": true for a frame.'),
    Piece("text", "Words and formulas", "A line of words",
          {"t": "text", "text": "A line of words", "size": 32, "color": "ink", "at": 0}, ("text",),
          notes='Optional: "bold": true.'),
    Piece("chips", "Words and formulas", "A row of tags, e.g. a = 2, b = -5",
          {"t": "chips", "items": [["a = 3", "blue"], ["b = 4", "orange"], ["c = ?", "green"]], "at": 0}, ("items",)),
    Piece("steps", "Words and formulas", "Numbered steps, each at its own sentence",
          {"t": "steps", "items": ["First step", "Second step", "Third step"], "at": [0, 1, 2]}, ("items",), per_item_at=True),
    Piece("cards", "Words and formulas", "Summary cards in a row: [head, body, colour]",
          {"t": "cards", "items": [["D > 0", "two real roots", "green"], ["D = 0", "one root", "amber"],
                                   ["D < 0", "no real roots", "orange"]], "at": [0, 1, 2]}, ("items",), per_item_at=True),
    Piece("roadmap", "Words and formulas", "Stops joined by a line that grows stop by stop",
          {"t": "roadmap", "items": [["Step 1", "First stop", "what happens here", "blue"],
                                     ["Step 2", "Second stop", "what comes next", "green"],
                                     ["Step 3", "Third stop", "where it leads", "orange"]], "at": [0, 1, 2]},
          ("items",), per_item_at=True),
    # ------------------------------------------------------------------ graphs and figures
    Piece("graph", "Graphs and figures", "y = ax² + bx + c with its real roots",
          {"t": "graph", "a": 1, "b": -1, "c": -2, "xr": [-3, 4], "yr": [-3, 5], "label": "y = x² − x − 2",
           "at": 0, "curve_at": 0, "roots_at": 1}, ("a", "b", "c"),
          notes='Optional: "roots": false, "color".'),
    Piece("rect", "Graphs and figures", "A rectangle with its sides and area",
          {"t": "rect", "w": "x + 3", "h": "x", "area": "x(x + 3) = 40", "at": 0, "area_at": 1}, ("w", "h", "area")),
    Piece("area", "Graphs and figures", "An area model of a product of two brackets",
          {"t": "area", "cols": ["x", "3"], "rows": ["x", "2"], "cells": [["x²", "3x"], ["2x", "6"]], "at": 0, "cells_at": 1},
          ("cols", "rows", "cells")),
    Piece("path", "Graphs and figures", "A path of uniform width round a rectangle",
          {"t": "path", "inner": ["20 m", "10 m"], "outer": ["20 + 2x", "10 + 2x"], "at": 0, "outer_at": 1}, ("inner", "outer")),
    Piece("pole", "Graphs and figures", "A pole on a circular park: diameter AB, P on the circle",
          {"t": "pole", "d": "13 m", "a": "x + 7", "b": "x", "at": 0, "p_at": 1, "right_at": 2}),
    Piece("teams", "Graphs and figures", "n teams, a line for each match",
          {"t": "teams", "n": 5, "at": 0}),
    Piece("journey", "Graphs and figures", "The same distance at two speeds",
          {"t": "journey", "d": "360 km", "rows": [["x km/h", "360 ÷ x h"], ["(x + 5) km/h", "360 ÷ (x + 5) h"]],
           "at": 0, "second_at": 1}, ("d", "rows")),
    Piece("stream", "Graphs and figures", "A boat with and against the stream",
          {"t": "stream", "down": "18 + x", "up": "18 − x", "at": 0, "up_at": 1}, ("down", "up")),
    Piece("glyph", "Graphs and figures", "Letters drawn as outlines",
          {"t": "glyph", "text": "Sa", "at": 0}),
    Piece("bezier", "Graphs and figures", "A quadratic curve from three points, drawn by its moving points",
          {"t": "bezier", "at": 0}),
    # ------------------------------------------------------------------ fixed worked examples (the engine's own numbers)
    Piece("throw", "Worked examples", "A ball thrown up: h = 20t − 5t², 15 m high at t = 1 and 3",
          {"t": "throw", "at": 0, "curve_at": 0, "level_at": 1, "roots_at": 2, "tags_at": 2},
          notes="The numbers are fixed by the engine."),
    Piece("profit", "Worked examples", "P = (x − 20)(100 − x): break-even roots, best price halfway",
          {"t": "profit", "at": 0, "curve_at": 0, "roots_at": 1, "best_at": 2}, notes="The numbers are fixed by the engine."),
    Piece("dish", "Worked examples", "A satellite dish: incoming rays reflect to the focus",
          {"t": "dish", "at": 0, "rays_at": 1}),
    Piece("bridge", "Worked examples", "A suspension bridge, its main cable a parabola",
          {"t": "bridge", "at": 0}),
    # ------------------------------------------------------------------ characters and illustrated scenes (characters.py)
    Piece("host", "Characters and scenes", "Riya, the host: she waves, points or cheers; her lips follow the narration",
          {"t": "host", "pose": "wave", "at": 0, "act_at": 0}, notes='"pose": wave, point or cheer.'),
    Piece("crew", "Characters and scenes", "People at work, a card each: [job, sub, who]",
          {"t": "crew", "items": [["Engineer", "bridges, circuits", "engineer"], ["Architect", "arches and domes", "architect"],
                                  ["Economist", "profit and pricing", "economist"], ["Programmer", "graphics, games", "programmer"]],
           "at": [0, 0, 0, 0]}, ("items",), per_item_at=True,
          notes="who: " + ", ".join(CAST) + "."),
    Piece("people", "Characters and scenes", "The people in a word problem, with what they stand for: [who, name, tag]",
          {"t": "people", "items": [["riya", "Riya", "x"], ["rohan", "Rohan", "x + 3"]], "at": [0, 1]}, ("items",),
          per_item_at=True, notes="who: " + ", ".join(CAST) + "; the tag is set as a formula."),
    Piece("board", "Characters and scenes", "Riya works a problem out on a chalkboard, one step a sentence",
          {"t": "board", "steps": [["x² − 5x + 6 = 0", "the equation"], ["(x − 2)(x − 3) = 0", "factorise"],
                                   ["x = 2  or  x = 3", "the roots"]], "at": [0, 1, 2], "box": [2]}, ("steps",),
          per_item_at=True, items_key="steps",
          notes='Each step is [math, note] (the note may be ""); six to a board, then it is wiped. "box": the steps to frame.'),
    Piece("park", "Characters and scenes", "Riya throws a ball up in a park; it is 15 m high twice",
          {"t": "park", "at": 0, "level_at": 1, "roots_at": 2, "tags_at": 3}, labels=("up", "down", "m")),
    Piece("rooftop", "Characters and scenes", "A house with a satellite dish; rays reflect to the focus",
          {"t": "rooftop", "at": 0, "rays_at": 1}, labels=("focus", "name")),
    Piece("bridge_scene", "Characters and scenes", "A suspension bridge with a car crossing it",
          {"t": "bridge_scene", "at": 0}, labels=("name",)),
    Piece("shop", "Characters and scenes", "Ramesh uncle's shop: the price and the profit",
          {"t": "shop", "at": 0, "tag_at": 1, "roots_at": 2, "best_at": 3}, labels=("sign", "zero", "best")),
    Piece("desk", "Characters and scenes", "Riya's laptop: a curve, then letters",
          {"t": "desk", "text": "Sa", "at": 0, "curve_at": 1, "glyph_at": 2}, labels=("pull", "start", "end")),
)

BY_KIND = {p.kind: p for p in PIECES}


def snippet(kind: str) -> dict:
    """A fresh copy of a piece's template (safe to modify)."""
    import copy
    return copy.deepcopy(BY_KIND[kind].snippet)
