"""cut_and_paste: clay slabs act out the 'cut and paste' reading of an Old Babylonian rectangle problem.

Two numbers have product `area` and difference `diff` (YBC 6967: 60 and 7, so 12 and 5). Drawn as a
rectangle, the larger by the smaller, in board units (1 unit = `unit` metres), lower-left corner at 0:

    square  y by y               the smaller number squared
    half_1  h by y, right of it  h = diff / 2: the excess strip is half_1 + half_2
    half_2  h by y, right again
    corner  h by h               missing until "corner": completes the square of side s = y + h

The events move them in story order (build, cut, halve, move, corner, complete, answer); each starts a
moment after its sentence and writes the numbers it makes, in modern numerals with fractions. They
must come in that order: each one starts from where the last left the slabs.
"""
import math

import bmesh
import bpy
from mathutils import Vector

from lib import stage
from lib.util import bounds, emissive, font, hex_rgb, link, principled

FRACTIONS = {0.25: "¼", 0.5: "½", 0.75: "¾"}
T = 0.3        # slab thickness, units
GAP = 0.6      # how far a cut slides, units
UNDER = -1.1   # labels under the bottom edge sit at this y
LEFT = -1.4    # labels left of the left edge sit at this x
S = {}         # the demonstration's state, shared by build() and event()


def fmt(v):
    """60 -> "60", 3.5 -> "3½", 12.25 -> "12¼", 0.5 -> "½"."""
    whole = math.floor(v + 1e-9)
    frac = round(v - whole, 2)
    if frac == 0:
        return str(int(whole))
    if frac in FRACTIONS:
        return (str(int(whole)) if whole else "") + FRACTIONS[frac]
    return f"{v:g}"


def P(x, y, z=0.0):
    u = S["unit"]
    return Vector((x * u, y * u, z * u))


def slab(name, w, d, mat):
    u = S["unit"]
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= w * u
        v.co.y *= d * u
        v.co.z *= T * u
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = link(bpy.data.objects.new(name, mesh))
    bev = obj.modifiers.new("bevel", "BEVEL")
    bev.width, bev.segments, bev.limit_method = 0.05 * u, 2, "ANGLE"
    return obj


def hold(obj, f):
    obj.keyframe_insert("location", frame=max(f, 1))
    obj.keyframe_insert("rotation_euler", frame=max(f, 1))


def go(obj, f0, f1, loc, rot=None, lift=0.0):
    """Key obj's pose now (at f0) and at f1; with lift, through an arc that high (units) above both."""
    here, turn = obj.location.copy(), obj.rotation_euler.z
    rot = turn if rot is None else rot
    hold(obj, f0)
    if lift:
        up = Vector((0, 0, lift * S["unit"]))
        q = max((f1 - f0) // 4, 1)
        obj.location = here + up
        hold(obj, f0 + q)
        obj.location, obj.rotation_euler.z = loc + up, rot
        hold(obj, f1 - q)
    obj.location, obj.rotation_euler.z = loc, rot
    hold(obj, f1)


def visible(obj, f, show):
    obj.hide_render = not show
    obj.keyframe_insert("hide_render", frame=max(f, 1))


def label(key, body, x, y, size, on_slab):
    """Flat text on the board or on top of the slabs, hidden (scale 0) until show()."""
    curve = bpy.data.curves.new(f"txt_{key}", "FONT")
    curve.body = body
    curve.align_x, curve.align_y = "CENTER", "CENTER"
    curve.size = size * S["unit"]
    curve.extrude = 0.004 * S["unit"]
    if S["font"]:
        curve.font = S["font"]
    obj = link(bpy.data.objects.new(curve.name, curve))
    obj.data.materials.append(S["ink"] if on_slab else S["chalk"])
    obj.location = P(x, y, (T if on_slab else 0) + 0.03)
    obj.scale = (0, 0, 0)
    obj.keyframe_insert("scale", frame=1)
    S["labels"][key] = obj
    return obj


def show(key, f):
    o, pop = S["labels"][key], S["pop"]
    o.scale = (0, 0, 0)
    o.keyframe_insert("scale", frame=max(f, 1))
    o.scale = (1, 1, 1)
    o.keyframe_insert("scale", frame=f + pop)


def hide(key, f):
    o, pop = S["labels"][key], S["pop"]
    if o.scale[0] == 0:
        return
    o.keyframe_insert("scale", frame=max(f, 1))
    o.scale = (0, 0, 0)
    o.keyframe_insert("scale", frame=f + pop)


def tint(mat, color, f0, f1):
    inp = mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"]
    inp.keyframe_insert("default_value", frame=max(f0, 1))
    inp.default_value = hex_rgb(color, 1.0)
    inp.keyframe_insert("default_value", frame=f1)


def tone(exposure):
    """A little under-exposed with more contrast: AgX's default washes light clay out to white."""
    vs = bpy.context.scene.view_settings
    vs.exposure = exposure
    for look in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try:
            vs.look = look
            break
        except TypeError:
            continue


def build(params, ctx):
    S.clear()
    area, diff = float(params["area"]), float(params["diff"])
    if area <= 0 or diff <= 0:
        raise ValueError("cut_and_paste needs a positive area and diff")
    y = (-diff + math.sqrt(diff * diff + 4 * area)) / 2
    h = diff / 2
    S.update(unit=float(params["unit"]), area=area, x=y + diff, y=y, h=h, s=y + h, labels={},
             pop=max(round(0.3 * ctx.fps), 1), font=font("seguisb.ttf"), params=params)
    S["ink"] = principled("ink", "#22140A", roughness=0.55)
    S["chalk"] = emissive("chalk", "#F4E9D4", 1.0)
    clay = principled("square", params["square_color"], roughness=0.75)
    S["strip_mat"] = principled("strip", params["square_color"], roughness=0.75)
    gold = principled("corner", params["corner_color"], roughness=0.5)

    x, s = S["x"], S["s"]
    square = slab("square", y, y, clay)
    square.location = P(y / 2, y / 2, T / 2)
    half1 = slab("half_1", h, y, S["strip_mat"])
    half1.location = P(y + h / 2, y / 2, T / 2)
    half2 = slab("half_2", h, y, S["strip_mat"])
    half2.location = P(y + h + h / 2, y / 2, T / 2)
    corner = slab("corner", h, h, gold)
    corner.location = P(y + h / 2, y + h / 2, T / 2)
    for o in (square, half1, half2, corner):
        hold(o, 1)
    visible(corner, 1, False)

    x0, x1 = LEFT - 1.2, max(x + 2 * GAP, s) + 1.0
    y0, y1 = -4.6, s + 1.0
    board = slab("board", (x1 - x0) * 5, (y1 - y0) * 5, principled("board", params["board_color"], roughness=0.85))
    board.location = P((x0 + x1) / 2, (y0 + y1) / 2, -T / 2 - 0.001)
    frame_mesh = bpy.data.meshes.new("frame")   # what the camera frames: the working area, not the whole table
    frame_mesh.from_pydata([P(x0, y0), P(x1, y0), P(x1, y1), P(x0, y1)], [], [(0, 1, 2, 3)])
    frame = link(bpy.data.objects.new("frame", frame_mesh))
    frame.hide_render = True
    S.update(square=square, half1=half1, half2=half2, corner=corner, board=board, width=(x0 + x1) / 2)
    tone(-0.6)

    label("area", fmt(area), x / 2, y / 2, 1.9, True)
    label("diff", fmt(diff), y + GAP + h, UNDER, 1.5, False)
    label("h1", fmt(h), y + GAP + h / 2, UNDER, 1.5, False)
    label("h2", fmt(h), y + 2 * GAP + h + h / 2, UNDER, 1.5, False)
    label("h1_home", fmt(h), y + h / 2, UNDER, 1.5, False)
    label("h2_top", fmt(h), LEFT, y + h / 2, 1.5, False)
    label("corner", fmt(h * h), y + h / 2, y + h / 2, 1.3, True)
    label("whole", fmt(s * s), s / 2, s / 2, 2.0, True)
    label("side_b", fmt(s), s / 2, UNDER, 1.5, False)
    label("side_l", fmt(s), LEFT, s / 2, 1.5, False)
    label("big", fmt(x), x / 2, UNDER, 1.7, False)
    label("small", fmt(y), LEFT, y / 2, 1.7, False)

    centre, r, _, _ = bounds([frame])
    stage.lights(params["light"], centre, r, params.get("background") or None)
    return {"board": frame, "square": [square], "strip": [half1, half2], "corner": [corner],
            "scene": [board, square, half1, half2, corner]}


# ------------------------------------------------------------------ events
def ev_build(ev, a, dur):
    for o in (S["square"], S["half1"], S["half2"]):
        home = o.location.copy()
        o.location = home - Vector((0, 0, (T + 0.1) * S["unit"]))   # under the board's top
        hold(o, 1)
        go(o, a, a + dur, home)
    show("area", a + dur)


def ev_cut(ev, a, dur):
    hide("area", a)
    tint(S["strip_mat"], S["params"]["strip_color"], a, a + dur // 2)
    for o in (S["half1"], S["half2"]):
        go(o, a, a + dur, o.location + P(GAP, 0))
    show("diff", a + dur)


def ev_halve(ev, a, dur):
    hide("diff", a)
    go(S["half2"], a, a + dur, S["half2"].location + P(GAP, 0))
    show("h1", a + dur)
    show("h2", a + dur)


def ev_move(ev, a, dur):
    y, h = S["y"], S["h"]
    hide("h1", a)
    hide("h2", a)
    go(S["half1"], a, a + dur, P(y + h / 2, y / 2, T / 2))
    long = round(dur * 1.6)
    go(S["half2"], a, a + long, P(y / 2, y + h / 2, T / 2), rot=math.pi / 2, lift=2.5)
    show("h1_home", a + long)
    show("h2_top", a + long)


def ev_corner(ev, a, dur):
    c = S["corner"]
    home = c.location.copy()
    c.location = home + P(0, 0, 6)
    hold(c, 1)
    visible(c, a, True)
    go(c, a, a + dur, home)
    show("corner", a + dur)


def ev_complete(ev, a, dur):
    for k in ("corner", "h1_home", "h2_top"):
        hide(k, a)
    show("whole", a + S["pop"])
    show("side_b", a + dur // 2)
    show("side_l", a + dur // 2)


def ev_answer(ev, a, dur):
    y, h = S["y"], S["h"]
    for k in ("whole", "side_b", "side_l"):
        hide(k, a)
    c = S["corner"]
    go(c, a, a + dur, c.location + P(0, 0, 6))
    visible(c, a + dur, False)
    long = round(dur * 1.6)
    go(S["half2"], a, a + long, P(y + h + h / 2, y / 2, T / 2), rot=0.0, lift=2.5)
    show("big", a + long)
    show("small", a + long)
    show("area", a + long + S["pop"])


def ev_note(ev, a, dur, ctx):
    n = len([k for k in S["labels"] if k.startswith("note")])
    key = f"note{n}"
    line = int(ev.get("line", 0))
    label(key, str(ev.get("text", "")), S["width"], -2.7 - 1.3 * line, 1.05, False)
    show(key, a)
    if "until" in ev:
        hide(key, ctx.cue_frame(ev["until"]) + 1)


EVENTS = {"build": ev_build, "cut": ev_cut, "halve": ev_halve, "move": ev_move, "corner": ev_corner,
          "complete": ev_complete, "answer": ev_answer}


def event(ev, targets, ctx):
    do = ev.get("do")
    if do not in EVENTS and do != "note":
        return False
    a = ctx.cue_frame(ev.get("at", 0)) + 1 + round(float(ev.get("delay", 0.3)) * ctx.fps)
    dur = max(round(float(ev.get("seconds", 1.2)) * ctx.fps), 4)
    a = min(a, max(ctx.frames - dur, 1))
    if do == "note":
        ev_note(ev, a, dur, ctx)
    else:
        EVENTS[do](ev, a, dur)
    return True
