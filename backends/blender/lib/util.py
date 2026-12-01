"""Small helpers shared by the shot runner and the templates (inside Blender: bpy and mathutils only)."""
import math

import bpy
from mathutils import Vector

GEOMETRY = {"MESH", "CURVE", "FONT", "SURFACE", "META"}


def hex_rgb(value, alpha=None):
    """'#RRGGBB' (sRGB) -> linear RGB(A), which is what Blender's colour sockets take."""
    v = value.lstrip("#")
    srgb = [int(v[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    return (*lin, alpha) if alpha is not None else tuple(lin)


def link(obj, collection=None):
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj


def tree(obj):
    """obj and everything parented under it."""
    return [obj, *obj.children_recursive]


def bounds(objs):
    """(centre, radius, min, max) in world space of the geometry among objs; radius is half the diagonal."""
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type in GEOMETRY for c in o.bound_box]
    if not pts:
        z = Vector((0, 0, 0))
        return z, 1.0, z, z
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return (mn + mx) / 2, max((mx - mn).length / 2, 1e-3), mn, mx


def smooth(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def ease(u, kind="smooth"):
    u = min(max(u, 0.0), 1.0)
    if kind == "linear":
        return u
    if kind == "sine":
        return 0.5 - 0.5 * math.cos(math.pi * u)
    if kind == "out":
        return 1 - (1 - u) ** 3
    return smooth(u)


def principled(name, color="#CCCCCC", roughness=0.5, metallic=0.0, emission=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = hex_rgb(color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission:
        bsdf.inputs["Emission Color"].default_value = hex_rgb(emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def emissive(name, color="#FFFFFF", strength=1.0):
    """A flat, unlit colour: labels, outlines."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = hex_rgb(color, 1.0)
    em.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def font(name="segoeui.ttf"):
    """A Windows font for 3D text, or Blender's built-in one."""
    for path in (f"C:/Windows/Fonts/{name}", "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"):
        try:
            return bpy.data.fonts.load(path, check_existing=True)
        except (RuntimeError, OSError):
            continue
    return None
