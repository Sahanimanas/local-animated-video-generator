"""A concept video drawn from its script: scripts/<name>.json says, segment by segment, what the narrator
says (`say`), the caption (`show`) and what appears on screen (`visual`), each piece at the sentence it
belongs to (`at`, 0 = the segment's first sentence). One engine for every concept, so a new video is a
new script, not new animation code.

    class QuadC1(Explainer):
        SCRIPT = "maths-4-c1.hinglish"

Every animation is timed to the narration in audio/<name>/ (tts.py): each segment plays its WAV and each
piece appears when the narrator reaches its sentence (estimated from the sentence lengths). Without
narration it renders a silent preview with estimated timings.

Visual pieces (all text on screen is Roman; formulas are set in Cambria Math):
  title   {text, sub}                     the opening card
  math    {text, size?, color?, box?}     a formula line, written
  text    {text, size?, color?, bold?}    a line of words
  chips   {items: [[text, color], ...]}   a row of tags, e.g. a = 2, b = -5
  steps   {items: [...], at: [...]}       numbered steps, each at its own sentence
  cards   {items: [[head, body, color], ...], at: [...]}   summary cards in a row
  graph   {a, b, c, xr, yr, roots?, roots_at?, color?, label?}   y = ax² + bx + c with its real roots
  rect    {w, h, area}                    a rectangle with its sides and area
  area    {cols, rows, cells}             an area model of a product of two brackets
  path    {inner: [w, h], outer: [w, h]}  a path of uniform width round a rectangle
  pole    {d, a, b}                       the pole on a circular park: diameter AB, P on the circle
  teams   {n}                             n teams, a line for each match
  journey {d, rows: [[speed, time], ...]} the same distance at two speeds
  stream  {down, up}                      a boat with and against the stream
  throw   {curve_at, level_at, roots_at, tags_at}   a ball thrown up: h = 20t − 5t², 15 m high at t = 1 and 3
  dish    {rays_at}                       a satellite dish: incoming rays reflect to the focus
  bridge  {}                              a suspension bridge, its main cable a parabola
  profit  {curve_at, roots_at, best_at}   P = (x − 20)(100 − x): break-even roots, best price halfway
  bezier  {}                              a quadratic curve from three points, drawn by its moving points
  glyph   {text}                          letters as outlines
  roadmap {items: [[tag, title, sub, color], ...], at: [...]}   stops joined by a line that grows stop by stop
A segment's layout is "stack" (pieces one under another), "split" (a graph, figure on the left, the rest on
the right) or "row" (illustrations side by side).

Illustrated scenes with characters (characters.py): host {pose: wave|point|cheer}, park, rooftop, bridge_scene,
shop, desk, crew {items: [[job, sub, who], ...]}, people {items: [[who, name, tag], ...]} and
board {steps: [[math, note], ...], at: [...], box: [i, ...]}: Riya working a problem out on a chalkboard, one
step a sentence, a note beside each (a full board is wiped for the next page; "box" frames the answers).
Their on-screen words take "labels" for other languages.

Pieces stay until the segment ends; "keep": true carries them into the next segment. Narration comes from
tts_kokoro.py (Kokoro: English, Hindi) or tts.py (Indic Parler-TTS); both write cues.json, the real start of
each sentence, which replaces the estimate, and the narrator's lips follow the loudness of the narration.
A script's "font" sets the font for words (Nirmala UI for Devanagari).
"""
import json
import math as m
from pathlib import Path

import numpy as np
import soundfile as sf
from manim import *

import look
from characters import Scenes
from look import *

HERE = Path(__file__).parent
MARK = HERE.parent.parent / "brand" / "skolar-bot-mark.png"

CHARS_PER_S = 13  # silent preview: about 13 characters of narration a second


class Explainer(Scenes, Scene):
    SCRIPT = ""

    def setup(self):
        self.script = json.loads((HERE / "scripts" / f"{self.SCRIPT}.json").read_text(encoding="utf-8"))
        self.audio = HERE / "audio" / self.SCRIPT
        dur = self.audio / "durations.json"
        self.durations = json.loads(dur.read_text(encoding="utf-8")) if dur.exists() else {}
        cues = self.audio / "cues.json"  # tts_kokoro.py: where each sentence really starts
        self.known_cues = json.loads(cues.read_text(encoding="utf-8")) if cues.exists() else {}
        look.UI = self.script.get("font", "Segoe UI")
        self.caption, self.clock, self.env, self.env_start = None, 0.0, None, 0.0

    def voice_level(self):
        """How loud the narration is right now, 0..1: the narrator's mouth follows it."""
        if self.env is None:
            return 0.0
        i = int((self.clock - self.env_start) * 30)
        return float(self.env[i]) if 0 <= i < len(self.env) else 0.0

    # ---------------------------------------------------------------- timing
    def begin(self, seg):
        sid = seg["id"]
        wav = self.audio / f"{sid}.wav"
        self.env = None
        if wav.exists():
            self.add_sound(str(wav))
            data, rate = sf.read(str(wav), dtype="float32")
            data = data if data.ndim == 1 else data.mean(axis=1)
            hop = rate // 30
            rms = np.sqrt([np.mean(data[i:i + hop] ** 2) for i in range(0, len(data) - hop, hop)])
            self.env = np.clip((rms / (np.percentile(rms, 95) + 1e-9) - 0.12) / 0.75, 0, 1)
            self.env_start = self.clock
        self.seg_len = self.durations.get(sid) or sum(len(s) for s in seg["say"]) / CHARS_PER_S + 0.3 * len(seg["say"])
        self.seg_start = self.renderer.time
        lens = [len(s) + 4 for s in seg["say"]]
        total, acc, self.cues = sum(lens), 0, []
        for n in lens:
            self.cues.append(acc / total)
            acc += n
        if len(self.known_cues.get(sid, [])) == len(seg["say"]):
            self.cues = self.known_cues[sid]
        self.set_caption(seg["show"])

    def at(self, k):
        """Wait until the narrator reaches sentence k of the current segment."""
        k = max(0, min(k, len(self.cues) - 1))
        target = self.seg_start + self.seg_len * self.cues[k]
        if target - self.renderer.time > 0.05:
            self.wait(target - self.renderer.time)

    def finish(self, tail=0.35):
        left = self.seg_start + self.seg_len + tail - self.renderer.time
        if left > 0.05:
            self.wait(left)

    def set_caption(self, text):
        lines, line = [], ""
        for w in text.split(" "):  # wrap at about 70 characters a line
            if line and len(line) + len(w) > 70:
                lines.append(line)
                line = w
            else:
                line = f"{line} {w}".strip()
        lines.append(line)
        body = VGroup(*[words(l, 23) for l in lines]).arrange(DOWN, buff=0.14)
        box = RoundedRectangle(corner_radius=0.18, width=body.width + 0.7, height=body.height + 0.36,
                               fill_color="#000000", fill_opacity=0.55, stroke_width=0)
        cap = VGroup(box, body).to_edge(DOWN, buff=0.28)
        anims = [FadeIn(cap, shift=UP * 0.1)]
        if self.caption:
            anims.append(FadeOut(self.caption))
        self.play(*anims, run_time=0.3)
        self.caption = cap

    # ---------------------------------------------------------------- pieces
    # Each builder returns (mobject, reveals): reveals are (part, sentence, how) in the order they appear.
    def build(self, v):
        kind, at = v["t"], v.get("at", 0)
        if kind == "title":
            title = words(v["text"], 60, bold=True)
            sub = words(v.get("sub", ""), 30, "blue")
            grp = VGroup(title, sub).arrange(DOWN, buff=0.35)
            if not v.get("glow", True):  # beside the host, who has her own spotlight
                return grp, [(title, at, "write"), (sub, v.get("sub_at", at + 1), "fade")]
            glow = Circle(radius=max(2.2, title.width / 2.4), stroke_width=0, fill_color=c("blue"), fill_opacity=0.10).move_to(grp)
            return VGroup(glow, grp), [(VGroup(glow, title), at, "write"), (sub, v.get("sub_at", at + 1), "fade")]
        if kind == "math":
            mob = formula(v["text"], v.get("size", 50), v.get("color", "ink"))
            if v.get("box"):
                frame = SurroundingRectangle(mob, color=c(v.get("color", "blue")), buff=0.25, corner_radius=0.18, stroke_width=3)
                return VGroup(mob, frame), [(mob, at, "write"), (frame, at, "create")]
            return mob, [(mob, at, "write")]
        if kind == "text":
            mob = words(v["text"], v.get("size", 32), v.get("color", "ink"), v.get("bold", False))
            return mob, [(mob, at, "fade")]
        if kind == "chips":
            row = VGroup(*[chip(t, col) for t, col in v["items"]]).arrange(RIGHT, buff=0.4)
            return row, [(row, at, "lagged")]
        if kind == "steps":
            rows = VGroup()
            for i, s in enumerate(v["items"]):
                num = VGroup(Circle(radius=0.27, fill_color=c("blue"), fill_opacity=1, stroke_width=0), words(str(i + 1), 24, "ink", True))
                num[1].move_to(num[0])
                rows.add(VGroup(num, words(s, 30)).arrange(RIGHT, buff=0.3))
            rows.arrange(DOWN, aligned_edge=LEFT, buff=0.3)
            ats = v.get("at") if isinstance(v.get("at"), list) else [at] * len(rows)
            return rows, [(r, ats[i], "fade") for i, r in enumerate(rows)]
        if kind == "cards":
            cards = VGroup()
            for head, body, col in v["items"]:
                inner = VGroup(formula(head, 40, col), words(body, 25)).arrange(DOWN, buff=0.28)
                card = RoundedRectangle(corner_radius=0.25, width=max(3.6, inner.width + 0.6), height=2.1,
                                        fill_color=c(col), fill_opacity=0.12, stroke_color=c(col), stroke_width=2.5)
                cards.add(VGroup(card, inner.move_to(card)))
            cards.arrange(RIGHT, buff=0.35)
            ats = v.get("at") if isinstance(v.get("at"), list) else [at + i for i in range(len(cards))]
            return cards, [(cd, ats[i], "rise") for i, cd in enumerate(cards)]
        if kind == "graph":
            return self.graph(v, at)
        if kind == "rect":
            box = Rectangle(width=5.2, height=2.6, fill_color=c("blue"), fill_opacity=0.14, stroke_color=INK, stroke_width=3)
            w = formula(v["w"], 34, "ink").next_to(box, DOWN, buff=0.2)
            h = formula(v["h"], 34, "ink").next_to(box, LEFT, buff=0.2)
            area = formula(v["area"], 40, "blue").move_to(box)
            return VGroup(box, w, h, area), [(box, at, "create"), (VGroup(w, h), at, "fade"), (area, v.get("area_at", at), "write")]
        if kind == "area":
            return self.area(v, at)
        if kind == "path":
            outer = Rectangle(width=6.0, height=3.6, fill_color=c("amber"), fill_opacity=0.18, stroke_color=c("amber"), stroke_width=2.5)
            inner = Rectangle(width=4.4, height=2.0, fill_color=c("green"), fill_opacity=0.20, stroke_color=c("green"), stroke_width=2.5)
            iw = formula(v["inner"][0], 28).next_to(inner.get_bottom(), UP, buff=0.15)
            ih = formula(v["inner"][1], 28).next_to(inner.get_left(), RIGHT, buff=0.15)
            ow = formula(v["outer"][0], 28, "amber").next_to(outer, DOWN, buff=0.15)
            oh = formula(v["outer"][1], 28, "amber").next_to(outer, LEFT, buff=0.15)
            xw = formula("x", 26, "amber").move_to((outer.get_top() + inner.get_top()) / 2)
            return VGroup(outer, inner, iw, ih, ow, oh, xw), [
                (VGroup(inner, iw, ih), at, "create"), (VGroup(outer, xw), v.get("outer_at", at), "create"), (VGroup(ow, oh), v.get("outer_at", at), "fade")]
        if kind == "pole":
            return self.pole(v, at)
        if kind == "teams":
            n, r = v.get("n", 5), 1.6
            pts = [r * np.array([m.cos(m.pi / 2 + 2 * m.pi * i / n), m.sin(m.pi / 2 + 2 * m.pi * i / n), 0]) for i in range(n)]
            lines = VGroup(*[Line(pts[i], pts[j], color=c("blue"), stroke_width=3) for i in range(n) for j in range(i + 1, n)])
            dots = VGroup(*[Dot(p, radius=0.16, color=c("amber")) for p in pts])
            lab = words(f"{n} teams, {len(lines)} matches", 28, "muted").next_to(lines, DOWN, buff=0.3)
            return VGroup(lines, dots, lab), [(dots, at, "fade"), (lines, at, "lines"), (lab, at, "fade")]
        if kind == "journey":
            road = Line(LEFT * 3, RIGHT * 3, color=MUTED, stroke_width=4)
            ends = VGroup(Dot(road.get_start(), color=INK), Dot(road.get_end(), color=INK))
            dist = formula(v["d"], 32).next_to(road, UP, buff=0.2)
            rows = VGroup()
            for (speed, time), col in zip(v["rows"], ("blue", "orange")):
                rows.add(VGroup(Arrow(LEFT * 3, RIGHT * 3, buff=0, color=c(col), stroke_width=5),
                                formula(f"{speed}  →  {time}", 30, col)).arrange(DOWN, buff=0.12))
            rows.arrange(DOWN, buff=0.35).next_to(road, DOWN, buff=0.4)
            return VGroup(road, ends, dist, rows), [(VGroup(road, ends, dist), at, "create"), (rows[0], at, "fade"), (rows[1], v.get("second_at", at), "fade")]
        if kind == "stream":
            water = Rectangle(width=6.4, height=1.5, fill_color=c("blue"), fill_opacity=0.18, stroke_width=0)
            flow = VGroup(*[Arrow(LEFT * 0.5, RIGHT * 0.5, buff=0, color=c("blue"), stroke_width=3, max_tip_length_to_length_ratio=0.3).move_to(water.get_center() + RIGHT * (i - 1.5) * 1.5) for i in range(4)])
            lab = words("stream: x km/h", 24, "blue").next_to(water, DOWN, buff=0.15)
            down = VGroup(Arrow(LEFT * 2, RIGHT * 2, buff=0, color=c("green"), stroke_width=5), formula(v["down"], 30, "green")).arrange(DOWN, buff=0.1)
            up = VGroup(Arrow(RIGHT * 2, LEFT * 2, buff=0, color=c("orange"), stroke_width=5), formula(v["up"], 30, "orange")).arrange(DOWN, buff=0.1)
            boats = VGroup(down, up).arrange(DOWN, buff=0.25).next_to(water, UP, buff=0.25)
            return VGroup(water, flow, lab, boats), [(VGroup(water, flow, lab), at, "fade"), (down, at, "fade"), (up, v.get("up_at", at), "fade")]
        if kind in ("throw", "dish", "bridge", "profit", "bezier", "glyph", "roadmap"):
            return getattr(self, kind)(v, at)
        if kind in ("host", "park", "rooftop", "bridge_scene", "shop", "desk", "crew", "board", "people"):
            return getattr(self, kind)(v, at)
        raise ValueError(f"unknown visual {kind}")

    # ---------------------------------------------------------------- illustrations (where quadratics are used)
    @staticmethod
    def plain_axes(xr, yr, w=6.0, h=4.2):
        """Axes without Manim's number labels (those need LaTeX); label them with ticks()."""
        return Axes(x_range=xr, y_range=yr, x_length=w, y_length=h, tips=False,
                    axis_config={"color": MUTED, "stroke_width": 2, "include_ticks": True, "tick_size": 0.05})

    @staticmethod
    def ticks(axes, xs, ys):
        return VGroup(*[formula(str(n), 22, "muted").next_to(axes.c2p(n, 0), DOWN, buff=0.12) for n in xs],
                      *[formula(str(n), 22, "muted").next_to(axes.c2p(0, n), LEFT, buff=0.12) for n in ys])

    def throw(self, v, at):
        """A ball thrown up at 20 m/s: its height h = 20t − 5t², and the two moments it is 15 m high."""
        axes = self.plain_axes([0, 4.4, 1], [0, 24, 5])
        f = lambda t: 20 * t - 5 * t * t
        marks = VGroup(self.ticks(axes, (1, 2, 3, 4), (5, 10, 15, 20)),
                       words("t (s)", 22, "muted").next_to(axes.x_axis.get_end(), RIGHT, buff=0.12),
                       words("h (m)", 22, "muted").next_to(axes.y_axis.get_end(), UP, buff=0.12))
        curve = axes.plot(f, x_range=[0, 4], color=c("blue"), stroke_width=5)
        ball = Dot(axes.c2p(0, 0), radius=0.14, color=c("amber"))
        ball.track = lambda a: axes.c2p(4 * a, f(4 * a))
        level = DashedLine(axes.c2p(0, 15), axes.c2p(4.3, 15), color=c("orange"), stroke_width=2.5)
        dots = VGroup(*[Dot(axes.c2p(t, 15), radius=0.11, color=c("orange")) for t in (1, 3)])
        drops = VGroup(*[DashedLine(axes.c2p(t, 15), axes.c2p(t, 0), color=c("orange"), stroke_width=2, stroke_opacity=0.6) for t in (1, 3)])
        # clear of the curve: "going up" under the dashed line (the curve is above it there), "coming down" above it
        tags = VGroup(words("going up", 22, "green").next_to(dots[0], DR, buff=0.1),
                      words("coming down", 22, "green").next_to(dots[1], RIGHT, buff=0.15).shift(UP * 0.28))
        return VGroup(axes, marks, curve, ball, level, drops, dots, tags), [
            (VGroup(axes, marks), at, "create"), (VGroup(curve, ball), v.get("curve_at", at), "trace"),
            (level, v.get("level_at", at), "create"), (dots, v.get("roots_at", at), "dots"),
            (drops, v.get("roots_at", at), "create"), (tags, v.get("tags_at", at), "fade")]

    def dish(self, v, at):
        """A satellite dish, y = x²/4: rays coming straight in all reflect to the focus (0, 1)."""
        f = 1.0
        bowl = VMobject(color=INK, stroke_width=6).set_points_smoothly([np.array([x, x * x / (4 * f), 0]) for x in np.linspace(-2.2, 2.2, 60)])
        focus = np.array([0, f, 0])
        arm = Line(ORIGIN, focus, color=MUTED, stroke_width=3)
        recv = Square(0.26, fill_color=c("amber"), fill_opacity=1, stroke_width=0).move_to(focus)
        rays = VGroup()
        for x in (-1.9, -1.2, -0.55, 0.55, 1.2, 1.9):
            hit = np.array([x, x * x / (4 * f), 0])
            rays.add(VGroup(Line(np.array([x, 2.9, 0]), hit, color=c("blue"), stroke_width=2.5),
                            Line(hit, focus, color=c("blue"), stroke_width=2.5)))
        flab = words("focus", 22, "amber").next_to(recv, UP, buff=0.1)
        lab = words("Satellite dish", 24, "muted").next_to(bowl, DOWN, buff=0.35)
        return VGroup(rays, bowl, arm, recv, flab, lab), [
            (VGroup(bowl, arm, recv), at, "create"), (lab, at, "fade"), (rays, v.get("rays_at", at), "rays"), (flab, v.get("rays_at", at), "fade")]

    def bridge(self, v, at):
        """A suspension bridge: the main cable between the towers is a parabola, the hangers hold the road."""
        W, H, low, end = 2.7, 2.3, 0.35, 3.7
        k = (H - low) / W ** 2
        water = Rectangle(width=2 * end + 0.2, height=0.7, fill_color=c("blue"), fill_opacity=0.15, stroke_width=0).move_to(DOWN * 0.55)
        deck = Line(LEFT * end, RIGHT * end, color=INK, stroke_width=6)
        towers = VGroup(*[Line(np.array([s * W, -0.9, 0]), np.array([s * W, H + 0.15, 0]), color=MUTED, stroke_width=9) for s in (-1, 1)])
        cable = FunctionGraph(lambda x: k * x * x + low, x_range=[-W, W], color=c("orange"), stroke_width=5)
        stays = VGroup(*[Line(np.array([s * W, H, 0]), np.array([s * end, 0, 0]), color=c("orange"), stroke_width=4) for s in (-1, 1)])
        hangers = VGroup(*[Line(np.array([x, 0, 0]), np.array([x, k * x * x + low, 0]), color=c("orange"), stroke_width=1.8, stroke_opacity=0.8)
                           for x in np.arange(-2.4, 2.41, 0.3)])
        lab = words("Suspension bridge", 24, "muted").next_to(water, DOWN, buff=0.3)
        return VGroup(water, hangers, deck, towers, cable, stays, lab), [
            (VGroup(water, deck, towers), at, "create"), (VGroup(cable, stays), at, "create"), (hangers, at, "lines"), (lab, at, "fade")]

    def profit(self, v, at):
        """A shop's profit P = (x − 20)(100 − x) at a price of ₹x: break-even at the roots, best halfway."""
        axes = self.plain_axes([0, 120, 20], [-800, 2000, 400])
        f = lambda x: (x - 20) * (100 - x)
        marks = VGroup(self.ticks(axes, (40, 60, 80), (400, 800, 1200, 1600)),
                       words("price x (₹)", 22, "muted").next_to(axes.x_axis.get_end(), DOWN, buff=0.15),
                       words("profit (₹ a day)", 22, "muted").next_to(axes.y_axis.get_end(), UP, buff=0.12))
        curve = axes.plot(f, x_range=[12, 108], color=c("blue"), stroke_width=5)
        roots = VGroup(*[Dot(axes.c2p(x, 0), radius=0.11, color=c("amber")) for x in (20, 100)])
        rlabs = VGroup(words("₹20", 22, "amber").next_to(roots[0], UL, buff=0.06), words("₹100", 22, "amber").next_to(roots[1], UR, buff=0.06))
        top = Dot(axes.c2p(60, 1600), radius=0.12, color=c("orange"))
        drop = DashedLine(axes.c2p(60, 1600), axes.c2p(60, 0), color=c("orange"), stroke_width=2.5)
        tlab = words("best: ₹60 → ₹1600", 24, "orange").next_to(top, UP, buff=0.12)
        return VGroup(axes, marks, curve, roots, rlabs, drop, top, tlab), [
            (VGroup(axes, marks), at, "create"), (curve, v.get("curve_at", at), "create"),
            (roots, v.get("roots_at", at), "dots"), (rlabs, v.get("roots_at", at), "fade"),
            (VGroup(drop, top), v.get("best_at", at), "create"), (tlab, v.get("best_at", at), "fade")]

    def bezier(self, v, at):
        """A quadratic Bézier curve drawn the way a font renderer does: two moving points and the line between them."""
        P0, P1, P2 = np.array([-2.2, -1.3, 0]), np.array([-0.5, 2.2, 0]), np.array([2.2, -0.9, 0])
        B = lambda t: (1 - t) ** 2 * P0 + 2 * t * (1 - t) * P1 + t * t * P2
        poly = VGroup(DashedLine(P0, P1, color=MUTED, stroke_width=2), DashedLine(P1, P2, color=MUTED, stroke_width=2))
        pts = VGroup(*[Dot(p, radius=0.11, color=col) for p, col in ((P0, INK), (P1, c("violet")), (P2, INK))])
        labs = VGroup(words("start", 22, "muted").next_to(P0, DOWN, buff=0.15), words("pulls the curve", 22, "violet").next_to(P1, UP, buff=0.15),
                      words("end", 22, "muted").next_to(P2, DOWN, buff=0.15))
        curve = ParametricFunction(B, t_range=[0, 1], color=c("blue"), stroke_width=6)
        q0, q1, pen = Dot(P0, radius=0.07, color=c("green")), Dot(P1, radius=0.07, color=c("green")), Dot(P0, radius=0.12, color=c("amber"))
        mech = VGroup(Line(P0, P1, color=c("green"), stroke_width=2.5), q0, q1, pen)

        def move(mob, a):
            a = max(a, 1e-3)
            s, e = P0 + a * (P1 - P0), P1 + a * (P2 - P1)
            mob[0].put_start_and_end_on(s, e)
            mob[1].move_to(s)
            mob[2].move_to(e)
            mob[3].move_to(B(a))
        mech.move = move
        lab = words("3 points make a quadratic curve", 24, "muted").next_to(VGroup(poly, labs), DOWN, buff=0.3)
        return VGroup(poly, pts, labs, curve, mech, lab), [
            (VGroup(poly, pts), at, "create"), (VGroup(labs, lab), at, "fade"), (VGroup(curve, mech), at, "bezier")]

    def glyph(self, v, at):
        """Letters as outlines: a font stores the curves, the screen fills them in."""
        letters = Text(v.get("text", "Sa"), font=UI, font_size=230, weight=BOLD).set_fill(c("blue"), opacity=0.18).set_stroke(c("blue"), 3)
        lab = words("Letters are outlines made of curves", 24, "muted").next_to(letters, DOWN, buff=0.35)
        return VGroup(letters, lab), [(letters, at, "write"), (lab, at, "fade")]

    def roadmap(self, v, at):
        """Where the chapter leads: a dot per stop, joined by a line, each with when, what and how."""
        rows = VGroup()
        for tag, title, sub, col in v["items"]:
            dot = Circle(radius=0.2, fill_color=c(col), fill_opacity=1, stroke_width=0)
            head = VGroup(words(tag, 22, col, True), words(title, 30, "ink", True)).arrange(RIGHT, buff=0.3)
            rows.add(VGroup(dot, VGroup(head, words(sub, 24, "muted")).arrange(DOWN, aligned_edge=LEFT, buff=0.1)).arrange(RIGHT, buff=0.35))
        rows.arrange(DOWN, aligned_edge=LEFT, buff=0.32)
        # the line grows one stop at a time, reaching each stop as it is named
        spine = VGroup(*[Line(rows[i][0].get_center(), rows[i + 1][0].get_center(), color=MUTED, stroke_width=3) for i in range(len(rows) - 1)])
        ats = v.get("at") if isinstance(v.get("at"), list) else [at + i for i in range(len(rows))]
        reveals = [(rows[0], ats[0], "fade")]
        for i in range(1, len(rows)):
            reveals += [(spine[i - 1], ats[i], "create"), (rows[i], ats[i], "fade")]
        return VGroup(spine, rows), reveals

    def graph(self, v, at):
        xr, yr = v.get("xr", [-3, 4]), v.get("yr", [-3, 5])
        axes = self.plain_axes([xr[0], xr[1], 1], [yr[0], yr[1], 1])  # numbers set as Text: Manim's own need LaTeX
        axes = VGroup(axes, self.ticks(axes, [n for n in range(int(xr[0]) + 1, int(xr[1])) if n != 0], []))
        axes.c2p, axes.plot = axes[0].c2p, axes[0].plot
        a, b, cc = v["a"], v["b"], v["c"]
        f = lambda x: a * x * x + b * x + cc
        # draw only where the curve is inside the y range
        xs = np.linspace(xr[0], xr[1], 400)
        inside = [x for x in xs if yr[0] <= f(x) <= yr[1]]
        curve = axes.plot(f, x_range=[min(inside), max(inside)], color=c(v.get("color", "blue")), stroke_width=5)
        parts = [(axes, at, "create"), (curve, v.get("curve_at", at), "create")]
        grp = VGroup(axes, curve)
        if v.get("label"):
            lab = formula(v["label"], 28, v.get("color", "blue")).next_to(axes, UP, buff=0.1)
            grp.add(lab)
            parts.append((lab, v.get("curve_at", at), "fade"))
        D = b * b - 4 * a * cc
        if v.get("roots", True) and D >= -1e-9:
            rs = sorted({round((-b - m.sqrt(max(D, 0))) / (2 * a), 6), round((-b + m.sqrt(max(D, 0))) / (2 * a), 6)})
            dots = VGroup(*[Dot(axes.c2p(r, 0), radius=0.11, color=c("amber")) for r in rs])
            grp.add(dots)
            parts.append((dots, v.get("roots_at", at), "dots"))
        return grp, parts

    def area(self, v, at):
        cols, rows, cells = v["cols"], v["rows"], v["cells"]
        widths, heights = [2.6, 1.3][: len(cols)], [2.6, 1.3][: len(rows)]
        grid, labels = VGroup(), VGroup()
        tints = [["blue", "orange"], ["orange", "ink"]]
        y = 0
        for i, h in enumerate(heights):
            x = 0
            for j, w in enumerate(widths):
                r = Rectangle(width=w, height=h, stroke_color=INK, stroke_width=2.5,
                              fill_color=c(tints[i][j]), fill_opacity=0.16 if tints[i][j] != "ink" else 0.05)
                r.move_to(np.array([x + w / 2, -(y + h / 2), 0]))
                grid.add(VGroup(r, formula(cells[i][j], 34, tints[i][j] if tints[i][j] != "ink" else "ink").move_to(r)))
                x += w
            y += h
        x = 0
        for j, w in enumerate(widths):
            labels.add(formula(cols[j], 30, "muted").move_to(np.array([x + w / 2, 0.3, 0])))
            x += w
        y = 0
        for i, h in enumerate(heights):
            labels.add(formula(rows[i], 30, "muted").move_to(np.array([-0.35, -(y + h / 2), 0])))
            y += h
        grp = VGroup(grid, labels)
        return grp, [(labels, at, "fade"), (grid, v.get("cells_at", at), "lagged")]

    def pole(self, v, at):
        r = 1.8
        circ = Circle(radius=r, color=MUTED, stroke_width=3)
        A, B = np.array([-r, 0, 0]), np.array([r, 0, 0])
        ang = m.radians(118)
        P = np.array([r * m.cos(ang), r * m.sin(ang), 0])
        diam = Line(A, B, color=INK, stroke_width=3)
        pa, pb = Line(P, A, color=c("orange"), stroke_width=4), Line(P, B, color=c("blue"), stroke_width=4)
        dots = VGroup(*[Dot(p, color=INK, radius=0.08) for p in (A, B, P)])
        la = words("A", 26).next_to(A, LEFT, buff=0.12)
        lb = words("B", 26).next_to(B, RIGHT, buff=0.12)
        lp = words("P (pole)", 24, "amber").next_to(P, UP, buff=0.12)
        ld = formula(v.get("d", "13 m"), 28).next_to(diam, DOWN, buff=0.12)
        lpa = formula(v.get("a", "x + 7"), 28, "orange").move_to((P + A) / 2 + np.array([-0.55, 0.05, 0]))
        lpb = formula(v.get("b", "x"), 28, "blue").move_to((P + B) / 2 + np.array([0.35, 0.3, 0]))
        u1, u2 = (A - P) / np.linalg.norm(A - P), (B - P) / np.linalg.norm(B - P)
        sq = VMobject(color=INK, stroke_width=2).set_points_as_corners([P + u1 * 0.25, P + (u1 + u2) * 0.25, P + u2 * 0.25])
        grp = VGroup(circ, diam, pa, pb, dots, la, lb, lp, ld, lpa, lpb, sq)
        return grp, [(VGroup(circ, diam, la, lb, ld), at, "create"), (VGroup(pa, pb, dots, lp, lpa, lpb), v.get("p_at", at), "create"),
                     (sq, v.get("right_at", at), "create")]

    def reveal(self, part, how):
        if callable(how):  # a scene's own animation (characters.py)
            how()
        elif how == "write":
            self.play(Write(part), run_time=min(2.0, 0.6 + 0.06 * len(part)))
        elif how == "create":
            self.play(Create(part), run_time=1.0)
        elif how == "lagged":
            self.play(LaggedStart(*[FadeIn(p, shift=UP * 0.2) for p in part], lag_ratio=0.3), run_time=1.0)
        elif how == "rise":
            self.play(FadeIn(part, shift=UP * 0.3), run_time=0.6)
        elif how == "dots":
            self.play(LaggedStart(*[GrowFromCenter(d) for d in part], lag_ratio=0.3), run_time=0.6)
            self.play(*[Flash(d, color=c("amber"), flash_radius=0.3) for d in part], run_time=0.5)
        elif how == "lines":
            self.play(LaggedStart(*[Create(l) for l in part], lag_ratio=0.15), run_time=1.6)
        elif how == "trace":  # (curve, ball): the ball rides the curve as it is drawn
            curve, ball = part
            self.play(Create(curve, rate_func=linear), UpdateFromAlphaFunc(ball, lambda mob, a: mob.move_to(ball.track(a))), run_time=2.6)
        elif how == "rays":  # each ray comes in, then bounces to the focus
            self.play(LaggedStart(*[Succession(Create(r[0], run_time=0.5), Create(r[1], run_time=0.4)) for r in part], lag_ratio=0.25), run_time=2.4)
        elif how == "bezier":  # (curve, mechanism): the pen draws the curve; the helper lines go when it is done
            curve, mech = part
            mech.move(mech, 0)
            self.play(Create(curve, rate_func=linear), UpdateFromAlphaFunc(mech, mech.move), run_time=3.2)
            self.play(FadeOut(mech), run_time=0.4)
        else:
            self.play(FadeIn(part, shift=UP * 0.15), run_time=0.6)

    # ---------------------------------------------------------------- the video
    def construct(self):
        s = self.script
        header = words(s.get("header", ""), 20, "muted").to_corner(UL, buff=0.4)
        brand = Group()
        if MARK.exists():
            brand = Group(ImageMobject(str(MARK)).scale_to_fit_height(0.55), words("Skolar AI Tutor", 20, "muted")).arrange(RIGHT, buff=0.15).to_corner(UR, buff=0.35)
        # the scene clock: blinking and the narrator's lips read it, frame by frame
        ticker = Mobject()
        ticker.add_updater(lambda mob, dt: setattr(self, "clock", self.clock + dt))
        self.add(ticker, header, brand)
        kept = VGroup()
        for seg in s["segments"]:
            self.begin(seg)
            built = [self.build(v) for v in seg.get("visual", [])]
            mobs = VGroup(*[b[0] for b in built])
            if seg.get("layout") == "split" and len(built) > 1:
                left = fit(built[0][0], 6.2, 4.9).move_to(LEFT * 3.25 + UP * 0.35)
                right = VGroup(*[b[0] for b in built[1:]]).arrange(DOWN, buff=0.4)
                fit(right, 5.8, 4.9).move_to(RIGHT * 3.4 + UP * 0.35)
            elif seg.get("layout") == "row" and len(built) > 1:  # illustrations side by side
                mobs.arrange(RIGHT, buff=0.9)
                fit(mobs, 12.4, 5.0).move_to(UP * 0.3)
            elif len(mobs):
                mobs.arrange(DOWN, buff=0.38)
                top = 2.95 if not len(kept) else kept.get_bottom()[1] - 0.35
                fit(mobs, 12.4, top + 2.35)
                mobs.move_to(UP * ((top - 2.35) / 2))
            reveals = sorted([r for b in built for r in b[1]], key=lambda r: r[1])
            for part, k, how in reveals:
                self.at(k)
                self.reveal(part, how)
            self.finish(tail=seg.get("tail", 0.35))
            if seg.get("keep"):
                kept.add(*mobs)
            else:
                gone = VGroup(*mobs, *kept)
                if len(gone):
                    self.play(FadeOut(gone), run_time=0.4)
                kept = VGroup()
        self.play(FadeOut(Group(*[mob for mob in self.mobjects if mob is not ticker])), run_time=0.8)
