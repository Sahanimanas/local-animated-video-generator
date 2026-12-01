"""artifact_turntable: one object on a plinth in a dark gallery, turning slowly.

Without a model it draws an amphora: a surface of revolution from a clay profile, painted bands picked
out by height, and two loop handles.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from lib import stage
from lib.util import bounds, link, principled, tree

# (radius, height) up the amphora, both as fractions of its height
PROFILE = [(0.00, 0.000), (0.10, 0.000), (0.12, 0.020), (0.09, 0.060), (0.13, 0.140), (0.24, 0.300), (0.30, 0.450),
           (0.29, 0.560), (0.24, 0.660), (0.14, 0.740), (0.095, 0.800), (0.085, 0.900), (0.11, 0.960), (0.12, 0.985),
           (0.10, 1.000), (0.08, 1.000), (0.075, 0.990)]
BANDS = [(0.40, 0.47), (0.55, 0.58), (0.86, 0.90)]   # painted, as fractions of the height
RING = 96


def amphora(height, body, band):
    mesh = bpy.data.meshes.new("amphora")
    bm = bmesh.new()
    rings = []
    for r, z in PROFILE:
        ring = [bm.verts.new((r * height * math.cos(2 * math.pi * i / RING), r * height * math.sin(2 * math.pi * i / RING), z * height))
                for i in range(RING)]
        rings.append(ring)
    for k in range(len(rings) - 1):
        lo, hi = rings[k], rings[k + 1]
        z_mid = (PROFILE[k][1] + PROFILE[k + 1][1]) / 2
        painted = any(a <= z_mid <= b for a, b in BANDS)
        for i in range(RING):
            j = (i + 1) % RING
            f = bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
            f.material_index = 1 if painted else 0
            f.smooth = True
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(principled("clay", body, roughness=0.62))
    mesh.materials.append(principled("glaze", band, roughness=0.35))
    obj = link(bpy.data.objects.new("amphora", mesh))
    sub = obj.modifiers.new("smooth", "SUBSURF")
    sub.levels = sub.render_levels = 1
    for side in (-1, 1):   # loop handles from the shoulder up to the neck
        handle_mesh = bpy.data.meshes.new("handle")
        hb = bmesh.new()
        bmesh.ops.create_circle(hb, cap_ends=False, segments=24, radius=height * 0.022)
        path = [Vector((side * height * (0.12 + 0.13 * math.sin(math.pi * t)), 0, height * (0.62 + 0.24 * t))) for t in
                [i / 12 for i in range(13)]]
        prev = list(hb.verts)
        hb.verts.ensure_lookup_table()
        base = [v.co.copy() for v in prev]
        rings_h = []
        for p, q in zip(path, path[1:] + [path[-1] + (path[-1] - path[-2])]):
            d = (q - p).normalized()
            rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
            rings_h.append([hb.verts.new((Matrix.Translation(p) @ rot) @ b) for b in base])
        for v in prev:
            hb.verts.remove(v)
        for a, b in zip(rings_h, rings_h[1:]):
            for i in range(len(a)):
                j = (i + 1) % len(a)
                f = hb.faces.new((a[i], a[j], b[j], b[i]))
                f.smooth = True
        hb.to_mesh(handle_mesh)
        hb.free()
        handle_mesh.materials.append(mesh.materials[0])
        h = link(bpy.data.objects.new("handle", handle_mesh))
        h.parent = obj
    return obj


def build(params, ctx):
    height = float(params["height"])
    if params.get("model"):
        artifact = stage.import_model(ctx.asset(params["model"]), height)
    else:
        artifact = amphora(height, params["body_color"], params["band_color"])
    plinth_h, plinth_r = height * 0.55, height * 0.42
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=plinth_r, depth=plinth_h, location=(0, 0, plinth_h / 2))
    plinth = bpy.context.active_object
    plinth.name = "plinth"
    bev = plinth.modifiers.new("bevel", "BEVEL")
    bev.width, bev.segments = height * 0.01, 3
    plinth.data.materials.append(principled("plinth", params["plinth_color"], roughness=0.45))
    bpy.ops.mesh.primitive_plane_add(size=height * 40, location=(0, 0, 0))
    floor = bpy.context.active_object
    floor.name = "floor"
    floor.data.materials.append(principled("floor", "#0E1117", roughness=0.8))

    turn = link(bpy.data.objects.new("turntable", None))   # the artifact spins on this
    turn.location = (0, 0, plinth_h)
    artifact.parent = turn   # no parent inverse: its location (centred, base at z = 0) is now relative to the plinth top

    centre, r, _, _ = bounds(tree(artifact) + [plinth])
    stage.lights(params["light"], centre, r, params.get("background") or None)
    return {"artifact": artifact, "plinth": plinth, "scene": tree(artifact) + [plinth], "turntable": turn}


def animate(params, ctx, targets):
    spin = math.radians(float(params.get("spin", 0)))
    if not spin:
        return
    turn = targets["turntable"]
    edit = bpy.context.preferences.edit
    before, edit.keyframe_new_interpolation_type = edit.keyframe_new_interpolation_type, "LINEAR"   # a steady turn
    try:
        turn.rotation_euler = (0, 0, 0)
        turn.keyframe_insert("rotation_euler", frame=1)
        turn.rotation_euler = (0, 0, spin)
        turn.keyframe_insert("rotation_euler", frame=ctx.frames)
    finally:
        edit.keyframe_new_interpolation_type = before
