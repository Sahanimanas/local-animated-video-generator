"""Illustrated characters and scenes for the explainer videos: flat, friendly people who blink, gesture and
(the narrator) move their lips with the narration, acting out the idea on a small illustrated stage.

  Person   a posable figure: skin, hair style, clothes, hat, glasses, a prop; arms posed by two angles each
  Stage    a rounded scene card: sky (or a wall), ground (or a floor), and anything drawn on it
  Scenes   the scene pieces explainer.py can use in a script: host, park, rooftop, bridge_scene, shop, desk, crew

Everything is drawn in its own coordinates (a Person stands with its feet at (0, 0) and is about 3.3 tall;
a Stage is centred on (0, 0)) and keeps two invisible anchor dots, so a part can be redrawn, or a ball
flown, in those coordinates after the layout has scaled and moved the whole thing.
"""
import math as m

import numpy as np
from manim import *

import look
from look import c, formula, words

P = lambda x, y: np.array([x, y, 0.0])
DARK = "#1B1B25"


def shade(col, k):
    return interpolate_color(ManimColor(col), ManimColor("#000000"), k)


def solid(mob, col, opacity=1.0):
    return mob.set_fill(col, opacity).set_stroke(width=0)


def limb(p, q, thick, col):
    """A rounded bar from p to q: an arm, a leg."""
    d = q - p
    bar = RoundedRectangle(corner_radius=thick * 0.49, width=float(np.linalg.norm(d)) + thick, height=thick)
    return solid(bar.rotate(m.atan2(d[1], d[0])).move_to((p + q) / 2), col)


class Rig(VGroup):
    """A group that knows where its own (0, 0) and (0, 1) went, so it can draw in its own coordinates later."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.o_dot = Dot(ORIGIN, radius=0.001, fill_opacity=0, stroke_opacity=0)
        self.u_dot = Dot(UP, radius=0.001, fill_opacity=0, stroke_opacity=0)
        self.add(self.o_dot, self.u_dot)

    def unit(self):
        return self.u_dot.get_center()[1] - self.o_dot.get_center()[1]

    def w(self, p):
        """Own coordinates to the screen."""
        return self.o_dot.get_center() + self.unit() * np.asarray(p, dtype=float)

    def put(self, mob):
        """A shape drawn in own coordinates, moved to where the rig is now."""
        return mob.scale(self.unit(), about_point=ORIGIN).shift(self.o_dot.get_center())


# ==================================================================== people
class Person(Rig):
    """A standing figure, feet at (0, 0). Arms: (a, e) per side, a = how far the upper arm swings out and up
    from hanging (0 down, 90 sideways, 180 straight up; negative crosses the body), e = how far the forearm
    turns on from there, the same way (towards the head when the arm is up); negative turns it back, across the body. The figure blinks; with `voice` (a function giving 0..1) its mouth follows it."""

    def __init__(self, skin="#C98B62", hair="#1A1414", hair_style="short", top="#2F6FE0", bottom="#2B3E72",
                 shoes="#2A2A35", outfit="plain", hat=None, glasses=False, mustache=False, prop=None,
                 l=(8, 12), r=(8, 12), seed=0):
        super().__init__()
        self.skin, self.sleeve, self.seed = skin, top, seed
        self.angles = {"l": tuple(l), "r": tuple(r)}
        self.open, self.voice, self.clock = 0.0, None, None

        back = VGroup()
        if hair_style == "long":
            back.add(solid(RoundedRectangle(corner_radius=0.3, width=0.94, height=1.05).move_to(P(0, 2.55)), hair))
        if hair_style == "ponytail":
            back.add(solid(Ellipse(width=0.3, height=0.72).rotate(-0.5).move_to(P(0.5, 2.62)), hair))
        if outfit == "hoodie":
            back.add(solid(RoundedRectangle(corner_radius=0.22, width=1.02, height=0.55).move_to(P(0, 2.33)), shade(top, 0.18)))

        legs = VGroup()
        for s in (-1, 1):
            legs.add(limb(P(s * 0.17, 1.25), P(s * 0.19, 0.16), 0.28, bottom))
            legs.add(solid(Ellipse(width=0.42, height=0.17).move_to(P(s * 0.25, 0.09)), shoes))
        th = 1.62 if outfit == "kurta" else 1.2
        torso = solid(RoundedRectangle(corner_radius=0.24, width=0.94, height=th).move_to(P(0, 2.34 - th / 2)), top)
        detail = VGroup()
        if outfit == "suit":
            detail.add(solid(Polygon(P(-0.2, 2.34), P(0.2, 2.34), P(0, 1.9)), "#F4F6FB"),
                       solid(Polygon(P(-0.05, 2.3), P(0.05, 2.3), P(0.07, 1.95), P(0, 1.84), P(-0.07, 1.95)), "#D7263D"))
        if outfit == "vest":
            detail.add(*[solid(Rectangle(width=0.11, height=1.12).move_to(P(s * 0.24, 1.74)), "#FF9F1C") for s in (-1, 1)],
                       solid(Rectangle(width=0.94, height=0.07).move_to(P(0, 1.5)), "#E8F0FF"))
        if outfit == "hoodie":
            detail.add(solid(RoundedRectangle(corner_radius=0.08, width=0.56, height=0.26).move_to(P(0, 1.45)), shade(top, 0.15)),
                       *[solid(Rectangle(width=0.035, height=0.26).move_to(P(s * 0.08, 2.17)), "#E9E6FF") for s in (-1, 1)])
        if outfit == "kurta":
            detail.add(solid(Rectangle(width=0.05, height=0.44).move_to(P(0, 2.1)), shade(top, 0.22)))
        if outfit == "plain":
            detail.add(solid(Polygon(P(-0.17, 2.34), P(0.17, 2.34), P(0, 2.17)), shade(top, 0.25)))  # neckline

        neck = solid(Rectangle(width=0.22, height=0.24).move_to(P(0, 2.38)), skin)
        ears = VGroup(*[solid(Circle(radius=0.075).move_to(P(s * 0.355, 2.76)), skin) for s in (-1, 1)])
        head = self.head = solid(Circle(radius=0.36).move_to(P(0, 2.78)), skin)
        nose = solid(Ellipse(width=0.07, height=0.05).move_to(P(0, 2.73)), shade(skin, 0.14))
        cheeks = VGroup(*[solid(Circle(radius=0.06).move_to(P(s * 0.2, 2.69)), "#FF8A8A", 0.35) for s in (-1, 1)])

        cap = lambda cy, r, a0, a1: solid(AnnularSector(inner_radius=0, outer_radius=r, angle=a1 * DEGREES, start_angle=a0 * DEGREES).shift(P(0, cy)), hair)
        hairm = VGroup()
        if hair_style in ("short", "ponytail", "long", "bun"):
            spread = {"short": (-12, 204), "ponytail": (-18, 216), "long": (-28, 236), "bun": (-12, 204)}[hair_style]
            hairm.add(cap(2.9, 0.4, *spread))
        if hair_style == "short":
            hairm.add(solid(Ellipse(width=0.34, height=0.15).rotate(0.3).move_to(P(-0.06, 3.26)), hair))
        if hair_style == "ponytail":
            hairm.add(solid(Circle(radius=0.065).move_to(P(0.36, 2.9)), top))
        if hair_style == "bun":
            hairm.add(solid(Circle(radius=0.17).move_to(P(0, 3.32)), hair))
        if hair_style == "bald":
            hairm.add(*[solid(Ellipse(width=0.14, height=0.3).move_to(P(s * 0.36, 2.84)), hair) for s in (-1, 1)])

        extras = VGroup()
        if mustache:
            extras.add(*[solid(Ellipse(width=0.19, height=0.075).rotate(-s * 0.25).move_to(P(s * 0.08, 2.7)), hair) for s in (-1, 1)])
        if glasses:
            extras.add(*[solid(Annulus(inner_radius=0.065, outer_radius=0.092).move_to(P(s * 0.125, 2.8)), DARK) for s in (-1, 1)],
                       solid(Rectangle(width=0.08, height=0.02).move_to(P(0, 2.81)), DARK))
        if hat == "hardhat":
            extras.add(solid(AnnularSector(inner_radius=0, outer_radius=0.43, angle=PI, start_angle=0).shift(P(0, 2.98)), "#F5B800"),
                       solid(RoundedRectangle(corner_radius=0.04, width=1.02, height=0.1).move_to(P(0, 2.99)), "#D99A00"),
                       solid(RoundedRectangle(corner_radius=0.05, width=0.12, height=0.34).move_to(P(0, 3.2)), "#FFD24D"))

        props = VGroup()
        if prop == "laptop":
            props.add(solid(RoundedRectangle(corner_radius=0.05, width=0.95, height=0.64).move_to(P(0, 1.81)), "#2A3550"),
                      solid(Rectangle(width=0.82, height=0.5).move_to(P(0, 1.82)), "#5B8CFF", 0.55),
                      solid(RoundedRectangle(corner_radius=0.03, width=1.05, height=0.07).move_to(P(0, 1.46)), "#B8C2D6"))
        if prop == "chart":
            board = solid(RoundedRectangle(corner_radius=0.05, width=0.8, height=0.62).move_to(P(0, 1.8)), "#FFFFFF")
            bars = VGroup(*[solid(Rectangle(width=0.13, height=hh).move_to(P(x, 1.56 + hh / 2)), col)
                            for x, hh, col in ((-0.22, 0.16, "#4D8BFF"), (0, 0.3, "#F26522"), (0.22, 0.42, "#34C77B"))])
            props.add(board, bars)
        if prop == "blueprint":
            props.add(solid(RoundedRectangle(corner_radius=0.07, width=0.16, height=0.95).rotate(-0.45).move_to(P(-0.44, 1.38)), "#7EC8E3"),
                      solid(Ellipse(width=0.16, height=0.09).rotate(-0.45).move_to(P(-0.24, 1.8)), "#BFE6F5"))

        self.eyes, self.mouth = self.eyes_shape(1.0), self.mouth_shape()
        self.arm_l, self.arm_r = self.arm_shape("l"), self.arm_shape("r")
        self.add(back, legs, torso, detail, neck, ears, head, nose, cheeks, hairm, self.eyes, self.mouth, extras, props, self.arm_l, self.arm_r)
        self.add_updater(lambda mob, dt: mob.tick())

    def __deepcopy__(self, memo):
        # clock and voice reach into the Scene, which cannot be copied: share them instead
        links = self.clock, self.voice
        self.clock = self.voice = None
        try:
            twin = super().__deepcopy__(memo)
        finally:
            self.clock, self.voice = links
        twin.clock, twin.voice = links
        return twin

    # ---------------------------------------------------------------- the parts that move (own coordinates)
    def eyes_shape(self, k):
        return VGroup(*[solid(Ellipse(width=0.085, height=max(0.012, 0.11 * k)).move_to(P(s * 0.125, 2.8)), DARK) for s in (-1, 1)])

    def mouth_shape(self):
        h = 0.035 + 0.11 * self.open
        mo = AnnularSector(inner_radius=0, outer_radius=0.095, angle=PI, start_angle=PI).stretch_to_fit_height(h)
        return solid(mo.move_to(P(0, 2.655 - h / 2)), "#6B1F2A")

    def joints(self, side, a=None, e=None):
        s = 1 if side == "r" else -1
        a0, e0 = self.angles[side]
        a, e = (a0 if a is None else a), (e0 if e is None else e)
        sh = P(s * 0.4, 2.17)
        d1 = rotate_vector(DOWN, s * a * DEGREES)
        el = sh + 0.55 * d1
        hand = el + 0.5 * rotate_vector(d1, s * e * DEGREES)
        return sh, el, hand

    def arm_shape(self, side):
        sh, el, hand = self.joints(side)
        return VGroup(limb(sh, el, 0.23, self.sleeve), limb(el, hand, 0.18, self.skin), solid(Circle(radius=0.11).move_to(hand), self.skin))

    def hand(self, side="r", a=None, e=None):
        """Where the hand is on screen (or would be, in pose (a, e))."""
        return self.w(self.joints(side, a, e)[2])

    def tick(self):
        t = self.clock() if self.clock else 0.0
        blink = ((t + self.seed * 1.37) % 3.9) < 0.13
        target = self.voice() if self.voice else 0.0
        self.open += (target - self.open) * 0.55
        # at the head's opacity: a fade's starting copy runs this too, and must stay see-through
        alpha = self.head.get_fill_opacity()
        self.eyes.become(self.put(self.eyes_shape(0.12 if blink else 1.0)).set_opacity(alpha))
        self.mouth.become(self.put(self.mouth_shape()).set_opacity(alpha))
        self.arm_l.become(self.put(self.arm_shape("l")).set_opacity(alpha))
        self.arm_r.become(self.put(self.arm_shape("r")).set_opacity(alpha))


def pose(person, run_time=0.5, **targets):
    """Animate a person's arms to new angles: pose(riya, r=(150, 20))."""
    state = {}

    def step(mob, a):
        start = state.setdefault("from", dict(mob.angles))
        for side, (ta, te) in targets.items():
            fa, fe = start[side]
            mob.angles[side] = (fa + (ta - fa) * a, fe + (te - fe) * a)
        mob.tick()
    return UpdateFromAlphaFunc(person, step, run_time=run_time, rate_func=smooth)


def wave(person, times=2):
    return Succession(pose(person, 0.35, r=(150, 15)), *[pose(person, 0.28, r=(150, 55 if i % 2 == 0 else 10)) for i in range(2 * times)])


CAST = {  # the people in the videos
    "riya": dict(skin="#C98B62", hair="#191314", hair_style="ponytail", top="#F26522", bottom="#28407A", shoes="#F4F4F4", seed=1),
    "ramesh": dict(skin="#A86F4C", hair="#9AA0A8", hair_style="bald", top="#F3E6C8", bottom="#6B5B45", outfit="kurta", mustache=True, glasses=True, seed=2),
    "engineer": dict(skin="#D9A47A", hair="#1A1414", hair_style="short", top="#2F6FE0", bottom="#3A3F4F", outfit="vest", hat="hardhat", seed=3),
    "architect": dict(skin="#E0B48C", hair="#3B2416", hair_style="bun", top="#1FA187", bottom="#2E3446", glasses=True, prop="blueprint", l=(25, -60), seed=4),
    "economist": dict(skin="#B98058", hair="#141012", hair_style="short", top="#25366B", bottom="#25366B", outfit="suit", prop="chart", l=(15, -80), r=(15, -80), seed=5),
    "programmer": dict(skin="#C68E68", hair="#120E10", hair_style="long", top="#7C5CFF", bottom="#2B2F45", outfit="hoodie", prop="laptop", l=(15, -80), r=(15, -80), seed=6),
    "rohan": dict(skin="#C08A62", hair="#141012", hair_style="short", top="#2F6FE0", bottom="#3B3F52", seed=7),
    "mother": dict(skin="#B9825B", hair="#1C1416", hair_style="bun", top="#D6336C", bottom="#D6336C", outfit="kurta", seed=8),
    "aman": dict(skin="#D4A07A", hair="#2A1B14", hair_style="short", top="#1FA187", bottom="#30364A", glasses=True, seed=9),
}


# ==================================================================== stages
class Stage(Rig):
    """A rounded scene card centred on (0, 0): a sky (or wall) and ground (or floor) of height `ground`."""

    def __init__(self, w, h, sky=("#8CC8FF", "#DDF0FF"), ground_col="#6DBB63", ground=0.8):
        super().__init__()
        self.W, self.H, self.floor = w, h, -h / 2 + ground
        self.shape = RoundedRectangle(corner_radius=0.32, width=w, height=h)
        bg = self.shape.copy().set_stroke(width=0).set_fill(color=[sky[1], sky[0]], opacity=1).set_sheen_direction(UP)
        self.add(bg, self.clip(Rectangle(width=w + 1, height=2 * ground).move_to(P(0, -h / 2)), ground_col))

    def clip(self, mob, col, opacity=1.0):
        """A shape cut to the card's rounded outline."""
        return solid(Intersection(self.shape, mob), col, opacity)

    def edge(self):
        self.add(self.shape.copy().set_fill(opacity=0).set_stroke("#FFFFFF", 2, opacity=0.18))
        return self


def cloud(x, y, k=1.0):
    return VGroup(*[solid(Circle(radius=r * k).move_to(P(x + dx * k, y + dy * k)), "#FFFFFF", 0.95)
                    for dx, dy, r in ((-0.32, 0, 0.22), (0, 0.1, 0.3), (0.32, 0, 0.22), (0, -0.08, 0.22))])


def standing(person, x, floor, k):
    return person.scale(k, about_point=ORIGIN).shift(P(x, floor))


# ==================================================================== the scene pieces
class Scenes:
    """Mixed into explainer.Explainer: each builder returns (mobject, reveals) like the other pieces; a reveal's
    `how` may be a function, which plays that piece's own animation."""

    def cast(self, name, narrator=False, **kw):
        p = Person(**{**CAST[name], **kw})
        p.clock = lambda: self.clock
        if narrator:
            p.voice = self.voice_level
        return p

    # ---------------------------------------------------------------- the host on her own: title, roadmap, summary
    def host(self, v, at):
        riya = self.cast("riya", narrator=True)
        spot = solid(Circle(radius=1.75).move_to(P(0, 1.75)), c("blue"), 0.12)
        shadow = solid(Ellipse(width=1.4, height=0.2).move_to(P(0, 0.03)), "#000000", 0.35)
        grp = VGroup(spot, shadow, riya).scale(0.9)
        kind = v.get("pose", "wave")

        def act():
            if kind == "wave":
                self.play(wave(riya))
                self.play(pose(riya, 0.4, r=(10, 15)))
            elif kind == "point":
                self.play(pose(riya, 0.6, r=(105, -10)))
            elif kind == "cheer":
                self.play(pose(riya, 0.6, l=(150, 20), r=(150, 20)))
        return grp, [(grp, at, "rise"), (grp, v.get("act_at", at), act)]

    # ---------------------------------------------------------------- Riya throws a ball up; it is 15 m high twice
    def park(self, v, at):
        L = {"up": "going up", "down": "coming down", "m": "m", **v.get("labels", {})}
        st = Stage(6.0, 4.6)
        fl = st.floor
        st.add(cloud(-2.2, 1.95, 0.6), cloud(-1.35, 1.0, 0.5), cloud(0.7, 1.95, 0.6))  # no sun: the 15 m labels need the sky
        st.add(solid(Rectangle(width=0.2, height=1.0).move_to(P(-2.35, fl + 0.5)), "#8A5A3B"),
               *[solid(Circle(radius=r).move_to(P(-2.35 + dx, fl + 1.25 + dy)), col) for dx, dy, r, col in
                 ((0, 0.1, 0.5, "#3E9B4F"), (-0.3, -0.15, 0.36, "#4CAF5C"), (0.3, -0.12, 0.38, "#46A657"))])
        riya = standing(self.cast("riya", narrator=True, r=(25, -75)), -0.85, fl, 0.46)
        st.add(riya)
        # heights: h = 0 at the hand held straight up, 20 m near the top of the card
        y0 = riya.hand("r", 178, 0)[1]
        k = (st.H / 2 - 0.35 - y0) / 20
        hy = lambda h: y0 + k * h
        pole = solid(Rectangle(width=0.06, height=hy(20) + 0.1 - fl).move_to(P(1.7, (hy(20) + 0.1 + fl) / 2)), "#5B6B86")
        ticks = VGroup(*[VGroup(solid(Rectangle(width=0.22, height=0.03).move_to(P(1.7, hy(h))), "#5B6B86"),
                                words(f"{h} {L['m']}", 18, "night").next_to(P(1.82, hy(h)), RIGHT, buff=0.02)) for h in (5, 10, 15, 20)])
        st.add(pole, ticks)
        ball = solid(Circle(radius=0.1).move_to(riya.hand("r")), "#E63946")
        st.add(ball)
        line = DashedLine(P(-2.75, hy(15)), P(1.6, hy(15)), color="#E8590C", stroke_width=3)
        xb = riya.hand("r", 178, 0)[0]
        ghosts = VGroup(*[solid(Circle(radius=0.1).move_to(P(xb + dx, hy(15))), "#E63946", 0.55) for dx in (-0.3, 0.3)])
        arrows = VGroup(Arrow(P(xb - 0.3, hy(15) - 0.45), P(xb - 0.3, hy(15) - 0.12), buff=0, color="#1E9E5A", stroke_width=5),
                        Arrow(P(xb + 0.3, hy(15) + 0.45), P(xb + 0.3, hy(15) + 0.12), buff=0, color="#C2410C", stroke_width=5))
        times = VGroup(formula("t = 1 s", 22, "#1E9E5A").next_to(ghosts[0], LEFT, buff=0.12).shift(UP * 0.24),
                       formula("t = 3 s", 22, "#C2410C").next_to(ghosts[1], RIGHT, buff=0.12).shift(UP * 0.24))
        tags = VGroup(words(L["up"], 18, "#1E9E5A").next_to(ghosts[0], LEFT, buff=0.12).shift(DOWN * 0.24),
                      words(L["down"], 18, "#C2410C").next_to(ghosts[1], RIGHT, buff=0.12).shift(DOWN * 0.24))
        st.edge()
        holding = lambda mob: mob.move_to(riya.hand("r"))

        def throw():
            ball.add_updater(holding)
            self.play(pose(riya, 0.45, r=(70, 100)))
            self.play(pose(riya, 0.22, r=(178, 0)))
            ball.remove_updater(holding)
            x, y = ball.get_center()[:2]
            u = st.unit()
            fly = lambda mob, a: mob.move_to(np.array([x, y + u * k * (20 * 4 * a - 5 * (4 * a) ** 2), 0]))
            self.play(UpdateFromAlphaFunc(ball, fly, rate_func=linear, run_time=4.0),
                      Succession(pose(riya, 0.4, r=(150, 30)), Wait(2.9), pose(riya, 0.7, r=(178, 0))))
            ball.add_updater(holding)
            self.play(pose(riya, 0.5, r=(25, -75)))
        return VGroup(st, line, ghosts, arrows, times, tags), [
            (st, at, "fade"), (st, at, throw), (line, v.get("level_at", at), "create"),
            (VGroup(ghosts, arrows, times), v.get("roots_at", at), "fade"), (tags, v.get("tags_at", at), "fade")]

    # ---------------------------------------------------------------- a house with a dish on the roof
    def rooftop(self, v, at):
        L = {"focus": "focus", "name": "Satellite dish", **v.get("labels", {})}
        st = Stage(5.4, 4.4)
        fl = st.floor
        sat = VGroup(solid(Rectangle(width=0.5, height=0.2), "#4A6FA5"), solid(Square(0.24), "#C9D3E3"), solid(Rectangle(width=0.5, height=0.2), "#4A6FA5"))
        sat.arrange(RIGHT, buff=0.04).rotate(0.35).move_to(P(-1.95, 1.7))
        st.add(sat, cloud(-1.1, 0.9, 0.5))
        st.add(solid(Rectangle(width=2.3, height=1.15).move_to(P(0.6, fl + 0.575)), "#F4E3C3"),
               solid(Polygon(P(-0.75, fl + 1.15), P(1.95, fl + 1.15), P(0.6, fl + 1.85)), "#C9553A"),
               solid(Rectangle(width=0.45, height=0.7).move_to(P(1.2, fl + 0.35)), "#8A5A3B"),
               solid(Rectangle(width=0.55, height=0.42).move_to(P(0.0, fl + 0.65)), "#9FD3FF"),
               solid(Rectangle(width=0.03, height=0.42).move_to(P(0.0, fl + 0.65)), "#FFFFFF"),
               solid(Rectangle(width=0.55, height=0.03).move_to(P(0.0, fl + 0.65)), "#FFFFFF"))
        # the dish: y = x²/4f about its vertex, on a pole on the roof
        f, half, vx = 0.42, 1.0, 0.25
        vy = fl + 1.15 + 0.7 * (vx + 0.75) / 1.35 + 0.35
        para = lambda x: vy + x * x / (4 * f)
        outer = [P(vx + x, para(x)) for x in np.linspace(-half, half, 40)]
        inner = [P(vx + x, para(x) + 0.07) for x in np.linspace(half, -half, 40)]
        bowl = VMobject().set_points_as_corners(outer + inner + [outer[0]]).set_fill("#D5DCE8", 1).set_stroke("#5B6B86", 2)
        focus = P(vx, vy + f)
        mount = VGroup(solid(Rectangle(width=0.06, height=0.42).move_to(P(vx, vy - 0.21)), "#5B6B86"),
                       solid(Rectangle(width=0.03, height=f).move_to(P(vx, vy + f / 2)), "#5B6B86"),
                       solid(Square(0.13).move_to(focus), "#F5A524"))
        st.add(mount[0], bowl, mount[1], mount[2])
        riya = standing(self.cast("riya", narrator=True), -1.85, fl, 0.48)
        st.add(riya).edge()
        rays = VGroup()
        for dx in (-0.85, -0.45, 0.45, 0.85):
            hit = P(vx + dx, para(dx))
            rays.add(VGroup(Line(P(vx + dx, st.H / 2 - 0.25), hit, color="#E8590C", stroke_width=3), Line(hit, focus, color="#E8590C", stroke_width=3)))
        flab = words(L["focus"], 20, "night", True).next_to(focus, UP, buff=0.22)
        name = words(L["name"], 24, "muted").next_to(st, DOWN, buff=0.25)

        def point():
            self.play(pose(riya, 0.6, r=(140, 5)))
        return VGroup(st, rays, flab, name), [(VGroup(st, name), at, "fade"), (st, at, point),
                                              (rays, v.get("rays_at", at), "rays"), (flab, v.get("rays_at", at), "fade")]

    # ---------------------------------------------------------------- a suspension bridge, a car crossing it
    def bridge_scene(self, v, at):
        L = {"name": "Suspension bridge", **v.get("labels", {})}
        st = Stage(6.6, 4.4, ground_col="#3E8EDB", ground=1.6)
        st.add(st.clip(Ellipse(width=4.2, height=1.8).move_to(P(-1.7, -0.75)), "#5FA86B"), st.clip(Ellipse(width=4.6, height=1.5).move_to(P(2.0, -0.8)), "#4E9A5E"),
               st.clip(Rectangle(width=7, height=1.6).move_to(P(0, -1.4)), "#3E8EDB"), cloud(-2.2, 1.6, 0.6), cloud(1.4, 1.8, 0.7))
        st.add(*[solid(RoundedRectangle(corner_radius=0.02, width=0.5, height=0.04).move_to(P(x, y)), "#FFFFFF", 0.45)
                 for x, y in ((-2.4, -1.2), (-1.0, -1.6), (0.6, -1.3), (1.9, -1.75), (2.6, -1.15), (-2.0, -1.9))])
        st.add(st.clip(Polygon(P(-3.4, -0.5), P(-2.55, -0.5), P(-2.15, -2.3), P(-3.4, -2.3)), "#4C8F57"),
               st.clip(Polygon(P(3.4, -0.5), P(2.55, -0.5), P(2.15, -2.3), P(3.4, -2.3)), "#4C8F57"))
        W, top, low, deck = 1.9, 1.15, -0.2, -0.5
        kk = (top - low) / W ** 2
        towers = VGroup(*[solid(Rectangle(width=0.16, height=top + 0.1 + 1.9).move_to(P(s * W, (top + 0.1 - 1.9) / 2)), "#7C8799") for s in (-1, 1)])
        road = solid(Rectangle(width=6.55, height=0.12).move_to(P(0, deck)), "#3D4556")
        cable = FunctionGraph(lambda x: kk * x * x + low, x_range=[-W, W], color="#E8590C", stroke_width=5)
        stays = VGroup(*[Line(P(s * W, top), P(s * 3.25, deck + 0.06), color="#E8590C", stroke_width=4) for s in (-1, 1)])
        hangers = VGroup(*[Line(P(x, deck + 0.06), P(x, kk * x * x + low), color="#E8590C", stroke_width=1.8, stroke_opacity=0.85)
                           for x in np.arange(-1.65, 1.66, 0.3)])
        car = VGroup(solid(RoundedRectangle(corner_radius=0.07, width=0.3, height=0.16).move_to(P(0.02, 0.21)), "#E63946"),
                     solid(RoundedRectangle(corner_radius=0.06, width=0.56, height=0.17).move_to(P(0, 0.1)), "#E63946"),
                     solid(Rectangle(width=0.2, height=0.08).move_to(P(0.04, 0.22)), "#CFE8FF"),
                     *[solid(Circle(radius=0.06).move_to(P(x, 0.0)), DARK) for x in (-0.17, 0.17)]).move_to(P(-2.9, deck + 0.17))
        st.add(towers, road, car).edge()
        name = words(L["name"], 24, "muted").next_to(st, DOWN, buff=0.25)

        def drive():
            a0, a1 = car.get_center(), st.w(P(2.9, deck + 0.17))
            self.play(car.animate.move_to(a1), run_time=3.5, rate_func=linear)
        return VGroup(st, cable, stays, hangers, name), [
            (VGroup(st, name), at, "fade"), (VGroup(cable, stays), at, "create"), (hangers, at, "lines"), (st, at, drive)]

    # ---------------------------------------------------------------- Ramesh uncle's shop: the price and the profit
    def shop(self, v, at):
        L = {"sign": "Ramesh Store", "zero": "profit ₹0", "best": "profit ₹1600 a day", **v.get("labels", {})}
        st = Stage(6.0, 4.6, sky=("#F7DDB8", "#FBEBD5"), ground_col="#C9A27A", ground=0.5)
        fl = st.floor
        sign = VGroup(solid(RoundedRectangle(corner_radius=0.12, width=3.3, height=0.5).move_to(P(0.3, 1.95)), "#0A55EB"))
        sign.add(words(L["sign"], 24, "#FFFFFF", True).move_to(sign))
        st.add(sign)
        for i in range(10):
            col = "#F26522" if i % 2 == 0 else "#FFF4E6"
            x = -2.34 + i * 0.52
            st.add(solid(Rectangle(width=0.52, height=0.32).move_to(P(x, 1.53)), col),
                   solid(AnnularSector(inner_radius=0, outer_radius=0.26, angle=PI, start_angle=PI).move_to(P(x, 1.24)), col))
        st.add(solid(Rectangle(width=4.6, height=0.07).move_to(P(0.3, 0.62)), "#8B5A3C"))
        goods = [(-1.75, "#E63946", "jar"), (-1.4, "#2F6FE0", "box"), (-1.05, "#34C77B", "jar"), (-0.7, "#F5A524", "box"),
                 (1.35, "#9B87FF", "jar"), (1.7, "#F26522", "box"), (2.05, "#2F6FE0", "jar"), (2.4, "#E63946", "box")]
        for x, col, kind in goods:
            if kind == "jar":
                st.add(solid(RoundedRectangle(corner_radius=0.06, width=0.24, height=0.3).move_to(P(x, 0.81)), col),
                       solid(Rectangle(width=0.26, height=0.06).move_to(P(x, 0.98)), shade(col, 0.3)))
            else:
                st.add(solid(Rectangle(width=0.26, height=0.36).move_to(P(x, 0.84)), col))
        ramesh = standing(self.cast("ramesh", l=(20, -40), r=(20, -40)), 0.5, fl + 0.05, 0.7)
        st.add(ramesh)
        top = fl + 0.8
        st.add(solid(Rectangle(width=3.9, height=top - fl).move_to(P(0.75, (top + fl) / 2)), "#9A5B34"),
               solid(Rectangle(width=3.5, height=(top - fl) * 0.6).move_to(P(0.75, (top + fl) / 2)), "#A96A40"),
               solid(RoundedRectangle(corner_radius=0.05, width=4.1, height=0.16).move_to(P(0.75, top)), "#C07A47"))
        card = solid(RoundedRectangle(corner_radius=0.1, width=1.15, height=0.6).move_to(P(-0.55, top + 0.4)), "#FFFFFF").set_stroke("#F26522", 3)
        price = formula("₹ x", 30, "night").move_to(card)
        riya = standing(self.cast("riya", narrator=True, r=(55, 10)), -2.2, fl, 0.5)
        st.add(riya).edge()

        def badge(text, good, where, k=1.0):
            col = "#1E9E5A" if good else "#C2410C"
            label = words(text, 20, col, True)
            box = RoundedRectangle(corner_radius=0.12, width=label.width + 0.4, height=0.46).set_fill("#FFFFFF", 1).set_stroke(col, 2.5)
            return VGroup(box, label).scale(k).move_to(where)
        tag = badge(L["zero"], False, P(1.75, top + 0.42))  # part of the scene: it moves with the layout and leaves with it

        def roots():
            self.play(Transform(price, formula("₹20", 30, "night").scale(st.unit()).move_to(card)), FadeIn(tag, shift=UP * 0.1), run_time=0.6)
            self.play(pose(ramesh, 0.5, l=(70, 50), r=(70, 50)))
            self.wait(0.5)
            self.play(Transform(price, formula("₹100", 30, "night").scale(st.unit()).move_to(card)), Indicate(tag, color="#C2410C", scale_factor=1.1), run_time=0.7)
            self.play(pose(ramesh, 0.5, l=(20, -40), r=(20, -40)))

        def best():
            self.play(Transform(price, formula("₹60", 30, "night").scale(st.unit()).move_to(card)),
                      Transform(tag, badge(L["best"], True, tag.get_center(), st.unit())), run_time=0.7)
            self.play(pose(ramesh, 0.6, l=(150, 20), r=(150, 20)))
        return VGroup(st, card, price, tag), [
            (st, at, "fade"), (VGroup(card, price), v.get("tag_at", at), "fade"), (None, v.get("roots_at", at), roots), (None, v.get("best_at", at), best)]

    # ---------------------------------------------------------------- the laptop on Riya's desk: a curve, then letters
    def desk(self, v, at):
        L = {"pull": "pulls the curve", "start": "start", "end": "end", **v.get("labels", {})}
        st = Stage(7.4, 4.6, sky=("#DCE6F7", "#EEF3FB"), ground_col="#C9B08C", ground=0.7)
        fl = st.floor
        st.add(solid(RoundedRectangle(corner_radius=0.06, width=1.0, height=1.2).move_to(P(-2.7, 1.2)), "#A9D4FF"),
               solid(Rectangle(width=0.04, height=1.2).move_to(P(-2.7, 1.2)), "#FFFFFF"), solid(Rectangle(width=1.0, height=0.04).move_to(P(-2.7, 1.2)), "#FFFFFF"))
        st.add(*[solid(Rectangle(width=0.12, height=0.95).move_to(P(x, fl + 0.48)), "#7A4A2A") for x in (-1.3, 3.1)],
               solid(RoundedRectangle(corner_radius=0.05, width=4.9, height=0.15).move_to(P(0.9, fl + 0.98)), "#A86B3C"))
        st.add(solid(Polygon(P(-0.85, fl + 1.06), P(2.65, fl + 1.06), P(2.45, fl + 1.2), P(-0.65, fl + 1.2)), "#AEB8CA"))
        cx, cy = 0.9, fl + 2.42
        st.add(solid(RoundedRectangle(corner_radius=0.1, width=3.7, height=2.4).move_to(P(cx, cy)), "#2A3248"),
               solid(Rectangle(width=3.45, height=2.15).move_to(P(cx, cy)), "#0F1830"))
        riya = standing(self.cast("riya", narrator=True), -2.55, -st.H / 2 + 0.15, 0.5)
        st.add(riya).edge()
        o = P(cx - 0.75, cy - 0.05)
        Q0, Q1, Q2 = o + P(-0.7, -0.6), o + P(-0.15, 0.75), o + P(0.75, -0.45)
        B = lambda t: (1 - t) ** 2 * Q0 + 2 * t * (1 - t) * Q1 + t * t * Q2
        poly = VGroup(DashedLine(Q0, Q1, color=MUTED_C, stroke_width=2), DashedLine(Q1, Q2, color=MUTED_C, stroke_width=2))
        pts = VGroup(*[solid(Circle(radius=0.07).move_to(q), col) for q, col in ((Q0, "#EEF2F8"), (Q1, "#9B87FF"), (Q2, "#EEF2F8"))])
        labs = VGroup(words(L["start"], 15, "muted").next_to(Q0, DOWN, buff=0.06), words(L["pull"], 15, "violet").next_to(Q1, UP, buff=0.06),
                      words(L["end"], 15, "muted").next_to(Q2, DOWN, buff=0.06))
        curve = ParametricFunction(B, t_range=[0, 1], color="#4D8BFF", stroke_width=5)
        mech = VGroup(Line(Q0, Q1, color="#34C77B", stroke_width=2), solid(Circle(radius=0.045), "#34C77B"), solid(Circle(radius=0.045), "#34C77B"),
                      solid(Circle(radius=0.08), "#F5A524"))
        letters = Text(v.get("text", "Sa"), font=look.UI, font_size=120, weight=BOLD).set_fill("#4D8BFF", 0.2).set_stroke("#4D8BFF", 2.5)
        letters.move_to(P(cx + 0.95, cy))

        def draw():
            self.play(pose(riya, 0.5, r=(95, 0)))
            q0, q1, q2 = st.w(Q0), st.w(Q1), st.w(Q2)

            def move(mob, a):
                a = max(a, 1e-3)
                s, e = q0 + a * (q1 - q0), q1 + a * (q2 - q1)
                mob[0].put_start_and_end_on(s, e)
                mob[1].move_to(s)
                mob[2].move_to(e)
                mob[3].move_to(s + a * (e - s))
            move(mech, 0)
            self.play(Create(curve, rate_func=linear), UpdateFromAlphaFunc(mech, move), run_time=3.2)
            self.play(FadeOut(mech), run_time=0.4)
        return VGroup(st, poly, pts, labs, curve, letters), [
            (st, at, "fade"), (VGroup(poly, pts, labs), v.get("curve_at", at), "fade"), (None, v.get("curve_at", at), draw),
            (letters, v.get("glyph_at", at), "write")]

    # ---------------------------------------------------------------- the people who use quadratics at work
    def crew(self, v, at):
        cards = VGroup()
        people = []
        for job, sub, who in v["items"]:
            p = self.cast(who)
            people.append(p)
            back = solid(RoundedRectangle(corner_radius=0.3, width=2.75, height=4.0), "#E6EEFB")
            standing(p, 0, 0, 0.78).move_to(back.get_center() + UP * 0.5)
            text = VGroup(words(job, 24, "night", True), words(sub, 17, "#55627A")).arrange(DOWN, buff=0.06).next_to(back.get_bottom(), UP, buff=0.2)
            cards.add(VGroup(back, p, text))
        cards.arrange(RIGHT, buff=0.28)

        def hello():
            self.play(wave(people[0], 1))
            self.play(pose(people[0], 0.4, r=(8, 12)))
        ats = v.get("at") if isinstance(v.get("at"), list) else [at] * len(cards)
        return cards, [(cd, ats[i], "rise") for i, cd in enumerate(cards)] + [(None, ats[0], hello)]


    # ---------------------------------------------------------------- Riya works a problem out on a chalkboard
    def board(self, v, at):
        """steps: [[math, note], ...] (note may be ""); a step written as {"m": ..., "n": ...} works too. One step a
        sentence (`at`), six to a board: the board is wiped for the next six. `box`: indices of the steps to frame."""
        CHALK, NOTE, ROWS = "#F4F1E8", "#FFD27A", 6
        steps = [s if isinstance(s, (list, tuple)) else [s.get("m", ""), s.get("n", "")] for s in v["steps"]]
        ats = v.get("at") if isinstance(v.get("at"), list) else [at + i for i in range(len(steps))]
        boxed = set(v.get("box", []))
        W, H = 8.2, 4.5
        frame = solid(RoundedRectangle(corner_radius=0.18, width=W + 0.3, height=H + 0.3), "#8B5A3C")
        slate = solid(RoundedRectangle(corner_radius=0.1, width=W, height=H), "#1F4D3A")
        tray = solid(RoundedRectangle(corner_radius=0.05, width=W * 0.6, height=0.12).move_to(P(0.6, -H / 2 - 0.22)), "#6F4630")
        chalk = solid(RoundedRectangle(corner_radius=0.03, width=0.3, height=0.07).move_to(P(1.6, -H / 2 - 0.12)), CHALK)
        smudge = VGroup(*[solid(Ellipse(width=w, height=0.35).move_to(P(x, y)), "#FFFFFF", 0.035) for x, y, w in ((-2.2, 1.2, 2.6), (1.5, -0.9, 3.0), (0.2, 0.4, 2.2))])
        board = VGroup(frame, slate, smudge, tray, chalk)
        lines, notes, frames = VGroup(), VGroup(), VGroup()
        top, step_h = H / 2 - 0.5, (H - 0.75) / ROWS
        for i, (math_, note) in enumerate(steps):
            y = top - (i % ROWS) * step_h
            mt = formula(math_, 34, CHALK)
            if mt.width > W * 0.56:  # the maths and the note columns keep a gap between them
                mt.scale_to_fit_width(W * 0.56)
            mt.move_to(P(-W / 2 + 0.35, y), aligned_edge=LEFT)
            nt = words(note, 20, NOTE) if note else VGroup()
            if note:
                if nt.width > W * 0.32:
                    nt.scale_to_fit_width(W * 0.32)
                nt.move_to(P(W / 2 - 0.3, y), aligned_edge=RIGHT)
            lines.add(mt)
            notes.add(nt)
            frames.add(SurroundingRectangle(mt, color=NOTE, buff=0.1, corner_radius=0.1, stroke_width=3) if i in boxed else VGroup())
        riya = self.cast("riya", narrator=True)
        teacher = VGroup(solid(Ellipse(width=1.3, height=0.18).move_to(P(0, 0.03)), "#000000", 0.35), riya)
        teacher.scale(0.72, about_point=ORIGIN).move_to(P(-W / 2 - 1.25, -H / 2 + 1.25))
        whole = VGroup(board, teacher, lines, notes, frames)
        state = {"page": 0, "arm": 0}

        def write(i):
            def go():
                page = i // ROWS
                if page != state["page"]:  # a full board: wipe it for the next page
                    old = [m for j in range(len(steps)) if j // ROWS == state["page"] for m in (lines[j], notes[j], frames[j])]
                    self.play(*[FadeOut(m, shift=RIGHT * 0.2) for m in old], run_time=0.5)
                    state["page"] = page
                state["arm"] ^= 1
                anims = [Write(lines[i], run_time=min(1.6, 0.5 + 0.05 * len(steps[i][0]))), pose(riya, 0.5, r=(100, -8) if state["arm"] else (118, -18))]
                if steps[i][1]:
                    anims.append(FadeIn(notes[i], shift=LEFT * 0.15, run_time=0.6))
                self.play(*anims)
                if i in boxed:
                    self.play(Create(frames[i]), run_time=0.5)
            return go
        return whole, [(VGroup(board, teacher), min(ats), "fade")] + [(None, ats[i], write(i)) for i in range(len(steps))]

    # ---------------------------------------------------------------- the people in a word problem, with what they stand for
    def people(self, v, at):
        row = VGroup()
        for who, name, tag in v["items"]:
            p = self.cast(who, narrator=(who == "riya"))
            fig = VGroup(solid(Ellipse(width=1.3, height=0.18).move_to(P(0, 0.03)), "#000000", 0.35), p)
            labels = VGroup(words(name, 30, "ink", True), formula(tag, 36, "amber") if tag else VGroup()).arrange(DOWN, buff=0.12)
            row.add(VGroup(fig, labels.next_to(fig, DOWN, buff=0.25)))
        row.arrange(RIGHT, buff=1.0, aligned_edge=DOWN)
        ats = v.get("at") if isinstance(v.get("at"), list) else [at] * len(row)
        return row, [(r, ats[i], "rise") for i, r in enumerate(row)]


MUTED_C = "#8B97AE"
