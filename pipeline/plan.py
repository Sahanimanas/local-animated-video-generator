"""From a script and its timeline to render jobs, each making one silent clip with an exact frame count.

    manim    consecutive Manim segments, rendered together (so "keep": true still works inside a span)
    blender  one segment: a 3D template, its camera shots and events keyed to the narration
    image    one segment: a still (a file now; ComfyUI later) moved by FFmpeg (Ken Burns)
    clip     one segment: an existing video file, trimmed or held to the segment's length

A job's key is a hash of everything that changes its pixels (its segments, their frames and cues, the
quality, and the code or template that draws it). An unchanged job with its clip on disk is skipped,
so editing one segment re-renders one clip. Standard library only.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ("manim", "blender", "image", "clip")
GPU_SOURCES = {"blender"}

# name -> (width, height, fps, label). Every clip of a build shares one size and frame rate.
QUALITIES = {
    "preview": (854, 480, 15, "Preview, 480p 15 fps"),
    "720p": (1280, 720, 30, "Final, 720p 30 fps"),
    "1080p": (1920, 1080, 30, "Final, 1080p 30 fps"),
}


def fps_for(script: dict, quality: str) -> int:
    """The build's frame rate: the script's "fps" for final builds (24 renders 20% fewer frames than 30),
    the quality's own for previews (always 15, to stay quick)."""
    if quality == "preview" or not script.get("fps"):
        return QUALITIES[quality][2]
    return int(script["fps"])

# the code that draws each kind of job: a change to any of it re-renders that kind
CODE = {
    "manim": ["engine/explainer.py", "engine/characters.py", "engine/look.py", "runner/app_scene.py",
              "runner/doc_scene.py"],
    "blender": ["backends/blender/render_shot.py", "backends/blender/lib"],
    "image": ["compose/ffmpeg.py"],
    "clip": ["compose/ffmpeg.py"],
}


@dataclass
class Job:
    id: str                       # the first segment's id (a span is named after where it starts)
    source: str
    segments: list[str]
    start: int                    # first frame (global)
    frames: int
    key: str = ""
    deps: list[str] = field(default_factory=list)   # files whose content is in the key

    @property
    def gpu(self) -> bool:
        return self.source in GPU_SOURCES

    def clip_name(self) -> str:
        # by id, not position: a segment that only moves later in the video keeps its clip
        return f"{self.id}.mp4"


def is_documentary(script: dict) -> bool:
    """Built clip by clip and put together by FFmpeg (as opposed to the original single Manim scene)."""
    return script.get("mode") == "documentary" or any(s.get("source", "manim") != "manim" for s in script["segments"])


def _hash_paths(h, paths: list[Path]) -> None:
    for p in paths:
        p = Path(p)
        files = sorted(x for x in p.rglob("*") if x.is_file() and "__pycache__" not in x.parts) if p.is_dir() else [p]
        for f in files:
            if f.exists():
                h.update(str(f.relative_to(ROOT) if f.is_relative_to(ROOT) else f.name).encode())
                h.update(f.read_bytes())


def template_dir(name: str) -> Path:
    return ROOT / "backends" / "blender" / "templates" / name


def jobs(script: dict, timeline: dict, quality: str, project: Path | None = None) -> list[Job]:
    tl = {s["id"]: s for s in timeline["segments"]}
    segs = script["segments"]
    out: list[Job] = []
    span: list[dict] = []

    def close_span():
        if span:
            first, last = tl[span[0]["id"]], tl[span[-1]["id"]]
            out.append(Job(span[0]["id"], "manim", [s["id"] for s in span], first["start"], last["end"] - first["start"]))
            span.clear()

    for seg in segs:
        src = seg.get("source", "manim")
        if src == "manim":
            span.append(seg)
            if not seg.get("keep"):      # a span ends where nothing is carried on: cached spans stay small
                close_span()
            continue
        close_span()
        t = tl[seg["id"]]
        out.append(Job(seg["id"], src, [seg["id"]], t["start"], t["frames"]))
    close_span()

    by_id = {s["id"]: s for s in segs}
    for job in out:
        h = hashlib.sha256()
        h.update(json.dumps({"q": QUALITIES[quality][:3], "src": job.source, "doc": True,
                             "font": script.get("font"), "segs": [by_id[i] for i in job.segments],
                             "tl": [{k: v for k, v in tl[i].items() if k not in ("start", "end", "t0")} for i in job.segments]},
                            sort_keys=True, ensure_ascii=False).encode())
        deps = [ROOT / p for p in CODE[job.source]]
        if job.source == "blender":
            deps.append(template_dir(by_id[job.id].get("scene", {}).get("template", "")))
        if project is not None:
            seg = by_id[job.id]
            for f in _media_files(seg):
                deps.append(Path(project) / f)
            if job.source == "manim":   # the host's lips follow the narration
                deps += [Path(project) / "audio" / "script" / f"{i}.wav" for i in job.segments]
        _hash_paths(h, deps)
        job.key = h.hexdigest()[:16]
        job.deps = [str(d) for d in deps]
    return out


def _media_files(seg: dict) -> list[str]:
    """Project files a segment draws from (models, images, clips), relative to the project folder."""
    files = []
    if seg.get("source") == "image" and seg.get("image", {}).get("file"):
        files.append(seg["image"]["file"])
    if seg.get("source") == "clip" and seg.get("clip", {}).get("file"):
        files.append(seg["clip"]["file"])
    if seg.get("source") == "blender":
        for v in (seg.get("scene", {}).get("params") or {}).values():
            if isinstance(v, str) and Path(v).suffix.lower() in (".glb", ".gltf", ".obj", ".fbx", ".png", ".jpg", ".jpeg", ".hdr", ".exr"):
                files.append(v)
    return files


class Cache:
    """build/doc/<quality>/clips/: one MP4 per job plus manifest.json {job id: key}."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)  # jobs write their .part.mp4 here before any record()
        self.file = self.folder / "manifest.json"
        self.data = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}

    def path(self, job: Job) -> Path:
        return self.folder / job.clip_name()

    def fresh(self, job: Job) -> bool:
        return self.data.get(job.clip_name()) == job.key and self.path(job).exists()

    def record(self, job: Job) -> None:
        self.data[job.clip_name()] = job.key
        self.folder.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(self.data, indent=1, sort_keys=True), encoding="utf-8")

    def prune(self, keep: list[Job]) -> list[Path]:
        """Delete clips no job makes any more."""
        names = {j.clip_name() for j in keep}
        gone = []
        for f in self.folder.glob("*.mp4"):
            if f.name not in names:
                f.unlink(missing_ok=True)
                gone.append(f)
        self.data = {k: v for k, v in self.data.items() if k in names}
        if self.folder.exists():
            self.file.write_text(json.dumps(self.data, indent=1, sort_keys=True), encoding="utf-8")
        return gone
