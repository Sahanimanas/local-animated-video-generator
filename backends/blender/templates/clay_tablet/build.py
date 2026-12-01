"""clay_tablet: a clay tablet on a scribe's desk, and base-60 cuneiform numerals pressed into it.

Each wedge is a small pyramid cutter in a collection that one Boolean modifier subtracts from the
tablet. A cutter waits just above the clay and drops into it on its frame, so the impression appears
as if pressed. Numerals follow the usual Old Babylonian forms: an upright wedge for 1 (stacked in rows:
7 is 4 over 3), a corner wedge (Winkelhaken) for 10; the digits of a base-60 number stand side by side
with a small space, and nothing marks where the whole part ends.
"""
import math

import bmesh
import bpy
from mathutils import Vector

from lib import stage
from lib.util import bounds, emissive, font, link, principled

ONES = {1: [1], 2: [2], 3: [3], 4: [2, 2], 5: [3, 2], 6: [3, 3], 7: [4, 3], 8: [4, 4], 9: [3, 3, 3]}
TENS = {1: [1], 2: [2], 3: [3], 4: [2, 2], 5: [3, 2]}
# sizes in metres
K = 2.4   # wedges about twice a scribe's size, so they read on video
V_LEN, V_HEAD, V_STEP, V_ROW = 0.0058 * K, 0.0028 * K, 0.0031 * K, 0.0042 * K   # upright wedge
C_SIZE, C_STEP, C_ROW = 0.0044 * K, 0.0040 * K, 0.0046 * K                       # corner wedge
DEPTH, ABOVE, LIFT = 0.0014 * K, 0.0012 * K, 0.008 * K
DIGIT_GAP, BLANK, LINE = 0.0055 * K, 0.0065 * K, 0.0118 * K
DOME = 0.005   # the tablet's top bulges this much in the middle
S = {}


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


def clay(name, color, roughness=0.8, scale=160.0, strength=0.5):
    """A matte material with a fine noise bump, for clay and wood."""
    mat = principled(name, color, roughness=roughness)
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 8.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = 0.0004
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def dome(x, y, w, d):
    """How far the pillow-shaped top rises above its edges at (x, y)."""
    u, v = min(abs(x) / (w / 2), 1.0), min(abs(y) / (d / 2), 1.0)
    return DOME * (1 - u * u) * (1 - v * v)


def box(name, w, d, t, mat, bevel, segments=4, pillow=False):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    if pillow:
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=12, use_grid_fill=True)
    for v in bm.verts:
        v.co.x, v.co.y, v.co.z = v.co.x * w, v.co.y * d, (v.co.z + 0.5) * t   # base on z = 0
        if pillow and v.co.z > t * 0.99:
            v.co.z += dome(v.co.x, v.co.y, w, d)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = link(bpy.data.objects.new(name, mesh))
    bev = obj.modifiers.new("bevel", "BEVEL")
    bev.width, bev.segments, bev.limit_method = bevel, segments, "ANGLE"
    return obj


def cutter(kind):
    """A wedge's cutter, its origin where the stylus first touches: the head of an upright wedge, the
    point of a corner wedge. Top face ABOVE the clay, deepest point DEPTH into it."""
    if kind == "v":
        top = [(-V_HEAD / 2, 0), (V_HEAD / 2, 0), (0, -V_LEN)]
        deep = (0, -V_HEAD * 0.45)
    else:   # corner wedge: a broad "<", deepest towards the open side
        top = [(0, 0), (C_SIZE, C_SIZE * 0.55), (C_SIZE, -C_SIZE * 0.55)]
        deep = (C_SIZE * 0.55, 0)
    mesh = bpy.data.meshes.new(f"wedge_{kind}")
    verts = [(x, y, ABOVE) for x, y in top] + [(deep[0], deep[1], -DEPTH)]
    mesh.from_pydata(verts, [], [(0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)])
    mesh.update()
    return mesh


def digit_layout(n):
    """[(kind, x, y)] for one base-60 digit (0-59), x from its left edge, y about the line's middle;
    and its width."""
    tens, ones = divmod(int(n), 10)
    out, x = [], 0.0
    if tens:
        rows = TENS[tens]
        for r, count in enumerate(rows):
            dy = (len(rows) - 1) / 2 * C_ROW - r * C_ROW
            for i in range(count):
                out.append(("c", x + i * C_STEP, dy))
        x += max(rows) * C_STEP + 0.0012
    if ones:
        rows = ONES[ones]
        for r, count in enumerate(rows):
            dy = (len(rows) - 1) / 2 * V_ROW - r * V_ROW
            for i in range(count):
                out.append(("v", x + V_HEAD / 2 + i * V_STEP, dy + V_LEN / 2))
        x += max(rows) * V_STEP
    return out, (x if out else BLANK)


def number_layout(digits):
    out, x = [], 0.0
    for k, d in enumerate(digits):
        items, w = digit_layout(d)
        out += [(kind, x + dx, dy) for kind, dx, dy in items]
        x += w + (DIGIT_GAP if k < len(digits) - 1 else 0)
    return out, x


def build(params, ctx):
    S.clear()
    W, H, TT = float(params["width"]), float(params["height"]), 0.028
    tone(-0.5)
    S.update(W=W, H=H, TT=TT, lines={}, font=font("seguisb.ttf"), meshes={"v": cutter("v"), "c": cutter("c")})
    desk = box("desk", 1.6, 1.2, 0.04, clay("desk", params["desk_color"], 0.7, 25.0, 0.3), 0.004, 2)
    desk.location.z = -0.04
    tablet = box("tablet", W, H, TT, clay("tablet", params["clay_color"]), 0.011, 4, pillow=True)
    coll = bpy.data.collections.new("wedges")
    bpy.context.scene.collection.children.link(coll)
    boolean = tablet.modifiers.new("wedges", "BOOLEAN")
    boolean.operation, boolean.operand_type, boolean.collection = "DIFFERENCE", "COLLECTION", coll
    for solver in ("MANIFOLD", "EXACT"):
        try:
            boolean.solver = solver
            break
        except TypeError:
            continue
    S.update(tablet=tablet, coll=coll, chalk=emissive("chalk", "#F2E6CF", 1.1))

    props = []
    if params["props"] == "yes":
        for name, (x, y, rz, s) in {"tablet_b": (-0.25, 0.3, 0.35, 0.8), "tablet_c": (0.24, 0.38, -0.25, 0.9)}.items():
            o = box(name, W * s, H * s, TT, clay(name, "#8F7253"), 0.011, 4, pillow=True)
            o.location, o.rotation_euler.z = (x, y, 0), rz
            props.append(o)
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.0035, depth=0.18, location=(W / 2 + 0.14, -0.03, 0.0035))
        stylus = bpy.context.active_object
        stylus.name = "stylus"
        stylus.rotation_euler = (math.pi / 2, 0, math.radians(15))
        stylus.data.materials.append(clay("reed", "#C7B07A", 0.6, 60.0, 0.3))
        props.append(stylus)

    # where captions go: a strip of desk right of the tablet (hidden; it only gives the camera a frame)
    page_mesh = bpy.data.meshes.new("page")
    x0, x1 = -W / 2, W / 2 + 0.1
    page_mesh.from_pydata([(x0, -H / 2, 0), (x1, -H / 2, 0), (x1, H / 2, TT), (x0, H / 2, TT)], [], [(0, 1, 2, 3)])
    page = link(bpy.data.objects.new("page", page_mesh))
    page.hide_render = True

    centre, r, _, _ = bounds([tablet])
    stage.world(params.get("background") or "#0C0907", 1.0)
    k = (r * 4) ** 2

    def at(az, el, dist):
        a, e = math.radians(az), math.radians(el)
        return centre + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * dist

    stage._light("key", "SPOT", 55 * k, "#FFD9A8", at(-65, 28, r * 4), centre, spot=55)   # low and warm: wedges cast shadows
    stage._light("fill", "AREA", 10 * k, "#DCE6FF", at(35, 55, r * 4), centre, size=r * 3)
    stage._light("rim", "AREA", 25 * k, "#FFE8C8", at(165, 30, r * 4), centre, size=r * 2)
    return {"tablet": tablet, "page": [tablet, page], "desk": [tablet, *props], "scene": [tablet, *props]}


def write(ev, ctx):
    number = ev.get("number", 1)
    digits = [int(d) for d in (number if isinstance(number, (list, tuple)) else [number])]
    if any(not 0 <= d <= 59 for d in digits):
        raise ValueError(f"base-60 digits run from 0 to 59, not {digits}")
    line = int(ev.get("line", 0))
    W, H, TT = S["W"], S["H"], S["TT"]
    y = H / 2 - 0.032 - line * LINE
    x0 = -W / 2 + 0.024 + float(ev.get("indent", 0)) * 0.01
    items, width = number_layout(digits)
    instant = bool(ev.get("instant"))
    a = 1 if instant else ctx.cue_frame(ev.get("at", 0)) + 1 + round(float(ev.get("delay", 0.25)) * ctx.fps)
    step = max(round(0.09 * ctx.fps), 1)
    press = max(round(0.08 * ctx.fps), 2)
    for i, (kind, dx, dy) in enumerate(items):
        o = bpy.data.objects.new(f"wedge_{line}_{i}", S["meshes"][kind])
        S["coll"].objects.link(o)
        o.hide_render = True
        o.display_type = "WIRE"
        home = Vector((x0 + dx, y + dy, TT + dome(x0 + dx, y + dy, W, H)))
        f = a + (0 if instant else i * step)
        o.location = home + Vector((0, 0, LIFT))
        o.keyframe_insert("location", frame=1)
        if f > 1:
            o.keyframe_insert("location", frame=f)
        o.location = home
        o.keyframe_insert("location", frame=f + (0 if instant else press))
    done = a + (0 if instant else len(items) * step + press)
    if ev.get("caption"):
        curve = bpy.data.curves.new(f"caption_{line}", "FONT")
        curve.body = str(ev["caption"])
        curve.align_x, curve.align_y = "LEFT", "CENTER"
        curve.size = float(ev.get("caption_size", 0.02))
        if S["font"]:
            curve.font = S["font"]
        c = link(bpy.data.objects.new(curve.name, curve))
        c.data.materials.append(S["chalk"])
        c.location = (W / 2 + 0.018, y + 0.004, 0.0006)
        pop = max(round(0.25 * ctx.fps), 1)
        c.scale = (0, 0, 0)
        c.keyframe_insert("scale", frame=1)
        if done > 1:
            c.keyframe_insert("scale", frame=done)
        c.scale = (1, 1, 1)
        c.keyframe_insert("scale", frame=done + (0 if instant else pop))
    return width


def event(ev, targets, ctx):
    if ev.get("do") != "write":
        return False
    write(ev, ctx)
    return True
