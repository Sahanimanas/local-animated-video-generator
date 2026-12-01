"""Events a script can key to a sentence, on any template's targets:

    {"do": "highlight", "target": "stupa", "at": 2, "color": "#F26522"}     an outline that grows in, then pulses
    {"do": "label", "target": "stupa", "at": 2, "text": "Sanchi Stupa"}      a caption in the scene, facing the camera
    {"do": "hide", "target": "scaffold", "at": 1}  /  {"do": "show", ...}  pop out or in

"until" (a sentence number) ends a highlight or label early; otherwise it lasts to the end of the clip.
"""
import bpy
from mathutils import Vector

from .util import GEOMETRY, bounds, emissive, font, hex_rgb, link, tree


def _objs(targets, name):
    if name not in targets:
        raise ValueError(f'the template has no target "{name}" (it has: {", ".join(sorted(targets))})')
    t = targets[name]
    return list(t) if isinstance(t, (list, tuple)) else tree(t)


def _span(ev, ctx):
    a = ctx.cue_frame(ev.get("at", 0)) + 1          # Blender frames start at 1
    b = ctx.cue_frame(ev["until"]) + 1 if "until" in ev else ctx.frames + 1
    return a, max(b, a + 1)


def highlight(ev, targets, ctx):
    """An inverted-hull outline: each mesh gets a Solidify shell with flipped normals in an emissive colour,
    switched on at the cue; the shell grows in over 0.3 s and its glow pulses gently."""
    a, b = _span(ev, ctx)
    objs = [o for o in _objs(targets, ev["target"]) if o.type == "MESH"]
    _, radius, _, _ = bounds(objs)
    mat = emissive(f"outline_{ev['target']}", ev.get("color", "#F26522"), 2.0)
    mat.use_backface_culling = True
    em = mat.node_tree.nodes["Emission"].inputs["Strength"]
    grow = max(int(0.3 * ctx.fps), 1)
    for f in range(a, b, max(int(ctx.fps * 0.75), 1)):   # pulse: 2.0 -> 3.5 -> 2.0 every 1.5 s
        em.default_value = 2.0 if ((f - a) // max(int(ctx.fps * 0.75), 1)) % 2 == 0 else 3.5
        em.keyframe_insert("default_value", frame=f)
    world_thick = radius * float(ev.get("width", 0.025))
    for o in objs:
        n = len(o.data.materials) or 1
        if not o.data.materials:
            o.data.materials.append(None)
        for _ in range(n):   # shell faces land on index + n: all of them the outline
            o.data.materials.append(mat)
        mod = o.modifiers.new("lavg_outline", "SOLIDIFY")
        mod.use_flip_normals = True
        mod.use_rim = False
        mod.offset = 1.0
        mod.material_offset = n
        scale = max(max(o.matrix_world.to_scale()), 1e-6)
        for f, show, thick in ((a - 1, False, 0.0), (a, True, 0.0), (a + grow, True, world_thick / scale),
                               (b, False, world_thick / scale)):
            mod.show_render = mod.show_viewport = show
            mod.thickness = thick
            mod.keyframe_insert("show_render", frame=max(f, 1))
            mod.keyframe_insert("show_viewport", frame=max(f, 1))
            mod.keyframe_insert("thickness", frame=max(f, 1))


def label(ev, targets, ctx):
    """Words above a target, always facing the camera, on a dark plate; they pop in at the cue."""
    a, b = _span(ev, ctx)
    centre, radius, _, top = bounds(_objs(targets, ev["target"]))
    curve = bpy.data.curves.new(f"label_{ev['target']}", "FONT")
    curve.body = ev.get("text", ev["target"])
    curve.align_x, curve.align_y = "CENTER", "CENTER"
    curve.size = radius * float(ev.get("size", 0.24))
    f = font()
    if f:
        curve.font = f
    text = link(bpy.data.objects.new(curve.name, curve))
    text.data.materials.append(emissive("label_ink", ev.get("color", "#EEF2F8"), 1.2))
    text.location = Vector((centre.x, centre.y, top.z + radius * float(ev.get("lift", 0.18))))
    bpy.context.view_layer.update()
    w, h = text.dimensions.x, text.dimensions.y
    plate_mesh = bpy.data.meshes.new("label_plate")
    pw, ph = w / 2 + curve.size * 0.5, h / 2 + curve.size * 0.35
    plate_mesh.from_pydata([(-pw, -ph, -curve.size * 0.05), (pw, -ph, -curve.size * 0.05), (pw, ph, -curve.size * 0.05),
                            (-pw, ph, -curve.size * 0.05)], [], [(0, 1, 2, 3)])
    plate_mesh.materials.append(emissive("label_plate", ev.get("plate", "#0B1220"), 1.0))
    plate = link(bpy.data.objects.new("label_plate", plate_mesh))
    plate.parent = text
    track = text.constraints.new("TRACK_TO")
    track.target = bpy.context.scene.camera
    track.track_axis, track.up_axis = "TRACK_Z", "UP_Y"
    pop = max(int(0.25 * ctx.fps), 1)
    keys = [(a - 1, 0.0), (a, 0.0), (a + pop, 1.0)]
    if "until" in ev:   # otherwise it stays to the end of the clip
        keys += [(max(b - pop, a + pop), 1.0), (max(b, a + pop + 1), 0.0)]
    for frame, s in keys:
        text.scale = (s, s, s)
        text.keyframe_insert("scale", frame=max(frame, 1))


def visibility(ev, targets, ctx, show):
    a, _ = _span(ev, ctx)
    for o in _objs(targets, ev["target"]):
        for frame, hidden in ((max(a - 1, 1), show), (a, not show)):
            o.hide_render = o.hide_viewport = hidden
            o.keyframe_insert("hide_render", frame=frame)
            o.keyframe_insert("hide_viewport", frame=frame)


def apply(events, targets, ctx, template=None):
    for ev in events:
        if template is not None and hasattr(template, "event") and template.event(ev, targets, ctx):
            continue   # the template's own events (raise the walls, light the lamps, ...)
        do = ev.get("do")
        if do == "highlight":
            highlight(ev, targets, ctx)
        elif do == "label":
            label(ev, targets, ctx)
        elif do in ("hide", "show"):
            visibility(ev, targets, ctx, do == "show")
        else:
            raise ValueError(f'unknown event "{do}" (highlight, label, hide, show, or one of the template\'s)')


__all__ = ["apply", "highlight", "label", "visibility", "GEOMETRY", "hex_rgb"]
