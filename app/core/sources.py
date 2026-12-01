"""Where a segment's picture comes from, for documentary scripts, and the checks on it.

    "source": "manim"    (the default) the segment's "visual" pieces, drawn by the engine
    "source": "blender"  "scene": {"template", "params"?, "shots"?, "events"?, "engine"?}
    "source": "image"    "image": {"file" | "prompt", "motion"?, "zoom"?}
    "source": "clip"     "clip": {"file", "start"?}

Templates are read from backends/blender/templates/<name>/template.json. Standard library only (the
window imports it).
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
TEMPLATES = ROOT / "backends" / "blender" / "templates"
SOURCES = ("manim", "blender", "image", "clip")
CAMERAS = ("static", "orbit", "push_in", "pull_out", "crane_down", "crane_up", "pan", "flyover")
EVENTS = ("highlight", "label", "hide", "show")
MOTIONS = ("push_in", "pull_out", "pan_left", "pan_right", "pan_up", "pan_down", "still")
ENGINES = ("eevee", "cycles", "workbench")


def templates() -> dict[str, dict]:
    out = {}
    if TEMPLATES.exists():
        for f in sorted(TEMPLATES.glob("*/template.json")):
            try:
                out[f.parent.name] = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
    return out


def _sentence(v, n) -> str | None:
    if isinstance(v, dict) and ("frame" in v or "seconds" in v):
        return None
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        return "must be a sentence number (0 = the first) or {\"seconds\": s}"
    if v >= n:
        return f"is sentence {v}, past the last sentence ({n - 1})"
    return None


def validate_source(seg: dict, n: int) -> list[tuple[str, str]]:
    """(level, message) problems with a segment's source; n is its number of sentences."""
    src = seg.get("source", "manim")
    out: list[tuple[str, str]] = []
    if src not in SOURCES:
        return [("error", f'"source" must be one of {", ".join(SOURCES)}, not "{src}"')]
    if src != "manim" and seg.get("visual"):
        out.append(("warning", f'"visual" pieces are drawn only for Manim segments; this one comes from {src}'))
    if src == "blender":
        scene = seg.get("scene")
        if not isinstance(scene, dict) or not isinstance(scene.get("template"), str):
            return out + [("error", 'a Blender segment needs "scene": {"template": "<name>", ...}')]
        tpls = templates()
        meta = tpls.get(scene["template"])
        if meta is None:
            return out + [("error", f'no Blender template "{scene["template"]}" (there are: {", ".join(tpls) or "none"})')]
        params = scene.get("params", {})
        if not isinstance(params, dict):
            out.append(("error", '"params" must be an object'))
        else:
            for k, v in params.items():
                spec = meta.get("params", {}).get(k)
                if spec is None and k != "seed":
                    out.append(("error", f'template "{scene["template"]}" has no parameter "{k}"'))
                elif spec and spec.get("type") == "choice" and v not in spec.get("choices", []):
                    out.append(("error", f'"{k}" must be one of {", ".join(map(str, spec["choices"]))}'))
                elif spec and spec.get("type") == "number" and (isinstance(v, bool) or not isinstance(v, (int, float))):
                    out.append(("error", f'"{k}" must be a number'))
        targets = set(meta.get("targets", {})) | {"scene"}
        for i, shot in enumerate(scene.get("shots", [])):
            where = f"shot {i + 1}"
            if not isinstance(shot, dict):
                out.append(("error", f"{where} must be an object"))
                continue
            if shot.get("camera", "static") not in CAMERAS:
                out.append(("error", f'{where}: camera must be one of {", ".join(CAMERAS)}'))
            if shot.get("target", "scene") not in targets:
                out.append(("error", f'{where}: no target "{shot.get("target")}" (there are: {", ".join(sorted(targets))})'))
            bad = _sentence(shot.get("at", 0), n)
            if bad:
                out.append(("error", f'{where}: "at" {bad}'))
        for i, ev in enumerate(scene.get("events", [])):
            where = f"event {i + 1}"
            if not isinstance(ev, dict):
                out.append(("error", f"{where} must be an object"))
                continue
            if ev.get("do") not in EVENTS and ev.get("do") not in meta.get("events", {}):
                out.append(("error", f'{where}: "do" must be one of {", ".join(EVENTS + tuple(meta.get("events", {})))}'))
            if ev.get("target", "scene") not in targets:
                out.append(("error", f'{where}: no target "{ev.get("target")}" (there are: {", ".join(sorted(targets))})'))
            for key in ("at", "until"):
                if key in ev or key == "at":
                    bad = _sentence(ev.get(key, 0), n)
                    if bad:
                        out.append(("error", f'{where}: "{key}" {bad}'))
        if scene.get("engine", "eevee") not in ENGINES:
            out.append(("error", f'"engine" must be one of {", ".join(ENGINES)}'))
    elif src == "image":
        img = seg.get("image")
        if not isinstance(img, dict) or not (img.get("file") or img.get("prompt")):
            return out + [("error", 'an image segment needs "image": {"file": "<picture in the project>"} or {"prompt": ...}')]
        if img.get("motion", "push_in") not in MOTIONS:
            out.append(("error", f'"motion" must be one of {", ".join(MOTIONS)}'))
        if img.get("prompt") and not img.get("file"):
            out.append(("warning", "images from a prompt need ComfyUI running (not wired up yet): give a \"file\" for now"))
    elif src == "clip":
        clip = seg.get("clip")
        if not isinstance(clip, dict) or not clip.get("file"):
            out.append(("error", 'a clip segment needs "clip": {"file": "<video in the project>"}'))
    hold = seg.get("hold", 0)
    if isinstance(hold, bool) or not isinstance(hold, (int, float)) or hold < 0:
        out.append(("error", '"hold" must be a number of seconds, 0 or more'))
    return out


def validate_script(script: dict) -> list[tuple[str, str]]:
    out = []
    fps = script.get("fps", 30)
    if isinstance(fps, bool) or not isinstance(fps, int) or not 10 <= fps <= 60:
        out.append(("error", '"fps" must be a whole number from 10 to 60'))
    if script.get("mode", "explainer") not in ("explainer", "documentary"):
        out.append(("error", '"mode" must be "explainer" or "documentary"'))
    return out
