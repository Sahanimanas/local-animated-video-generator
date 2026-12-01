"""Camera shots keyed to the narration.

A shot starts on a sentence ("at", the sentence number, from the timeline's cue frames) and lasts until
the next shot starts or the clip ends. Each kind of shot is a pose function of u (0 at the shot's first
frame, 1 at its last): where the camera is and what it looks at, framed on the shot's target. The
camera is keyed on every frame, so moves are exact and shots cut cleanly; "transition": "blend" eases
from where the last shot ended instead (over "blend" seconds, default 1).

    {"camera": "orbit", "target": "artifact", "at": 0, "degrees": 90}
    {"camera": "push_in", "target": "stupa", "at": 2, "transition": "blend"}

Kinds: static, orbit, push_in (dolly), pull_out, crane_down, crane_up, pan, flyover. Common keys:
azimuth (degrees round the target, 0 = from the front, -Y), elevation (degrees above it), distance (x
the distance that just fits the target), lens (mm, default 35), ease (smooth, sine, linear, out).
"""
import math

import bpy
from mathutils import Vector

from .util import bounds, ease, link, tree

KINDS = ("static", "orbit", "push_in", "pull_out", "crane_down", "crane_up", "pan", "flyover")


def fit_distance(radius, lens, aspect):
    """Distance at which a sphere of this radius just fills the frame's shorter side."""
    half = 18.0 if aspect >= 1 else 18.0 * aspect   # a 36 mm sensor, fitted to the wider side
    vhalf = half / aspect if aspect >= 1 else half
    fov = 2 * math.atan(vhalf / lens)
    return radius / math.sin(fov / 2)


def orbit_point(center, dist, az_deg, el_deg):
    az, el = math.radians(az_deg), math.radians(el_deg)
    # azimuth 0 looks from -Y (Blender's front view), positive turns counter-clockwise seen from above
    return center + Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * dist


def pose_fn(shot, center, radius, aspect):
    kind = shot.get("camera", "static")
    lens = float(shot.get("lens", 35))
    d = fit_distance(radius, lens, aspect) * float(shot.get("distance", 1.15))
    az = float(shot.get("azimuth", 25))
    el = float(shot.get("elevation", 15))
    look = center + Vector((0, 0, float(shot.get("look_up", 0)) * radius))

    if kind == "static":
        return lambda u: (orbit_point(center, d, az, el), look, lens)
    if kind == "orbit":
        deg = float(shot.get("degrees", 60))
        return lambda u: (orbit_point(center, d, az + deg * u, el), look, lens)
    if kind in ("push_in", "pull_out"):
        near, far = float(shot.get("near", 0.85)), float(shot.get("far", 1.5))
        a, b = (far, near) if kind == "push_in" else (near, far)
        return lambda u: (orbit_point(center, d * (a + (b - a) * u), az, el), look, lens)
    if kind in ("crane_down", "crane_up"):
        hi, lo = float(shot.get("high", 65)), float(shot.get("low", el))
        a, b = (hi, lo) if kind == "crane_down" else (lo, hi)
        drift = float(shot.get("degrees", 15))
        return lambda u: (orbit_point(center, d, az + drift * u, a + (b - a) * u), look, lens)
    if kind == "pan":
        cam = orbit_point(center, d * 0.9, az, el)
        side = Vector((math.cos(math.radians(az)), math.sin(math.radians(az)), 0)) * radius * float(shot.get("span", 0.9))
        return lambda u: (cam, look - side + side * 2 * u, lens)
    if kind == "flyover":
        h = radius * float(shot.get("height", 0.9))
        direction = Vector((math.cos(math.radians(az)), math.sin(math.radians(az)), 0))
        ahead = Vector((-direction.y, direction.x, 0))
        def fly(u):
            pos = center - direction * radius * 1.2 + direction * radius * 2.4 * u + Vector((0, 0, h)) - ahead * radius * 0.6
            return pos, pos + ahead * radius + Vector((0, 0, -h * 0.8)), lens
        return fly
    raise ValueError(f'unknown camera "{kind}" (one of {", ".join(KINDS)})')


def target_bounds(targets, name):
    if name not in targets:
        raise ValueError(f'the template has no target "{name}" (it has: {", ".join(sorted(targets))})')
    objs = targets[name] if isinstance(targets[name], (list, tuple)) else tree(targets[name])
    return bounds(objs)


def animate(shots, targets, ctx):
    """Key one camera through the shots; returns it (also made the scene camera)."""
    scene = bpy.context.scene
    aspect = scene.render.resolution_x / scene.render.resolution_y
    data = bpy.data.cameras.new("Camera")
    data.clip_start, data.clip_end = 0.01, 5000
    cam = link(bpy.data.objects.new("Camera", data))
    scene.camera = cam

    frames = ctx.frames
    starts = [0 if i == 0 else ctx.cue_frame(s.get("at", 0)) for i, s in enumerate(shots)]
    for i in range(1, len(starts)):   # never earlier than the shot before
        starts[i] = max(starts[i], starts[i - 1] + 1)
    ends = starts[1:] + [frames]
    prev = None   # (location, look) at the last frame of the previous shot
    for shot, a, b in zip(shots, starts, ends):
        if a >= frames:
            break
        center, radius, _, _ = target_bounds(targets, shot.get("target", "scene"))
        pose = pose_fn(shot, center, radius, aspect)
        kind_ease = shot.get("ease", "linear" if shot.get("camera") in ("orbit", "flyover") else "sine")
        blend = round(float(shot.get("blend", 1.0)) * ctx.fps) if shot.get("transition") == "blend" and prev else 0
        span = max(b - a - 1, 1)
        rot_prev = None
        for f in range(a, b):
            loc, look, lens = pose(ease((f - a) / span, kind_ease))
            if blend and f - a < blend:
                w = ease((f - a) / blend, "smooth")
                loc = prev[0].lerp(loc, w)
                look = prev[1].lerp(look, w)
            data.lens = lens
            data.keyframe_insert("lens", frame=f + 1)
            cam.location = loc
            quat = (look - loc).to_track_quat("-Z", "Y")
            cam.rotation_euler = quat.to_euler("XYZ", rot_prev) if rot_prev else quat.to_euler("XYZ")
            rot_prev = cam.rotation_euler.copy()
            cam.keyframe_insert("location", frame=f + 1)
            cam.keyframe_insert("rotation_euler", frame=f + 1)
        prev = (cam.location.copy(), look)
    return cam
