"""A documentary build, start to finish:

    validate -> narrate (Kokoro, only what changed) -> timeline -> render each job's clip (skipping cached
    ones) -> narration track + subtitles -> one MP4 in output/

Runs in the engine Python (manim, kokoro, numpy, soundfile). Manim spans and FFmpeg jobs run on the CPU,
up to --jobs at a time; Blender shots run one at a time on the GPU beside them, because a 4 GB card has
no room for two. Every job is a child process, so a stop (Ctrl+C, or the app's Stop) kills the lot.

Progress lines for the app: LAVG-STAGE <name>, LAVG-CLIP <n> <total> <job> <source> start|done|cached,
LAVG-FRAME <n> <total> (from Blender), LAVG-WARN <text>, LAVG-BUILT <output file>.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.core import scriptmodel as sm
from app.core.project import Project, slug
from compose import ffmpeg as F
from pipeline import plan as P
from pipeline import timeline as T
from pipeline import tools

ROOT = Path(__file__).resolve().parent.parent
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SAMPLES = {"eevee": {"preview": 8, "720p": 32, "1080p": 48}, "cycles": {"preview": 24, "720p": 96, "1080p": 128}}


class BuildError(RuntimeError):
    pass


class Builder:
    def __init__(self, folder: Path, quality: str = "preview", jobs: int = 2, log=None):
        if quality not in P.QUALITIES:
            raise BuildError(f"quality must be one of {', '.join(P.QUALITIES)}")
        self.project = Project(folder)
        self.quality = quality
        self.w, self.h, self.fps, _ = P.QUALITIES[quality]
        self.cpu_jobs = max(1, jobs)
        self.work = self.project.build_dir / "doc" / quality
        self.procs: set[subprocess.Popen] = set()
        self.lock = threading.Lock()
        self.stopping = False
        self.warnings: list[str] = []
        self._log = log or (lambda s: print(s, flush=True))

    def log(self, text: str) -> None:
        with self.lock:
            if text.startswith("LAVG-WARN "):
                self.warnings.append(text[len("LAVG-WARN "):])
            self._log(text)

    # ------------------------------------------------------------------ processes
    def spawn(self, cmd: list, cwd: Path | None = None, env: dict | None = None, prefix: str = "", on_line=None) -> None:
        """Run a child process, streaming its output; raise BuildError when it fails."""
        if self.stopping:
            raise BuildError("stopped")
        full_env = {**os.environ, "PYTHONIOENCODING": "utf-8", **(env or {})}
        p = subprocess.Popen([str(c) for c in cmd], cwd=str(cwd) if cwd else None, env=full_env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        with self.lock:
            self.procs.add(p)
        tail: list[str] = []
        try:
            for line in p.stdout:
                line = line.rstrip()
                if not line:
                    continue
                tail = (tail + [line])[-25:]
                if on_line is None or on_line(line) is not False:
                    self.log(f"{prefix}{line}")
            code = p.wait()
        finally:
            with self.lock:
                self.procs.discard(p)
        if self.stopping:
            raise BuildError("stopped")
        if code != 0:
            raise BuildError(f"{Path(str(cmd[0])).name} failed ({code}):\n" + "\n".join(tail[-12:]))

    def stop(self) -> None:
        self.stopping = True
        with self.lock:
            procs = list(self.procs)
        for p in procs:
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=NO_WINDOW)
            else:
                p.kill()

    # ------------------------------------------------------------------ stages
    def validate(self, script: dict) -> None:
        errs = sm.errors(sm.validate(script))
        if errs:
            raise BuildError("The script has problems:\n" + "\n".join(f"  {p.where(script)}: {p.message}" for p in errs))
        for seg in script["segments"]:   # files named by the script must exist
            for rel in P._media_files(seg):
                if not (self.project.folder / rel).exists() and not Path(rel).is_absolute():
                    raise BuildError(f'{seg["id"]}: "{rel}" is not in the project folder')

    def narrate(self) -> None:
        self.log("LAVG-STAGE narrate")
        self.spawn([sys.executable, ROOT / "runner" / "narrate.py", self.project.folder], cwd=ROOT, prefix="  ")

    def make_timeline(self, script: dict, allow_estimate: bool = False) -> dict:
        self.fps = P.fps_for(script, self.quality)
        tl = T.build(script, self.project.audio_dir, self.fps, allow_estimate=allow_estimate)
        T.write(tl, self.work / "timeline.json")
        return tl

    # ------------------------------------------------------------------ one job
    def render_job(self, job: P.Job, script: dict, tl: dict, dst: Path) -> None:
        tmp = dst.with_suffix(".part.mp4")
        tmp.unlink(missing_ok=True)
        {"manim": self.job_manim, "blender": self.job_blender, "image": self.job_image,
         "clip": self.job_clip}[job.source](job, script, tl, tmp)
        os.replace(tmp, dst)

    def job_manim(self, job, script, tl, out):
        media = self.work / "manim" / job.id
        shutil.rmtree(media, ignore_errors=True)
        env = {"LAVG_PROJECT": str(self.project.folder), "LAVG_TIMELINE": str(self.work / "timeline.json"),
               "LAVG_SEGMENTS": ",".join(job.segments)}
        self.spawn([sys.executable, "-m", "manim", "render", "--disable_caching", "--progress_bar", "none",
                    "-r", f"{self.w},{self.h}", "--fps", str(self.fps), "--media_dir", media,
                    ROOT / "runner" / "doc_scene.py", "DocExplainer"],
                   cwd=ROOT / "runner", env=env, prefix=f"  [{job.id}] ", on_line=_quiet_manim)
        made = sorted(media.glob("videos/**/DocExplainer.mp4"))
        if not made:
            raise BuildError(f"{job.id}: Manim wrote no video")
        self.conform(job, made[-1], out, check=True)
        shutil.rmtree(media, ignore_errors=True)

    def job_blender(self, job, script, tl, out):
        seg = next(s for s in script["segments"] if s["id"] == job.id)
        t = T.by_id(tl)[job.id]
        scene = seg["scene"]
        engine = scene.get("engine", "eevee")
        frames_dir = self.work / "frames" / f"{job.id}-{job.key}"
        frames_dir.mkdir(parents=True, exist_ok=True)
        for f in frames_dir.glob("frame_*.png"):   # placeholders from a stopped run are empty: redo them
            if f.stat().st_size == 0:
                f.unlink()
        spec = {"template": scene["template"], "params": scene.get("params", {}), "shots": scene.get("shots", []),
                "events": scene.get("events", []), "fps": self.fps, "frames": job.frames, "cues": t["cues"],
                "resolution": [self.w, self.h], "engine": engine,
                "samples": scene.get("samples", SAMPLES.get(engine, {}).get(self.quality, 16)),
                "output": str(frames_dir), "project": str(self.project.folder), "save_blend": bool(scene.get("save_blend"))}
        spec_file = frames_dir / "shot.json"
        spec_file.write_text(json.dumps(spec, indent=1), encoding="utf-8")
        last = [0.0]

        def progress(line):
            if line.startswith("LAVG-FRAME"):
                now = time.time()
                if now - last[0] < 5 and not line.split()[1] == line.split()[2]:
                    return False   # a frame line every 5 s is plenty in the log
                last[0] = now
            elif line.startswith(("Fra:", "Saved:", " Time:", "Append frame")) or "| Rendering" in line:
                return False
            return True

        self.spawn([tools.require("blender"), "-b", "--factory-startup", "--python-exit-code", "1",
                    "-P", ROOT / "backends" / "blender" / "render_shot.py", "--", spec_file],
                   cwd=ROOT / "backends" / "blender", prefix=f"  [{job.id}] ", on_line=progress)
        have = len(list(frames_dir.glob("frame_*.png")))
        if have < job.frames:
            raise BuildError(f"{job.id}: Blender wrote {have} of {job.frames} frames")
        F.run(F.frames_cmd(tools.require("ffmpeg"), str(frames_dir / "frame_%04d.png"), out, self.w, self.h, self.fps,
                           job.frames), log=lambda s: None)
        if not scene.get("keep_frames"):
            shutil.rmtree(frames_dir, ignore_errors=True)

    def job_image(self, job, script, tl, out):
        seg = next(s for s in script["segments"] if s["id"] == job.id)
        img = seg["image"]
        if not img.get("file"):
            raise BuildError(f"{job.id}: images from a prompt need ComfyUI, which is not wired up yet; give \"file\"")
        F.run(F.kenburns_cmd(tools.require("ffmpeg"), self.project.folder / img["file"], out, self.w, self.h, self.fps,
                             job.frames, img.get("motion", "push_in"), float(img.get("zoom", 1.15))), log=lambda s: None)

    def job_clip(self, job, script, tl, out):
        seg = next(s for s in script["segments"] if s["id"] == job.id)
        src = self.project.folder / seg["clip"]["file"]
        cmd = F.conform_cmd(tools.require("ffmpeg"), src, out, self.w, self.h, self.fps, job.frames)
        if seg["clip"].get("start"):
            cmd[cmd.index("-i"):cmd.index("-i")] = ["-ss", str(seg["clip"]["start"])]
        F.run(cmd, log=lambda s: None)

    def conform(self, job, src: Path, out: Path, check: bool) -> None:
        have, _ = F.probe_frames(tools.require("ffprobe"), src)
        diff = have - job.frames
        if check and abs(diff) > F.TOLERANCE:
            msg = f"{job.id}: {have} frames for {job.frames} on the timeline ({diff / self.fps:+.2f} s)"
            if abs(diff) > self.fps / 2:
                raise BuildError(msg + ": an animation runs past its narration. Give the segment a longer \"tail\".")
            self.log(f"LAVG-WARN {msg}; evened out")
        F.run(F.conform_cmd(tools.require("ffmpeg"), src, out, self.w, self.h, self.fps, job.frames, have), log=lambda s: None)

    # ------------------------------------------------------------------ the whole build
    def build(self, narrate: bool = True, only: str | None = None) -> Path:
        t_start = time.time()
        script = self.project.load()
        self.validate(script)
        if narrate:
            self.narrate()
        self.log("LAVG-STAGE timeline")
        tl = self.make_timeline(script)
        jobs = P.jobs(script, tl, self.quality, self.project.folder)
        if only:
            jobs = [j for j in jobs if only in j.segments]
            if not jobs:
                raise BuildError(f'no segment "{only}"')
        cache = P.Cache(self.work / "clips")
        self.log(f"LAVG-INFO {len(jobs)} clips, {tl['frames']} frames ({tl['seconds']:.1f} s) at {self.w}x{self.h} {self.fps} fps")

        self.log("LAVG-STAGE render")
        total = len(jobs)
        todo = []
        for n, job in enumerate(jobs, 1):
            if cache.fresh(job):
                self.log(f"LAVG-CLIP {n} {total} {job.id} {job.source} cached")
            else:
                todo.append((n, job))
        errors: list[str] = []

        def run(n_job):
            n, job = n_job
            if errors or self.stopping:
                return
            self.log(f"LAVG-CLIP {n} {total} {job.id} {job.source} start")
            t0 = time.time()
            try:
                self.render_job(job, script, tl, cache.path(job))
            except (BuildError, F.FFmpegError) as e:
                errors.append(str(e))
                return
            with self.lock:
                cache.record(job)
            self.log(f"LAVG-CLIP {n} {total} {job.id} {job.source} done {time.time() - t0:.0f}s")

        gpu = [x for x in todo if x[1].gpu]
        cpu = [x for x in todo if not x[1].gpu]
        with ThreadPoolExecutor(max_workers=self.cpu_jobs) as cpu_pool, ThreadPoolExecutor(max_workers=1) as gpu_pool:
            futures = [gpu_pool.submit(run, x) for x in gpu] + [cpu_pool.submit(run, x) for x in cpu]
            try:
                for f in futures:
                    f.result()
            except KeyboardInterrupt:
                self.stop()
                raise
        if self.stopping:
            raise BuildError("stopped")
        if errors:
            raise BuildError("\n\n".join(errors))

        if only:
            out = self.project.output_dir / f"{slug(self.project.name)}_{self.quality}_{only}.mp4"
            self.project.output_dir.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(cache.path(jobs[0]), out)
            self.log(f"LAVG-BUILT {out}")
            return out

        cache.prune(jobs)
        self.log("LAVG-STAGE compose")
        ff = tools.require("ffmpeg")
        audio = self.work / "narration.wav"
        F.narration_track(tl, self.project.audio_dir, audio)
        concat = F.concat_list([cache.path(j) for j in jobs], self.work / "clips.txt")
        subs = self.work / "subtitles.srt"
        subs.write_text(F.srt(script, tl), encoding="utf-8")
        self.project.output_dir.mkdir(parents=True, exist_ok=True)
        out = self.project.output_dir / f"{slug(self.project.name)}_{self.quality}.mp4"
        tmp = out.with_suffix(".part.mp4")
        F.run(F.final_cmd(ff, concat, audio, tmp, self.quality, subs), log=lambda s: None)
        have, secs = F.probe_frames(tools.require("ffprobe"), tmp)
        if abs(have - tl["frames"]) > 1:
            self.log(f"LAVG-WARN the video has {have} frames; the timeline has {tl['frames']}")
        os.replace(tmp, out)
        shutil.copyfile(subs, out.with_suffix(".srt"))
        self.write_manifest(script, tl, jobs, out, have, secs, t_start)
        self.log(f"LAVG-INFO {secs:.1f} s of video in {time.time() - t_start:.0f} s")
        self.log(f"LAVG-BUILT {out}")
        return out

    def write_manifest(self, script: dict, tl: dict, jobs: list, out: Path, frames: int, secs: float, t_start: float) -> Path:
        """<video>.manifest.json beside the video: the inputs, tools and settings, every clip, the output and
        the warnings, so a build can be checked and reproduced."""
        import hashlib
        import importlib.metadata as md
        import platform

        def exe(fn, flag):
            path = fn()
            return {"path": path, "version": tools.version(path, flag).split(" Copyright")[0]} if path else None

        def pkg(name):
            try:
                return md.version(name)
            except md.PackageNotFoundError:
                return None

        segs = {s["id"]: s for s in script["segments"]}
        clips = []
        for j in jobs:
            c = {"id": j.id, "source": j.source, "segments": j.segments, "frames": j.frames, "key": j.key}
            scene = segs.get(j.id, {}).get("scene") or {}
            if j.source == "blender":
                c.update(template=scene.get("template"), engine=scene.get("engine", "eevee"))
            clips.append(c)
        script_file = self.project.folder / "script.json"
        manifest = {
            "built": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "build_seconds": round(time.time() - t_start),
            "script": {"file": str(script_file), "sha256": hashlib.sha256(script_file.read_bytes()).hexdigest(),
                       "voice": script.get("voice"), "speed": script.get("speed")},
            "settings": {"quality": self.quality, "resolution": [self.w, self.h], "fps": self.fps},
            "tools": {"python": platform.python_version(), "manim": pkg("manim"), "kokoro": pkg("kokoro"),
                      "blender": exe(tools.blender, "--version"), "ffmpeg": exe(tools.ffmpeg, "-version")},
            "clips": clips,
            "output": {"file": str(out), "frames": frames, "timeline_frames": tl["frames"], "seconds": round(secs, 3),
                       "subtitles": str(out.with_suffix(".srt"))},
            "warnings": list(self.warnings),
        }
        path = out.with_suffix(".manifest.json")
        path.write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
        return path


def _quiet_manim(line: str):
    """Keep Manim's per-animation chatter out of the log (the app's Output panel does the same)."""
    if "Partial movie file written" in line or line.startswith(("Caching disabled", "INFO     Caching disabled")):
        return False
    return True
