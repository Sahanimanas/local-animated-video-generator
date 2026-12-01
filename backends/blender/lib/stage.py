"""The scene around a template: emptying Blender, the world, light presets, render settings, model import.

Light presets scale with the subject (radius r, the half-diagonal of what is lit), so a 30 cm vase and a
200 m city get the same look:

    museum    dark room, warm key spot, cool rim, soft fill: one object on show
    studio    neutral grey, three soft area lights
    daylight  sun and a blue sky
    dusk      a low orange sun and a deep blue sky
    night     moonlight and a dark sky; templates add their own lamps
"""
import math
from pathlib import Path

import bpy
from mathutils import Vector

from .util import bounds, hex_rgb, link, tree

PRESETS = ("museum", "studio", "daylight", "dusk", "night")


def empty_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.lights, bpy.data.cameras, bpy.data.materials, bpy.data.curves):
        for block in list(coll):
            if block.users == 0:
                coll.remove(block)


def world(color="#0B1220", strength=1.0):
    w = bpy.context.scene.world or bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background") or w.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = hex_rgb(color, 1.0)
    bg.inputs["Strength"].default_value = strength
    return w


def _light(name, kind, energy, color, loc, look, size=None, spot=None):
    data = bpy.data.lights.new(name, kind)
    data.energy = energy
    data.color = hex_rgb(color)
    if size is not None and kind == "AREA":
        data.size = size
    if spot is not None and kind == "SPOT":
        data.spot_size = math.radians(spot)
        data.spot_blend = 0.4
    obj = link(bpy.data.objects.new(name, data))
    obj.location = loc
    obj.rotation_euler = (look - loc).to_track_quat("-Z", "Y").to_euler()
    return obj


def lights(preset, center, r, background=None):
    """Light the subject (centre, radius r) with a preset; returns the lights."""
    def at(az, el, dist):
        a, e = math.radians(az), math.radians(el)
        return center + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * dist

    k = (r * 4) ** 2   # inverse square: power for a light about 4 r away
    if preset == "museum":
        world(background or "#07090F", 1.0)
        return [_light("key", "SPOT", 60 * k, "#FFE2BF", at(-35, 50, r * 4), center, spot=40),
                _light("rim", "AREA", 25 * k, "#BFD4FF", at(160, 35, r * 4), center, size=r * 1.5),
                _light("fill", "AREA", 6 * k, "#FFFFFF", at(60, 15, r * 4), center, size=r * 3)]
    if preset == "studio":
        world(background or "#2A2F3A", 1.0)
        return [_light("key", "AREA", 40 * k, "#FFFFFF", at(-40, 40, r * 4), center, size=r * 2),
                _light("fill", "AREA", 15 * k, "#FFFFFF", at(50, 20, r * 4), center, size=r * 3),
                _light("rim", "AREA", 25 * k, "#FFFFFF", at(170, 40, r * 4), center, size=r * 2)]
    sun = {"daylight": (3.5, "#FFF4E0", 50, "#9CC3F0", 1.0), "dusk": (2.2, "#FF9A50", 8, "#2E3B6B", 0.6),
           "night": (0.25, "#B8C8FF", 40, "#05070D", 0.15)}
    if preset in sun:
        strength, color, elev, sky, sky_strength = sun[preset]
        world(background or sky, sky_strength)
        data = bpy.data.lights.new("sun", "SUN")
        data.energy, data.color, data.angle = strength, hex_rgb(color), math.radians(1.5)
        obj = link(bpy.data.objects.new("sun", data))
        obj.rotation_euler = (math.radians(90 - elev), 0, math.radians(-40))
        return [obj]
    raise ValueError(f'unknown light preset "{preset}" (one of {", ".join(PRESETS)})')


def render_settings(spec):
    """Resolution, frame range, engine and output from the shot spec the pipeline wrote."""
    scene = bpy.context.scene
    r = scene.render
    r.resolution_x, r.resolution_y = spec["resolution"]
    r.resolution_percentage = 100
    r.fps, r.fps_base = int(spec["fps"]), 1.0
    scene.frame_start, scene.frame_end = 1, int(spec["frames"])
    engine = spec.get("engine", "eevee")
    if engine == "cycles":
        r.engine = "CYCLES"
        scene.cycles.samples = int(spec.get("samples", 64))
        scene.cycles.use_denoising = True
        print(f"LAVG-INFO Cycles on {use_gpu()}", flush=True)
    elif engine == "workbench":
        r.engine = "BLENDER_WORKBENCH"
    else:
        for name in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):   # 4.2-4.5 call it _NEXT; 5.x is back to plain
            try:
                r.engine = name
                break
            except TypeError:
                continue
        ee = scene.eevee
        ee.taa_render_samples = int(spec.get("samples", 32))
        if hasattr(ee, "use_raytracing"):
            ee.use_raytracing = bool(spec.get("raytracing", False))   # screen-space reflections: costly on 4 GB
        if hasattr(ee, "use_shadows"):
            ee.use_shadows = True
    r.use_motion_blur = False
    r.film_transparent = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.compression = 15
    r.use_overwrite = False    # a stopped render resumes: frames already on disk are kept
    r.use_placeholder = True
    r.filepath = str(Path(spec["output"]) / "frame_####")


def use_gpu():
    """Cycles on the NVIDIA card when there is one (OptiX, else CUDA), otherwise the CPU."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == kind]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == kind
            bpy.context.scene.cycles.device = "GPU"
            return f"{kind}: {', '.join(d.name for d in gpus)}"
    bpy.context.scene.cycles.device = "CPU"
    return "CPU (no CUDA or OptiX device)"


def import_model(path, height=1.0):
    """A .glb/.gltf/.obj/.fbx under one empty, scaled to `height`, standing on z = 0, centred on x and y."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"model not found: {path}")
    before = set(bpy.data.objects)
    ext = path.suffix.lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(path))
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=str(path))
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(path))
    else:
        raise ValueError(f"cannot import {ext} models (use .glb, .gltf, .obj or .fbx)")
    new = [o for o in bpy.data.objects if o not in before]
    root = link(bpy.data.objects.new(path.stem, None))
    for o in new:
        if o.parent is None:
            o.parent = root
    _, _, mn, mx = bounds(tree(root))
    size = max(mx.z - mn.z, 1e-6)
    s = height / size
    root.scale = (s, s, s)
    bpy.context.view_layer.update()
    _, _, mn, mx = bounds(tree(root))
    root.location -= Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
    return root
