"""Fonts, colours and the small text helpers every video uses (explainer.py, characters.py).

UI is the font for words; explainer.py sets it per script ("font"), so a Hindi script uses Nirmala UI,
which has Devanagari as well as Latin. Formulas stay in Cambria Math.
"""
from manim import *

UI = "Segoe UI"        # words: captions, labels, titles
MATH = "Cambria Math"  # formulas: proper minus, superscripts, √, ±
BG, INK, MUTED = "#0B1220", "#EEF2F8", "#8B97AE"
NIGHT = "#1B2540"      # text on the light illustrated scenes
COL = {"ink": INK, "muted": MUTED, "night": NIGHT, "blue": "#4D8BFF", "orange": "#FF7A3D", "green": "#34C77B",
       "amber": "#F5A524", "violet": "#9B87FF"}
config.background_color = BG


def c(name):
    return COL.get(name, name or INK)


def words(text, size=30, color="ink", bold=False):
    return Text(text, font=UI, font_size=size, color=c(color), weight=BOLD if bold else NORMAL)


def formula(text, size=48, color="ink"):
    return Text(text, font=MATH, font_size=size, color=c(color))


def chip(text, color, size=34):
    t = formula(text, size, color)
    box = RoundedRectangle(corner_radius=0.15, width=t.width + 0.6, height=t.height + 0.4,
                           fill_color=c(color), fill_opacity=0.16, stroke_color=c(color), stroke_width=2)
    return VGroup(box, t.move_to(box))


def fit(mob, w, h):
    s = min(1, w / max(mob.width, 1e-6), h / max(mob.height, 1e-6))
    if s < 1:
        mob.scale(s)
    return mob
