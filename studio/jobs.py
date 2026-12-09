"""The job queue. One job runs at a time (the GPU and CPU are shared); the rest wait in order.

A job: parse the script -> voice every scene (cached by text + voice, so a re-render in another ratio or
style costs no voice time) -> normalise the audio and time the captions -> render the frames with the
narration -> a thumbnail. Each job lives in its own folder under the output folder:

    <output>/<yyyymmdd-hhmmss>-<slug>-<ratio>/
        script.txt  job.json  voice/  audio/  plan.json  job.log  <slug>.mp4  thumb.jpg
"""
from __future__ import annotations

import collections
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
import uuid
from pathlib import Path

from . import audio as au
from . import eta, settings, timeline
from . import script as sp
from .render import RATIOS, size_for
from .render.palettes import PALETTES
from .render.styles import STYLES
from . import visuals
from .tts import local, sarvam

ROOT = Path(__file__).resolve().parent.parent
CACHE = settings.HOME / "cache" / "voice"
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

FORM_DEFAULTS = {
    "script": "", "ratio": "9:16", "quality": 1080, "fps": 30, "style": "kinetic", "palette": "aurora",
    "font": "Segoe UI", "engine": "sarvam", "model": "bulbul:v4-flash", "voice": "simran_enhi_companion",
    "language": "hi-IN", "pace": 1.0, "handle": "", "name": "",
    "visuals": "ai",  # ai: Claude draws the explanation (studio/visuals.py) | style: the text styles only
}
FONTS = ["Segoe UI", "Nirmala UI", "Bahnschrift", "Arial"]


class Cancelled(Exception):
    pass


def clean_form(form: dict) -> dict:
    f = {**FORM_DEFAULTS, **{k: v for k, v in form.items() if k in FORM_DEFAULTS}}
    f["ratio"] = f["ratio"] if f["ratio"] in RATIOS else "9:16"
    f["quality"] = 720 if int(f["quality"]) == 720 else 1080
    f["fps"] = int(f["fps"]) if int(f["fps"]) in (24, 30, 60) else 30
    f["style"] = f["style"] if f["style"] in STYLES else "kinetic"
    f["palette"] = f["palette"] if f["palette"] in PALETTES else "aurora"
    f["font"] = f["font"] if f["font"] in FONTS else "Segoe UI"
    f["engine"] = f["engine"] if f["engine"] in ("sarvam", "kokoro", "parler", "indictts") else "sarvam"
    f["pace"] = min(2.0, max(0.5, float(f["pace"])))
    f["handle"] = str(f["handle"])[:60]
    f["name"] = str(f["name"])[:80]
    f["visuals"] = "ai" if f["visuals"] == "ai" else "style"
    return f


def voice_key(form: dict, text: str) -> str:
    parts = [form["engine"], form["voice"], f"{form['pace']:.2f}", text]
    if form["engine"] == "sarvam":
        parts[1:1] = [form["model"], form["language"]]
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:24]


class Job:
    def __init__(self, form: dict, out_root: Path):
        self.id = uuid.uuid4().hex[:10]
        self.form = form
        self.script = sp.parse(form["script"])
        self.title = self.script.title
        name = form["name"] or self.title or (self.script.scenes[0].text[:40] if self.script.scenes else "video")
        self.name = name
        self.slug = sp.slug(name)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self.dir = out_root / f"{stamp}-{self.slug}-{form['ratio'].replace(':', 'x')}"
        self.width, self.height = size_for(form["ratio"], form["quality"])
        self.status = "queued"  # queued | running | done | failed | cancelled
        self.error = ""
        self.created = time.time()
        self.finished = 0.0
        self.log = collections.deque(maxlen=300)
        self.live: eta.Live | None = None
        self.estimate: dict = {}
        self.detail = "Waiting for the job before it"
        self.proc: subprocess.Popen | None = None
        self.procs: list[subprocess.Popen] = []  # Claude agents running side by side (AI scenes)
        self.cancel_requested = False
        self.video = ""
        self.duration = 0.0
        self.encoder = ""

    # ------------------------------------------------------------------ status
    def say(self, text: str) -> None:
        self.log.append(f"{time.strftime('%H:%M:%S')}  {text}")
        try:
            with open(self.dir / "job.log", "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%H:%M:%S')}  {text}\n")
        except OSError:
            pass

    def snapshot(self) -> dict:
        snap = {
            "id": self.id, "name": self.name, "status": self.status, "error": self.error, "detail": self.detail,
            "ratio": self.form["ratio"], "width": self.width, "height": self.height, "style": self.form["style"],
            "engine": self.form["engine"], "voice": self.form["voice"], "created": self.created,
            "finished": self.finished, "log": list(self.log)[-60:], "folder": str(self.dir), "video": self.video,
            "duration": self.duration, "estimate": self.estimate,
        }
        if self.live and self.status == "running":
            snap["eta"] = self.live.snapshot()
        elif self.live:
            snap["eta"] = {"elapsed": round((self.finished or time.time()) - self.live.started, 1), "remaining": 0}
        return snap

    def record(self) -> None:
        data = {"id": self.id, "name": self.name, "status": self.status, "error": self.error, "form": self.form,
                "title": self.title, "width": self.width, "height": self.height, "created": self.created,
                "finished": self.finished, "video": self.video, "duration": self.duration,
                "elapsed": round(self.finished - self.live.started, 1) if self.live and self.finished else None}
        (self.dir / "job.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def check(self) -> None:
        if self.cancel_requested:
            raise Cancelled()


class Manager:
    def __init__(self):
        self.jobs: dict[str, Job] = {}
        self.order: list[str] = []
        self.queue: collections.deque[str] = collections.deque()
        self.cv = threading.Condition()
        self.rates = eta.Rates(settings.HOME / "stats.json")
        threading.Thread(target=self._worker, daemon=True, name="jobs").start()

    # ------------------------------------------------------------------ API
    def estimate(self, form: dict) -> dict:
        form = clean_form(form)
        s = sp.parse(form["script"])
        w, h = size_for(form["ratio"], form["quality"])
        cached = [sc for sc in s.scenes if (CACHE / f"{voice_key(form, sc.text)}.wav").exists()]
        gpu = settings.encoder() == "h264_nvenc"
        ai = form["visuals"] == "ai" and bool(visuals.claude_exe())
        par = settings.claude_parallel()
        chs = visuals.chapters([len(sc.sentences) for sc in s.scenes], par)
        counts = [len(sc.sentences) for sc in s.scenes]
        plan = self.rates.plan(engine=form["engine"], chars=s.chars, scenes=len(s.scenes),
                               cached_chars=sum(sc.chars for sc in cached), cached_scenes=len(cached),
                               pace=form["pace"], title=bool(s.title), style=form["style"], width=w, height=h,
                               fps=form["fps"], gpu=gpu, ai=ai,
                               sentences=sum(counts), chapters=[sum(counts[a:b]) for a, b in chs], parallel=par)
        plan.update(scenes=len(s.scenes), words=s.words, chars=s.chars, title=s.title, width=w, height=h,
                    cached_scenes=len(cached), chapters=len(chs), agents=min(par, len(chs)) if ai else 0)
        return plan

    def submit(self, form: dict) -> Job:
        form = clean_form(form)
        data = settings.load()
        s = sp.parse(form["script"])
        if not s.scenes:
            raise ValueError("The script is empty. Write what the voice should say.")
        if form["engine"] == "sarvam" and not settings.sarvam_key(data):
            raise ValueError("Sarvam needs an API key: open Settings and paste it, or pick a local voice.")
        if not settings.ffmpeg(data):
            raise ValueError("FFmpeg was not found. Install it (winget install Gyan.FFmpeg) or set its path in Settings.")
        out_root = Path(data["output_dir"])
        job = Job(form, out_root)
        job.estimate = self.estimate(form)
        with self.cv:
            self.jobs[job.id] = job
            self.order.append(job.id)
            self.queue.append(job.id)
            self.cv.notify()
        return job

    def cancel(self, job_id: str) -> bool:
        job = self.jobs.get(job_id)
        if not job or job.status not in ("queued", "running"):
            return False
        job.cancel_requested = True
        if job.status == "queued":
            with self.cv:
                if job_id in self.queue:
                    self.queue.remove(job_id)
            job.status, job.detail = "cancelled", "Cancelled before it started"
        else:
            for proc in [job.proc, *list(job.procs)]:
                if proc and proc.poll() is None:
                    proc._studio_cancelled = True  # type: ignore[attr-defined]
                    _kill_tree(proc)
        return True

    def list(self) -> list[dict]:
        return [self.jobs[i].snapshot() for i in reversed(self.order)]

    # ------------------------------------------------------------------ worker
    def _worker(self) -> None:
        while True:
            with self.cv:
                while not self.queue:
                    self.cv.wait()
                job = self.jobs[self.queue.popleft()]
            if job.cancel_requested:
                continue
            self._run(job)

    def _run(self, job: Job) -> None:
        job.status = "running"
        job.dir.mkdir(parents=True, exist_ok=True)
        (job.dir / "script.txt").write_text(job.form["script"], encoding="utf-8")
        job.live = eta.Live(job.estimate["stages"])
        data = settings.load()
        try:
            job.say(f"Started: {len(job.script.scenes)} scenes, {job.script.words} words, "
                    f"{job.width}x{job.height} {job.form['ratio']} at {job.form['fps']} fps, style {job.form['style']}")
            wavs = self._voice(job, data)
            job.live.enter("timing")
            plan = self._timing(job, wavs, data)
            job.live.enter("visuals")
            self._visuals(job, plan, data)
            job.live.enter("render")
            self._render(job, plan, data)
            job.live.enter("finish")
            self._finish(job, data)
            job.status, job.detail = "done", "Your video is ready"
            job.say(f"Done: {job.video}")
        except Cancelled:
            job.status, job.detail = "cancelled", "Cancelled"
            job.say("Cancelled.")
        except (sarvam.SarvamError, local.LocalVoiceError, ValueError, RuntimeError) as e:
            if job.cancel_requested:
                job.status, job.detail = "cancelled", "Cancelled"
            else:
                job.status, job.error, job.detail = "failed", str(e), "Stopped"
                job.say(f"Failed: {e}")
        except Exception as e:  # a bug: keep the trace in the log
            job.status, job.error, job.detail = "failed", f"{type(e).__name__}: {e}", "Stopped by an error"
            job.say(traceback.format_exc())
        finally:
            job.finished = time.time()
            job.proc = None
            try:
                job.record()
            except OSError:
                pass

    # ------------------------------------------------------------------ stages
    def _voice(self, job: Job, data: dict) -> list[Path]:
        form, scenes = job.form, job.script.scenes
        CACHE.mkdir(parents=True, exist_ok=True)
        vdir = job.dir / "voice"
        vdir.mkdir(exist_ok=True)
        wavs, todo = [], []
        for i, sc in enumerate(scenes):
            key = voice_key(form, sc.text)
            cached = CACHE / f"{key}.wav"
            wavs.append(cached)
            if not cached.exists():
                todo.append({"id": f"s{i + 1:02d}", "say": sc.text, "key": key, "chars": sc.chars})
        total_chars = sum(t["chars"] for t in todo) or 1
        if len(todo) < len(scenes):
            job.say(f"Voice: {len(scenes) - len(todo)} of {len(scenes)} scenes reused from the cache")
        if not todo:
            job.live.progress(1.0)
            return wavs
        job.detail = f"Voicing {len(todo)} scene{'s' if len(todo) != 1 else ''}"
        t0 = time.time()
        done_chars = 0

        first: list = []

        def scene_done(sid: str, seconds: float) -> None:
            nonlocal done_chars
            item = next((t for t in todo if t["id"] == sid), None)
            if not item:
                return
            src = vdir / f"{sid}.wav"
            if src.exists():
                shutil.copyfile(src, CACHE / f"{item['key']}.wav")
            if not first:
                first.append((time.time() - t0, item["chars"]))
            done_chars += item["chars"]
            partial[0] = 0.0
            job.live.progress(done_chars / total_chars)
            job.detail = f"Voiced {sid} ({seconds:.1f} s of audio)"
            job.say(job.detail)

        partial = [0.0]

        def take_done() -> None:
            """A Parler take finished: count it as part of the scene in hand (a take is ~1/2 of a scene's work
            when it passes, less when it has to be retried), never reaching the scene's end."""
            nxt = next((t for t in todo if not (CACHE / f"{t['key']}.wav").exists()), None)
            if not nxt:
                return
            partial[0] = min(0.9, partial[0] + (1 - partial[0]) * 0.45)
            job.live.progress((done_chars + partial[0] * nxt["chars"]) / total_chars)
            job.detail = f"Parler is voicing {nxt['id']} (take done, checking it)"

        def register(proc):
            job.proc = proc
            if job.cancel_requested:
                _kill_tree(proc)

        if form["engine"] == "sarvam":
            key = settings.sarvam_key(data)
            for item in todo:
                job.check()
                job.detail = f"Sarvam is voicing {item['id']}"
                out = vdir / f"{item['id']}.wav"
                sarvam.synth(item["say"], out, key=key, model=form["model"], speaker=form["voice"],
                             language=form["language"], pace=form["pace"])
                scene_done(item["id"], au_duration_safe(out))
        else:
            log = job.dir / "job.log"
            se_dir = Path(data["speech_engine_dir"])
            use_direct = form["engine"] == "kokoro" and not form["voice"].startswith("h")
            if form["engine"] == "kokoro" and not use_direct and not (se_dir / "venv").exists():
                use_direct = bool(settings.engine_python())
            kwargs = dict(on_scene=scene_done, on_log=lambda s: job.log.append(s), register=register, log=log)
            if use_direct:
                job.detail = "Loading Kokoro"
                local.kokoro_direct(todo, vdir, voice=form["voice"], pace=form["pace"],
                                    engine_python=settings.engine_python(), **kwargs)
            else:
                job.detail = {"kokoro": "Loading Kokoro", "parler": "Loading Indic Parler-TTS (GPU)",
                              "indictts": "Loading Indic-TTS"}[form["engine"]]
                local.speech_engine(todo, vdir, engine=form["engine"], voice=form["voice"], pace=form["pace"],
                                    se_dir=se_dir, on_take=take_done if form["engine"] == "parler" else None,
                                    **kwargs)
            for item in todo:  # make sure every scene reached the cache even if its line was missed
                src, dst = vdir / f"{item['id']}.wav", CACHE / f"{item['key']}.wav"
                if src.exists() and not dst.exists():
                    shutil.copyfile(src, dst)
        job.check()
        missing = [t["id"] for t in todo if not (CACHE / f"{t['key']}.wav").exists()]
        if missing:
            raise RuntimeError(f"No audio came back for {', '.join(missing)}.")
        job._voice_stats = (sum(t["chars"] for t in todo), len(todo), time.time() - t0)  # type: ignore[attr-defined]
        if first and form["engine"] != "sarvam":
            self.rates.learn_startup(form["engine"], *first[0])
        return wavs

    def _timing(self, job: Job, wavs: list[Path], data: dict) -> dict:
        ff = settings.ffmpeg(data)
        adir = job.dir / "audio"
        adir.mkdir(exist_ok=True)
        norm, durations, gaps = [], [], []
        job.detail = "Lining the captions up with the voice"
        for i, src in enumerate(wavs):
            job.check()
            dst = adir / f"s{i + 1:02d}.wav"
            au.normalise(ff, src, dst)
            samples = au.read(dst)
            durations.append(len(samples) / au.RATE)
            gaps.append(au.pauses(au.loudness(samples)))
            norm.append(dst)
            job.live.progress((i + 1) / len(wavs))
        track = job.dir / "audio" / "narration.wav"
        seconds = timeline.assemble(norm, bool(job.title), track)
        plan = timeline.build([s.__dict__ for s in job.script.scenes], durations, gaps, job.title)
        plan["duration"] = round(seconds, 3)
        f = job.form
        out = job.dir / f"{job.slug}-{f['ratio'].replace(':', 'x')}.mp4"
        plan.update(width=job.width, height=job.height, fps=f["fps"], style=f["style"], palette=f["palette"],
                    font=f["font"], title=job.title, handle=f["handle"], audio=str(track), output=str(out),
                    encoder=settings.encoder(data), ffmpeg=ff, log=str(job.dir / "job.log"))
        job.encoder = plan["encoder"]
        (job.dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        job.duration = seconds
        job.say(f"Narration {seconds:.1f} s; captions timed to {sum(len(s['sentences']) for s in plan['scenes'])} sentences")
        stats = getattr(job, "_voice_stats", None)
        if stats and stats[1]:
            voiced = sum(durations[i] for i in range(len(wavs)))
            self.rates.learn_voice(f["engine"], stats[0], stats[1], stats[2], voiced * stats[0] / max(1, job.script.chars), f["pace"])
        job.live.set_estimate("render", self.rates.render_seconds(f["style"], job.width, job.height, f["fps"], seconds,
                                                                  gpu=job.encoder == "h264_nvenc"))
        return plan

    def _visuals(self, job: Job, plan: dict, data: dict) -> None:
        """AI scenes: Claude writes the page (studio/visuals.py). On any failure the video is still made, with the
        chosen text style, and the log says why."""
        if job.form["visuals"] != "ai":
            job.live.progress(1.0)
            return
        job.detail = "Claude is planning the visuals"
        lock = threading.Lock()

        def log(text: str) -> None:
            job.detail = text
            job.say(text)

        def register(proc):
            with lock:
                job.procs = [p for p in job.procs if p.poll() is None] + [proc]
            if job.cancel_requested:
                _kill_tree(proc)

        try:
            # Claude's tool calls say nothing about how much is left (it may check its frames 3 times or 8), so
            # the ETA counts down from the learnt visuals time instead of treating them as progress
            res = visuals.build(job.dir, plan, job.form, job.title, on_log=log, on_progress=lambda f: None,
                                register=register, cancelled=lambda: job.cancel_requested)
        except visuals.VisualsError as e:
            job.check()
            job.say(f"AI visuals failed, using the {job.form['style']} style instead: {e}")
            return
        finally:
            job.procs = []
        job.check()
        pages = res["pages"]
        plan["visuals"] = pages[0]["index"]
        plan["pages"] = pages
        (job.dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        for ch in res["chapters"]:  # each chapter's own time, as it ran beside the others
            if not ch["cached"] and not ch["fallback"] and ch["seconds"] > 20:
                self.rates.learn_visuals(ch["sentences"], ch["seconds"])
        fell = sum(ch["fallback"] for ch in res["chapters"])
        if fell:
            job.say(f"{fell} of {len(pages)} chapters show headings only (Claude could not draw them)")
        job.live.set_estimate("render", self.rates.render_seconds("html", job.width, job.height, job.form["fps"],
                                                                  plan["duration"], gpu=job.encoder == "h264_nvenc"))

    def _render(self, job: Job, plan: dict, data: dict) -> None:
        job.check()
        frames = 0
        job.detail = "Drawing the frames"
        cmd = [settings.app_python(), "-m", "studio.render", str(job.dir / "plan.json")]
        env = {**os.environ, "PYTHONUTF8": "1"}
        env.pop("QT_QPA_PLATFORM", None)
        t0 = time.time()
        proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", env=env, creationflags=_NO_WINDOW)
        job.proc = proc
        last_err = []
        for line in proc.stdout:
            line = line.strip()
            if line.startswith("@@PROGRESS"):
                _, i, n = line.split()
                frames = int(n)
                job.live.progress(int(i) / int(n))
                job.detail = f"Rendering frame {i} of {n}"
            elif line.startswith("@@ERROR"):
                last_err.append(line[8:])
            elif line.startswith("@@NOTE"):
                job.say(line[7:])
                if "x264" in line and "redoing" in line:
                    job.encoder = "libx264"
            elif line and not line.startswith("@@"):
                last_err = (last_err + [line])[-8:]
                job.log.append(line)
        code = proc.wait()
        job.check()
        if code != 0:
            raise RuntimeError("Rendering failed:\n" + "\n".join(last_err[-6:]))
        self.rates.learn_render("html" if plan.get("visuals") else job.form["style"], job.width, job.height, frames,
                                time.time() - t0,
                                gpu=job.encoder == "h264_nvenc")
        self.rates.save()
        job.video = plan["output"]

    def _finish(self, job: Job, data: dict) -> None:
        job.detail = "Making the thumbnail"
        ff = settings.ffmpeg(data)
        at = min(max(job.duration * 0.3, 0.5), 8.0)
        try:  # a moment mid-sentence in the first scene, so the thumbnail shows words, not a gap
            plan = json.loads((job.dir / "plan.json").read_text(encoding="utf-8"))
            se = plan["scenes"][0]["sentences"][0]
            at = se["start"] + 0.7 * (se["end"] - se["start"])
        except (OSError, ValueError, KeyError, IndexError):
            pass
        subprocess.run([ff, "-y", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", job.video, "-frames:v", "1",
                        "-vf", "scale='if(gt(iw,ih),640,-2)':'if(gt(iw,ih),-2,640)'", str(job.dir / "thumb.jpg")],
                       capture_output=True, creationflags=_NO_WINDOW)
        job.live.progress(1.0)


def au_duration_safe(path: Path) -> float:
    try:
        return au.duration(path)
    except Exception:  # Sarvam WAVs can carry a streaming header with no length: the time is only for the log
        return 0.0


def _kill_tree(proc: subprocess.Popen) -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=_NO_WINDOW)
    else:  # pragma: no cover
        proc.kill()


def library(out_root: Path, limit: int = 60) -> list[dict]:
    """Finished videos in the output folder, newest first."""
    items = []
    if not out_root.exists():
        return items
    for f in sorted(out_root.glob("*/job.json"), reverse=True)[: limit * 2]:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("status") != "done" or not d.get("video") or not Path(d["video"]).exists():
            continue
        items.append({"id": d["id"], "name": d.get("name", ""), "ratio": d["form"]["ratio"],
                      "style": d["form"]["style"], "engine": d["form"]["engine"], "voice": d["form"]["voice"],
                      "duration": d.get("duration", 0), "created": d.get("created", 0), "folder": str(f.parent),
                      "video": d["video"], "thumb": (f.parent / "thumb.jpg").exists(), "elapsed": d.get("elapsed"),
                      "width": d.get("width"), "height": d.get("height"), "script": None})
        if len(items) >= limit:
            break
    return items
