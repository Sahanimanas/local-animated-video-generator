"""The job queue. One job runs at a time (the GPU and CPU are shared); the rest wait in order.

A job: parse the script -> voice every scene (cached by text + voice, so a re-render in another ratio or
style costs no voice time; Sarvam voices several scenes at once) -> normalise the audio and time the captions
-> render the frames with the narration -> a thumbnail.

With AI scenes the stages overlap, chapter by chapter (_pipeline): a chapter is drawn by a Claude agent as soon
as its scenes are voiced, and recorded by the headless browsers as soon as it is drawn and the whole narration is
timed, so the job takes about as long as its slowest stage instead of the sum of all of them. Each job lives in its
own folder under the output folder:

    <output>/<yyyymmdd-hhmmss>-<slug>-<ratio>/
        script.txt  job.json  voice/  audio/  plan.json  job.log  <slug>.mp4  thumb.jpg
"""
from __future__ import annotations

import collections
import hashlib
import json
import math
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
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
    # ai: Claude draws the explanation (studio/visuals.py), filling in templates for long videos |
    # templates: always fill in templates (fastest AI scenes) | style: the text styles only
    "visuals": "ai",
}
FPS = (24, 25, 30, 60)
PIECE_FRAMES = 1200  # AI scenes: a chapter is recorded in pieces of at most this many frames, by several browsers
FONTS = ["Segoe UI", "Nirmala UI", "Bahnschrift", "Arial"]


class Cancelled(Exception):
    pass


def clean_form(form: dict) -> dict:
    f = {**FORM_DEFAULTS, **{k: v for k, v in form.items() if k in FORM_DEFAULTS}}
    f["ratio"] = f["ratio"] if f["ratio"] in RATIOS else "9:16"
    f["quality"] = 720 if int(f["quality"]) == 720 else 1080
    f["fps"] = int(f["fps"]) if int(f["fps"]) in FPS else 30
    f["style"] = f["style"] if f["style"] in STYLES else "kinetic"
    f["palette"] = f["palette"] if f["palette"] in PALETTES else "aurora"
    f["font"] = f["font"] if f["font"] in FONTS else "Segoe UI"
    f["engine"] = f["engine"] if f["engine"] in ("sarvam", "kokoro", "parler", "indictts") else "sarvam"
    f["pace"] = min(2.0, max(0.5, float(f["pace"])))
    f["handle"] = str(f["handle"])[:60]
    f["name"] = str(f["name"])[:80]
    f["visuals"] = f["visuals"] if f["visuals"] in ("ai", "templates") else "style"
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
        data = settings.load()
        gpu = settings.encoder(data) == "h264_nvenc"
        ai = form["visuals"] != "style" and bool(visuals.claude_exe(data))
        par = settings.claude_parallel(data)
        mode, chs, secs = self._chapters(form, s, data)
        counts = [len(sc.sentences) for sc in s.scenes]
        plan = self.rates.plan(engine=form["engine"], chars=s.chars, scenes=len(s.scenes),
                               cached_chars=sum(sc.chars for sc in cached), cached_scenes=len(cached),
                               pace=form["pace"], title=bool(s.title), style=form["style"], width=w, height=h,
                               fps=form["fps"], gpu=gpu, ai=ai, mode=mode,
                               sentences=sum(counts), chapters=[sum(counts[a:b]) for a, b in chs], parallel=par,
                               chapter_audio=[sum(secs[a:b]) for a, b in chs],
                               voice_parallel=settings.sarvam_parallel(data) if form["engine"] == "sarvam" else 1)
        plan.update(scenes=len(s.scenes), words=s.words, chars=s.chars, title=s.title, width=w, height=h,
                    cached_scenes=len(cached), chapters=len(chs) if ai else 0, agents=min(par, len(chs)) if ai else 0,
                    mode=mode if ai else "")
        return plan

    def _chapters(self, form: dict, s: sp.Script, data: dict) -> tuple[str, list[tuple[int, int]], list[float]]:
        """AI scenes: the drawing mode and the chapters, from the script before it is voiced (scene lengths are
        estimated from their characters), so the estimate and the job cut the video the same way."""
        secs = [self.rates.scene_seconds(form["engine"], sc.chars, form["pace"]) for sc in s.scenes]
        mode = visuals.mode_for(form["visuals"], sum(secs), data)
        chs = visuals.plan_chapters(mode, [len(sc.sentences) for sc in s.scenes], secs, settings.claude_parallel(data))
        return mode, chs, secs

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
            ai = job.form["visuals"] != "style"
            if ai and not visuals.claude_exe(data):
                job.say(f"AI scenes need the claude CLI (Settings); using the {job.form['style']} style instead")
                ai = False
            plan = self._pipeline(job, data) if ai else None
            if plan is None:  # the text styles (or AI scenes that could not be drawn at all)
                if job.live.stage == "voice":
                    wavs = self._voice(job, data)
                    job.live.enter("timing")
                    plan = self._timing(job, wavs, data)
                else:
                    plan = json.loads((job.dir / "plan.json").read_text(encoding="utf-8"))
                job.live.enter("visuals")
                job.live.progress(1.0)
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
    def _voice(self, job: Job, data: dict, on_ready=None, stopped=lambda: False) -> list[Path]:
        """Voice every scene not in the cache. on_ready(i) is called (from any thread) as soon as scene i's audio is
        in the cache, cached scenes first. Sarvam voices settings.sarvam_parallel() scenes at once."""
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
                todo.append({"id": f"s{i + 1:02d}", "i": i, "say": sc.text, "key": key, "chars": sc.chars})
            elif on_ready:
                on_ready(i)
        total_chars = sum(t["chars"] for t in todo) or 1
        if len(todo) < len(scenes):
            job.say(f"Voice: {len(scenes) - len(todo)} of {len(scenes)} scenes reused from the cache")
        if not todo:
            job.live.progress(1.0)
            return wavs
        job.detail = f"Voicing {len(todo)} scene{'s' if len(todo) != 1 else ''}"
        t0 = time.time()
        done_chars = 0
        lock = threading.Lock()
        first: list = []
        partial = [0.0]

        def scene_done(sid: str, seconds: float) -> None:
            nonlocal done_chars
            item = next((t for t in todo if t["id"] == sid), None)
            if not item:
                return
            src = vdir / f"{sid}.wav"
            with lock:
                if src.exists():
                    shutil.copyfile(src, CACHE / f"{item['key']}.wav")
                if not first:
                    first.append((time.time() - t0, item["chars"]))
                done_chars += item["chars"]
                partial[0] = 0.0
                job.live.progress(done_chars / total_chars)
                job.detail = f"Voiced {sid} ({seconds:.1f} s of audio)"
                job.say(job.detail)
            if on_ready and (CACHE / f"{item['key']}.wav").exists():
                on_ready(item["i"])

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
            if job.cancel_requested or stopped():
                _kill_tree(proc)

        par = 1
        if form["engine"] == "sarvam":
            key = settings.sarvam_key(data)
            par = min(settings.sarvam_parallel(data), len(todo))
            failed: list[BaseException] = []

            def one(item: dict) -> None:
                if failed or job.cancel_requested or stopped():
                    return
                try:
                    out = vdir / f"{item['id']}.wav"
                    sarvam.synth(item["say"], out, key=key, model=form["model"], speaker=form["voice"],
                                 language=form["language"], pace=form["pace"])
                    scene_done(item["id"], au_duration_safe(out))
                except BaseException as e:  # the first error stops the scenes not started yet
                    failed.append(e)

            job.detail = f"Sarvam is voicing {len(todo)} scenes, {par} at a time" if par > 1 else "Sarvam is voicing"
            with ThreadPoolExecutor(max_workers=par, thread_name_prefix="sarvam") as ex:
                list(ex.map(one, todo))  # in script order, so the first chapters are ready first
            if failed:
                raise failed[0]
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
                    if on_ready:
                        on_ready(item["i"])
        job.check()
        missing = [t["id"] for t in todo if not (CACHE / f"{t['key']}.wav").exists()]
        if missing:
            raise RuntimeError(f"No audio came back for {', '.join(missing)}.")
        job._voice_stats = (sum(t["chars"] for t in todo), len(todo), time.time() - t0, par)  # type: ignore[attr-defined]
        if first and form["engine"] != "sarvam":
            self.rates.learn_startup(form["engine"], *first[0])
        return wavs

    def _normalise(self, job: Job, i: int, src: Path, ff: str) -> tuple[Path, float, list]:
        """Scene i's audio at the narration's loudness and rate: (file, seconds, pauses)."""
        adir = job.dir / "audio"
        adir.mkdir(exist_ok=True)
        dst = adir / f"s{i + 1:02d}.wav"
        au.normalise(ff, src, dst)
        samples = au.read(dst)
        return dst, len(samples) / au.RATE, au.pauses(au.loudness(samples))

    def _timing(self, job: Job, wavs: list[Path], data: dict) -> dict:
        ff = settings.ffmpeg(data)
        norm, durations, gaps = [], [], []
        job.detail = "Lining the captions up with the voice"
        for i, src in enumerate(wavs):
            job.check()
            dst, dur, gp = self._normalise(job, i, src, ff)
            norm.append(dst)
            durations.append(dur)
            gaps.append(gp)
            job.live.progress((i + 1) / len(wavs))
        return self._plan(job, norm, durations, gaps, data)

    def _plan(self, job: Job, norm: list[Path], durations: list[float], gaps: list, data: dict) -> dict:
        """The narration track and the render plan (plan.json) from every scene's normalised audio."""
        track = job.dir / "audio" / "narration.wav"
        seconds = timeline.assemble(norm, bool(job.title), track)
        plan = timeline.build([s.__dict__ for s in job.script.scenes], durations, gaps, job.title)
        plan["duration"] = round(seconds, 3)
        f = job.form
        out = job.dir / f"{job.slug}-{f['ratio'].replace(':', 'x')}.mp4"
        plan.update(width=job.width, height=job.height, fps=f["fps"], style=f["style"], palette=f["palette"],
                    font=f["font"], title=job.title, handle=f["handle"], audio=str(track), output=str(out),
                    encoder=settings.encoder(data), ffmpeg=settings.ffmpeg(data), log=str(job.dir / "job.log"))
        job.encoder = plan["encoder"]
        (job.dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        job.duration = seconds
        job.say(f"Narration {seconds:.1f} s; captions timed to {sum(len(s['sentences']) for s in plan['scenes'])} sentences")
        stats = getattr(job, "_voice_stats", None)
        if stats and stats[1]:
            voiced = sum(durations)
            self.rates.learn_voice(f["engine"], stats[0], stats[1], stats[2], voiced * stats[0] / max(1, job.script.chars),
                                   f["pace"], parallel=stats[3])
        job.live.set_estimate("render", self.rates.render_seconds(f["style"], job.width, job.height, f["fps"], seconds,
                                                                  gpu=job.encoder == "h264_nvenc"))
        return plan

    def _pipeline(self, job: Job, data: dict) -> dict | None:
        """AI scenes, chapter by chapter, with the stages overlapping:

            voice (a thread; Sarvam several scenes at once)  ->  each scene normalised as soon as it and the ones
            before it are voiced  ->  chapter k drawn by the first free Claude agent as soon as its scenes are timed
            (its page gets the timing so far; the rest of the video is not needed to draw it)  ->  once the whole
            narration is timed (plan.json), every drawn chapter is recorded in pieces by several headless browsers
            ->  the pieces joined in order with the narration.

        Returns the plan with the video made, or None when Claude could not draw any chapter (the caller renders
        the text style from plan.json). A chapter whose page breaks while recording gets heading cards instead."""
        form, scenes = job.form, job.script.scenes
        ff = settings.ffmpeg(data)
        mode, chs, est = self._chapters(form, job.script, data)
        par = settings.claude_parallel(data)
        agents = min(par, len(chs))
        n, nch = len(scenes), len(chs)
        job.say(f"AI scenes, {'templates filled in by Claude' if mode == 'templates' else 'drawn freely by Claude'}: "
                f"{nch} chapter{'s' if nch > 1 else ''}, {agents} Claude agent{'s' if agents > 1 else ''} at a time. "
                "Each chapter is drawn as soon as it is voiced and recorded as soon as it is drawn "
                "(Claude's output: visuals/chNN/claude.log)")
        vdir = job.dir / "visuals"
        system = visuals._system_prompt() if mode == "free" else ""
        outline = [(sc.heading or " ".join(sc.text.split()[:12]))[:90] for sc in scenes]
        events: queue.Queue = queue.Queue()
        stop = threading.Event()
        lock = threading.Lock()
        stopped = lambda: job.cancel_requested or stop.is_set()  # noqa: E731

        def register(proc):
            with lock:
                job.procs = [p for p in job.procs if p.poll() is None] + [proc]
            if stopped():
                _kill_tree(proc)

        def voice() -> None:
            try:
                events.put(("voice_done", self._voice(job, data, lambda i: events.put(("voiced", i)), stopped)))
            except BaseException as e:  # noqa: BLE001 - handed to the coordinator, which raises it
                events.put(("voice_failed", e))

        def draw(k: int, partial: dict) -> None:
            try:
                r = visuals.draw_chapter(vdir, partial, form, job.title, chs, k, data, mode=mode, system=system,
                                         on_log=job.say, register=register, cancelled=stopped)
                events.put(("drawn", k, r))
            except BaseException as e:  # noqa: BLE001
                events.put(("draw_failed", k, e))

        wav = [CACHE / f"{voice_key(form, sc.text)}.wav" for sc in scenes]
        voiced: set[int] = set()
        norm: list[Path] = []
        durs: list[float] = []
        gaps: list = []
        drawing = [False] * nch
        drawn: list[dict | None] = [None] * nch
        plan: dict | None = None
        voice_over = False
        pool = ThreadPoolExecutor(max_workers=agents, thread_name_prefix="claude")
        rec = _Recorder(self, job, vdir, chs, register, stopped, events)
        threading.Thread(target=voice, daemon=True, name="voice").start()
        job.detail = "Voicing the first chapter"
        try:
            while True:
                try:
                    ev = events.get(timeout=0.5)
                except queue.Empty:
                    ev = None
                job.check()
                if ev:
                    kind = ev[0]
                    if kind == "voiced":
                        voiced.add(ev[1])
                    elif kind == "voice_done":
                        voice_over = True
                        voiced.update(range(n))
                    elif kind in ("voice_failed", "draw_failed"):
                        raise ev[-1]
                    elif kind == "drawn":
                        drawn[ev[1]] = ev[2]
                        done = sum(d is not None for d in drawn)
                        if nch > 1:
                            job.say(f"Chapters drawn: {done} of {nch}")
                        if job.live.stage == "visuals":
                            job.live.progress(done / nch)
                    elif kind == "piece":
                        rec.finished(*ev[1:])
                # scenes voiced in order -> normalised -> chapters whose scenes are all timed start drawing
                while len(norm) < n and len(norm) in voiced:
                    i = len(norm)
                    dst, dur, gp = self._normalise(job, i, wav[i], ff)
                    norm.append(dst)
                    durs.append(dur)
                    gaps.append(gp)
                for k, (a, b) in enumerate(chs):
                    if not drawing[k] and len(norm) >= b:
                        drawing[k] = True
                        pool.submit(draw, k, self._partial(job, mode, b, durs, gaps, est, outline))
                        if job.live.stage == "voice":
                            job.detail = f"Voicing; Claude is drawing chapter {k + 1} of {nch}"
                # the whole narration timed: plan.json, and the recorders can start
                if plan is None and voice_over and len(norm) == n:
                    job.live.enter("timing")
                    job.detail = "Joining the narration"
                    plan = self._plan(job, norm, durs, gaps, data)
                    t_full = visuals.timing({**plan, **self._look(mode)}, form, job.title)
                    plan["pages"] = [{"index": str(visuals.chapter_dir(vdir, k) / "index.html"),
                                      "start": visuals.chapter_info(t_full, chs, k)["start"]} for k in range(nch)]
                    plan["visuals"] = plan["pages"][0]["index"]
                    (job.dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
                    rec.start(plan, t_full, mode)
                    job.live.enter("visuals")
                    job.live.progress(sum(d is not None for d in drawn) / nch)
                if plan is None:
                    continue
                # Claude could not draw any chapter: the text style instead (nothing has been recorded yet)
                if all(d is not None for d in drawn) and all(d["fallback"] for d in drawn):
                    job.say(f"Claude could not draw any chapter (see visuals/ch01/claude.log); "
                            f"using the {form['style']} style instead")
                    for key in ("pages", "visuals"):
                        plan.pop(key, None)
                    (job.dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
                    return None
                # record what is drawn, once at least one chapter is really Claude's (or all are known)
                if any(d and not d["fallback"] for d in drawn) or all(d is not None for d in drawn):
                    for k in range(nch):
                        if drawn[k] is not None:
                            rec.add(k, drawn[k])
                rec.pump()
                if all(d is not None for d in drawn):
                    if job.live.stage == "visuals":
                        job.live.enter("render")
                        rec.mark()
                    job.live.progress(rec.progress())
                    job.detail = f"Recording frame {rec.frames_done()} of {rec.total}"
                elif job.live.stage == "visuals":
                    job.live.set_estimate("render", rec.estimate_after(drawn))
                    job.detail = (f"Claude is drawing: {sum(d is not None for d in drawn)} of {nch} chapters done; "
                                  f"recorded {rec.frames_done()} of {rec.total} frames")
                if rec.complete():
                    break
            job.detail = "Joining the chapters and the narration"
            rec.join()
        finally:
            stop.set()
            pool.shutdown(wait=False, cancel_futures=True)
            for p in [job.proc, *list(job.procs)]:
                if p and p.poll() is None:
                    _kill_tree(p)
            job.procs = []
        for d in drawn:  # each chapter's own time, as it ran beside the others
            if d and not d["cached"] and not d["fallback"] and d["seconds"] > 10:
                (self.rates.learn_templates if d["mode"] == "templates" else self.rates.learn_visuals)(
                    d["sentences"], d["seconds"])
        fell = sum(1 for d in drawn if d and d["fallback"])
        if fell:
            job.say(f"{fell} of {nch} chapters show headings only (Claude could not draw them)")
        rec.learn()
        self.rates.save()
        job.video = plan["output"]
        return plan

    @staticmethod
    def _look(mode: str) -> dict:
        """TIMING extras for the pages: the presenter's idle motion (breathing, blinking, lips), the camera drift and
        the progress bar step at AMBIENT_FPS, so frames between steps are identical and recorded once (measured:
        18-30% less recording; without it nearly every frame differs)."""
        return {"ambient_fps": visuals.AMBIENT_FPS}

    def _partial(self, job: Job, mode: str, b: int, durs: list[float], gaps: list, est: list[float],
                 outline: list[str]) -> dict:
        """The plan a chapter is drawn from while the rest is still being voiced: scenes 0..b-1 timed, the duration
        provisional (at least past them), an outline of the whole video for context."""
        tl = timeline.build([s.__dict__ for s in job.script.scenes[:b]], durs[:b], gaps[:b], job.title)
        guess = tl["duration"] + sum(est[b:]) + timeline.SCENE_GAP_S * (len(est) - b)
        return {"width": job.width, "height": job.height, "fps": job.form["fps"], "duration": round(guess, 3),
                "title_end": tl["title_end"], "scenes": tl["scenes"], "outline": outline, **self._look(mode)}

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


class _Recorder:
    """The recording side of Manager._pipeline: every drawn chapter is cut into pieces of at most PIECE_FRAMES
    frames, recorded by up to browser_workers() headless browsers at once (`python -m studio.render plan.json
    --segment A B out encoder`, one process each), and the pieces are joined in order with the narration.

    A piece whose page breaks turns its chapter into heading cards (visuals.use_fallback) and records it again;
    an NVENC failure records everything again with x264 (segments from two encoders are never joined); any other
    failure gets one retry. Runs on the pipeline's thread; each piece's process is watched by its own thread,
    which reports back through the pipeline's event queue."""

    def __init__(self, mgr: Manager, job: Job, vdir: Path, chs: list, register, stopped, events: queue.Queue):
        self.mgr, self.job, self.vdir, self.chs = mgr, job, vdir, chs
        self.register, self.stopped, self.events = register, stopped, events
        self.pieces: list[dict] = []
        self.queued: dict[int, dict] = {}  # chapter -> its result from draw_chapter
        self.running = 0
        self.total = 0
        self.base = 0
        self.busy = 0.0
        self.captured = [0, 0]  # screenshots taken, frames written (still frames are recorded once)
        self.started = False

    def start(self, plan: dict, t_full: dict, mode: str) -> None:
        from .render.__main__ import browser_workers, frame_count

        self.plan, self.t_full, self.mode = plan, t_full, mode
        self.plan_path = str(self.job.dir / "plan.json")
        self.fps = int(plan["fps"])
        self.total = frame_count(plan)
        self.workers = browser_workers(self.total)
        self.encoder = plan.get("encoder", "libx264")
        self.work = Path(plan["output"]).with_name("_segments")
        self.work.mkdir(exist_ok=True)
        starts = [p["start"] for p in plan["pages"]]
        bounds = [0] + [min(self.total, math.ceil((s - 1e-6) * self.fps)) for s in starts[1:]] + [self.total]
        self.frames = [(bounds[k], bounds[k + 1]) for k in range(len(self.chs))]
        self.key = "html-tpl" if mode == "templates" else "html"
        self.started = True
        self.job.say(f"Recording: {self.total} frames, up to {self.workers} browsers at once, encoder {self.encoder}")

    # ------------------------------------------------------------------ queue
    def add(self, k: int, drawn: dict) -> None:
        if k in self.queued:
            return
        self.queued[k] = drawn
        visuals.write_timing(visuals.chapter_dir(self.vdir, k), self.t_full)  # the whole video's timing
        a, b = self.frames[k]
        m = max(1, math.ceil((b - a) / PIECE_FRAMES))
        for j in range(m):
            lo, hi = a + round((b - a) * j / m), a + round((b - a) * (j + 1) / m)
            if hi > lo:
                self.pieces.append({"k": k, "j": j, "a": lo, "b": hi, "gen": 0, "state": "todo", "done": 0,
                                    "tries": 0, "proc": None,
                                    "out": self.work / f"c{k + 1:02d}p{j + 1:02d}.mp4"})

    def pump(self) -> None:
        todo = sorted((p for p in self.pieces if p["state"] == "todo"), key=lambda p: (p["k"], p["j"]))
        for pc in todo[:max(0, self.workers - self.running)]:
            pc["state"], pc["done"] = "running", 0
            self.running += 1
            threading.Thread(target=self._run, args=(pc, pc["gen"], self.encoder), daemon=True,
                             name=f"rec-c{pc['k'] + 1}p{pc['j'] + 1}").start()

    def _run(self, pc: dict, gen: int, encoder: str) -> None:
        cmd = [settings.app_python(), "-m", "studio.render", self.plan_path, "--segment", str(pc["a"]), str(pc["b"]),
               str(pc["out"]), encoder]
        env = {**os.environ, "PYTHONUTF8": "1"}
        env.pop("QT_QPA_PLATFORM", None)
        t0 = time.time()
        errors: list[str] = []
        code = 1
        try:
            proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                    encoding="utf-8", errors="replace", env=env, creationflags=_NO_WINDOW)
            pc["proc"] = proc
            self.register(proc)
            for line in proc.stdout:
                if line.startswith("@@SEG ") and pc["gen"] == gen:
                    try:
                        pc["done"] = int(line.split()[1])
                    except (IndexError, ValueError):
                        pass
                elif line.startswith("@@ERROR"):
                    errors.append(line[8:].strip())
                elif line.startswith("@@DEDUP ") and pc["gen"] == gen:
                    try:
                        pc["dedup"] = tuple(int(x) for x in line.split()[1:3])
                    except ValueError:
                        pass
            code = proc.wait()
            proc.stdout.close()
        except OSError as e:
            errors.append(f"Recording could not start: {e}")
        self.events.put(("piece", pc, gen, code, errors, time.time() - t0))

    def finished(self, pc: dict, gen: int, code: int, errors: list[str], seconds: float) -> None:
        if gen != pc["gen"]:
            return  # a piece that was stopped and queued again
        self.running -= 1
        if self.stopped():
            pc["state"] = "stopped"
            return
        if code == 0 and pc["out"].exists():
            pc["state"], pc["done"] = "done", pc["b"] - pc["a"]
            self.busy += seconds
            c, f = pc.get("dedup") or (pc["done"], pc["done"])
            self.captured = [self.captured[0] + c, self.captured[1] + f]
            return
        k = pc["k"]
        page = next((e for e in errors if e.startswith("Scene page")), "")
        if page:
            if self.queued[k]["fallback"]:
                raise RuntimeError(f"Recording chapter {k + 1} failed: {page}")
            self.job.say(f"[{k + 1}/{len(self.chs)}] The page broke while recording ({page[:200]}); "
                         "this chapter shows the headings instead")
            visuals.use_fallback(visuals.chapter_dir(self.vdir, k))
            self.queued[k]["fallback"] = True
            self._again([p for p in self.pieces if p["k"] == k])
            return
        if not errors and self.encoder == "h264_nvenc":
            self.job.say("NVENC failed; recording again with x264 on the CPU")
            self.encoder = self.job.encoder = "libx264"
            self._again(self.pieces)
            return
        if pc["tries"] < 1:
            pc["tries"] += 1
            self.job.say(f"Recording frames {pc['a']}-{pc['b']} failed ({'; '.join(errors[-2:])[:200] or f'exit {code}'}); "
                         "trying once more")
            self._again([pc])
            return
        raise RuntimeError("Recording failed: " + ("; ".join(errors[-3:]) or f"exit {code}"))

    def _again(self, pieces: list[dict]) -> None:
        for p in pieces:
            if p["state"] == "running":
                self.running -= 1
                if p["proc"] and p["proc"].poll() is None:
                    _kill_tree(p["proc"])
            p["gen"] += 1
            p["state"], p["done"], p["proc"] = "todo", 0, None
            p["out"].unlink(missing_ok=True)

    # ------------------------------------------------------------------ progress
    def frames_done(self) -> int:
        return sum(p["done"] for p in self.pieces if p["state"] in ("running", "done"))

    def mark(self) -> None:
        """The render stage starts now: its progress counts the frames still to record from here."""
        self.base = self.frames_done()

    def progress(self) -> float:
        left = self.total - self.base
        return 1.0 if left <= 0 else max(0.0, (self.frames_done() - self.base) / left)

    def estimate_after(self, drawn: list) -> float:
        """How long recording will go on once the last chapter is drawn: what is queued and not recorded yet, plus
        about one chapter (the last ones drawn)."""
        r = self.mgr.rates.data["render"]
        gpu = self.encoder == "h264_nvenc"
        rate = r.get(self.key + "@gpu" if gpu else self.key) or r.get(self.key, 0.013)
        undrawn = [b - a for k, (a, b) in enumerate(self.frames) if drawn[k] is None]
        backlog = sum(p["b"] - p["a"] - p["done"] for p in self.pieces if p["state"] != "done")
        frames = backlog + (sum(undrawn) / len(undrawn) if undrawn else 0)
        return self.mgr.rates.data["render_fixed"] + frames * rate * self.job.width * self.job.height / 1e6

    def complete(self) -> bool:
        return self.started and len(self.queued) == len(self.chs) and all(p["state"] == "done" for p in self.pieces)

    def join(self) -> None:
        from .render.__main__ import join

        segs = [p["out"] for p in sorted(self.pieces, key=lambda p: (p["k"], p["j"]))]
        err = join(self.plan, segs, self.total)
        if err:
            raise RuntimeError(err)
        c, f = self.captured
        if f:
            self.job.say(f"Recorded {c} of {f} frames; the other {f - c} were still frames, repeated ({100 * (f - c) / f:.0f}%)")

    def learn(self) -> None:
        """The recorders' rate, as if they had worked without waiting for Claude: their busy time shared by the
        browsers that ran side by side."""
        if self.total and self.busy:
            self.mgr.rates.learn_render(self.key, self.job.width, self.job.height, self.total,
                                        self.mgr.rates.data["render_fixed"] + self.busy / self.workers,
                                        gpu=self.encoder == "h264_nvenc")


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
