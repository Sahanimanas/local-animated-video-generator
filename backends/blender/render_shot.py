"""Render one Blender shot: a template built from its parameters, a camera through the script's shots,
events keyed to the narration, every frame written as a PNG. Runs inside Blender, started by the
pipeline (pipeline/blender_job.py), which writes the spec:

    blender -b --factory-startup --python-exit-code 1 -P backends/blender/render_shot.py -- shot.json

shot.json:
    template, params      which template (backends/blender/templates/<name>/) and its parameter values
    shots, events         from the script's "scene" (see lib/cameras.py and lib/effects.py)
    fps, frames           the segment's length on the timeline
    cues                  the frame (0 = the segment's first) each sentence starts on
    resolution, engine, samples, output, project

Prints "LAVG-FRAME <n> <total>" as each frame is written and "LAVG-SHOT-DONE" at the end. A template is
a folder with template.json (its parameters, targets and default shots) and build.py:

    def build(params, ctx) -> dict      make the scene; return its targets {name: object or [objects]},
                                        which must include "scene" (everything worth framing)
    def animate(params, ctx, targets)   optional: the template's own motion (a turntable, walls rising)
    def event(ev, targets, ctx) -> bool optional: events of its own; True when it handled one
"""
import importlib.util
import json
import sys
import time
import traceback
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from lib import cameras, effects, stage  # noqa: E402


class Context:
    """What a template may know about the shot."""

    def __init__(self, spec, folder):
        self.spec = spec
        self.folder = folder                       # the template's own folder (its assets)
        self.project = Path(spec.get("project", "."))
        self.fps = int(spec["fps"])
        self.frames = int(spec["frames"])
        self.cues = [int(c) for c in spec.get("cues", [0])]
        self.seed = int(spec.get("params", {}).get("seed", 0))

    def cue_frame(self, sentence):
        """The frame (0-based, within the shot) sentence k starts on; past the last one is the last one."""
        if isinstance(sentence, dict):   # {"frame": n} or {"seconds": s}: an exact time
            return int(sentence.get("frame", round(float(sentence.get("seconds", 0)) * self.fps)))
        k = max(0, min(int(sentence), len(self.cues) - 1))
        return min(self.cues[k], self.frames - 1)

    def asset(self, rel):
        """A file named in the script: relative to the project folder, else to the template's folder."""
        p = Path(rel)
        if p.is_absolute():
            return p
        return self.project / p if (self.project / p).exists() else self.folder / p


def load_template(name):
    folder = HERE / "templates" / name
    if not (folder / "build.py").is_file():
        have = sorted(p.name for p in (HERE / "templates").iterdir() if (p / "build.py").is_file())
        raise SystemExit(f'no Blender template "{name}" (there are: {", ".join(have)})')
    spec = importlib.util.spec_from_file_location(f"lavg_template_{name}", folder / "build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    meta = json.loads((folder / "template.json").read_text(encoding="utf-8"))
    return mod, meta, folder


def resolve_params(meta, given):
    params = {k: v.get("default") for k, v in meta.get("params", {}).items()}
    unknown = sorted(set(given) - set(params) - {"seed"})
    if unknown:
        raise SystemExit(f'template "{meta["name"]}" has no parameter {", ".join(unknown)}')
    params.update(given)
    return params


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not argv:
        raise SystemExit("usage: blender -b -P render_shot.py -- shot.json")
    spec = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    mod, meta, folder = load_template(spec["template"])
    ctx = Context(spec, folder)
    params = resolve_params(meta, spec.get("params", {}))

    stage.empty_scene()
    stage.render_settings(spec)
    targets = mod.build(params, ctx)
    if "scene" not in targets:
        raise SystemExit(f'template "{spec["template"]}" did not return a "scene" target')
    if hasattr(mod, "animate"):
        mod.animate(params, ctx, targets)
    shots = spec.get("shots") or meta.get("shots") or [{"camera": "static", "target": "scene"}]
    cameras.animate(shots, targets, ctx)
    effects.apply(spec.get("events", []), targets, ctx, mod)

    if spec.get("save_blend"):   # for looking at the scene in Blender's window
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(spec["output"]) / "scene.blend"))

    total, t0 = ctx.frames, time.time()

    def written(scene, *_):
        print(f"LAVG-FRAME {scene.frame_current} {total} {time.time() - t0:.1f}", flush=True)

    bpy.app.handlers.render_write.append(written)
    print(f"LAVG-INFO {bpy.context.scene.render.engine} {spec['resolution'][0]}x{spec['resolution'][1]}, "
          f"{total} frames at {ctx.fps} fps", flush=True)
    bpy.ops.render.render(animation=True)
    print(f"LAVG-SHOT-DONE {time.time() - t0:.1f}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(1)
