"""How long a job will take: an estimate before it starts, and a live one while it runs.

Before: each stage from rates learnt on this PC (stats.json next to the settings), starting from defaults
measured on the target laptop (Ryzen 5 5600H, GTX 1650). During: the running stage blends its prior estimate
with its measured pace (elapsed / fraction done), trusting the measurement more as the stage advances; the
stages still to come keep their estimates, the render one recomputed from the real narration length once
the voice is done. After: the measured times update the rates, so estimates get better with use.
"""
from __future__ import annotations

import json
import math
import threading
import time
from pathlib import Path

DEFAULT_RATES = {
    # seconds per character voiced, fixed seconds (model load / requests), characters spoken per second of audio
    "tts": {
        "sarvam": {"per_char": 0.006, "fixed": 1.0, "per_scene": 0.8, "cps": 14.0},
        "kokoro": {"per_char": 0.03, "fixed": 38.0, "per_scene": 0.3, "cps": 15.0},
        "parler": {"per_char": 0.70, "fixed": 50.0, "per_scene": 5.0, "cps": 12.0},  # GTX 1650: ~40 s a take, up to 4 takes
        "indictts": {"per_char": 0.05, "fixed": 20.0, "per_scene": 0.5, "cps": 13.0},
    },
    # seconds per frame per megapixel, painters in parallel; 1173 frames of kinetic 1080x1920 took 13.6 s with
    # x264 (3 painters) and 10.5 s with NVENC (4 painters); "<style>@gpu" is the NVENC rate
    "render": {"kinetic": 0.0056, "slides": 0.0040, "minimal": 0.0035,
               "kinetic@gpu": 0.0043, "slides@gpu": 0.0031, "minimal@gpu": 0.0027,
               # headless Edge, 4 browsers: 2,621 frames of 1920x1080 in 66 s (~0.012 s/frame/MP)
               # still frames recorded once with the idle motion stepped at 12 a second: ~20% less (measured)
               "html": 0.0105, "html@gpu": 0.0095,
               "html-tpl": 0.0095, "html-tpl@gpu": 0.0085},
    "render_fixed": 1.5,
    # AI scenes: Claude writing and checking the page (learnt), and recording it in headless Edge ("html")
    "visuals": {"fixed": 150.0, "per_sentence": 6.0},
    # template mode: Claude fills in the scene templates in one turn, then the app checks the page once
    "templates": {"fixed": 40.0, "per_sentence": 1.2},
    "timing": {"per_scene": 0.35, "fixed": 0.8},
    "finish": 1.5,
}

STAGES = ("voice", "timing", "visuals", "render", "finish")
LABELS = {"voice": "Voice", "timing": "Timing", "visuals": "Visuals", "render": "Render", "finish": "Finish"}

_lock = threading.Lock()


class Rates:
    def __init__(self, path: Path):
        self.path = path
        self.data = json.loads(json.dumps(DEFAULT_RATES))
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            for k in ("tts", "render", "visuals", "templates"):
                for name, v in saved.get(k, {}).items():
                    if isinstance(v, dict):
                        self.data[k].setdefault(name, {}).update(v)
                    else:
                        self.data[k][name] = v
        except (OSError, ValueError):
            pass

    def save(self) -> None:
        with _lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    # ------------------------------------------------------------------ estimates
    def audio_seconds(self, engine: str, chars: int, scenes: int, pace: float, title: bool) -> float:
        cps = self.data["tts"][engine]["cps"] * max(0.5, pace)
        return chars / cps + 0.45 * scenes + (2.2 if title else 0.3) + 0.8

    def scene_seconds(self, engine: str, chars: int, pace: float) -> float:
        """One scene's narration (seconds), before it is voiced: what chapters are cut by."""
        return chars / (self.data["tts"][engine]["cps"] * max(0.5, pace)) + 0.45

    def voice_seconds(self, engine: str, chars: int, scenes: int, parallel: int = 1) -> float:
        """parallel: scenes voiced at the same time (Sarvam requests); the rates are for one at a time."""
        if scenes == 0:
            return 0.0
        r = self.data["tts"][engine]
        return r["fixed"] + (r["per_scene"] * scenes + r["per_char"] * chars) / max(1, min(parallel, scenes))

    def render_seconds(self, style: str, width: int, height: int, fps: int, seconds: float, gpu: bool = False) -> float:
        frames = math.ceil(seconds * fps)
        rate = self.data["render"].get(style + "@gpu" if gpu else style) or self.data["render"].get(style, 0.01)
        return self.data["render_fixed"] + frames * rate * width * height / 1e6

    def timing_seconds(self, scenes: int) -> float:
        return self.data["timing"]["fixed"] + self.data["timing"]["per_scene"] * scenes

    def visuals_seconds(self, sentences, parallel: int = 1) -> float:
        """sentences: one page's sentence count, or a list of chapter sizes drawn by `parallel` Claude agents at a
        time (each chapter goes to the first free agent, in order, as studio/visuals.py runs them)."""
        v = self.data["visuals"]
        sizes = [sentences] if isinstance(sentences, (int, float)) else list(sentences)
        if not sizes:
            return 0.0
        slots = [0.0] * max(1, min(int(parallel), len(sizes)))
        for s in sizes:
            k = slots.index(min(slots))
            slots[k] += v["fixed"] + v["per_sentence"] * s
        return max(slots)

    def chapter_seconds(self, sentences: int, mode: str = "free") -> float:
        v = self.data["templates" if mode == "templates" else "visuals"]
        return v["fixed"] + v["per_sentence"] * sentences

    def plan(self, *, engine: str, chars: int, scenes: int, cached_chars: int, cached_scenes: int, pace: float,
             title: bool, style: str, width: int, height: int, fps: int, gpu: bool = False,
             ai: bool = False, sentences: int = 0, visuals_cached: bool = False,
             chapters: list[int] | None = None, parallel: int = 1, mode: str = "free",
             chapter_audio: list[float] | None = None, voice_parallel: int = 1) -> dict:
        audio = self.audio_seconds(engine, chars, scenes, pace, title)
        voice = self.voice_seconds(engine, chars - cached_chars, scenes - cached_scenes, voice_parallel)
        timing = self.timing_seconds(scenes)
        if not ai:
            stages = {"voice": voice, "timing": timing, "visuals": 0.0,
                      "render": self.render_seconds(style, width, height, fps, audio, gpu), "finish": self.data["finish"]}
            return {"audio_seconds": audio, "stages": stages, "total": sum(stages.values())}
        sizes = list(chapters) if chapters else [sentences]
        secs = list(chapter_audio) if chapter_audio and len(chapter_audio) == len(sizes) else \
            [audio * s / max(1, sum(sizes)) for s in sizes]
        stages = self.pipeline(voice=voice, timing=timing, sizes=sizes, secs=secs, parallel=parallel, mode=mode,
                               width=width, height=height, fps=fps, gpu=gpu, visuals_cached=visuals_cached)
        return {"audio_seconds": audio, "stages": stages, "total": sum(stages.values())}

    def pipeline(self, *, voice: float, timing: float, sizes: list[int], secs: list[float], parallel: int, mode: str,
                 width: int, height: int, fps: int, gpu: bool, visuals_cached: bool = False) -> dict:
        """AI scenes run as a pipeline (studio/jobs.py): a chapter is drawn as soon as its scenes are voiced (by the
        first free Claude agent) and recorded as soon as it is drawn and the whole narration is timed. Simulated
        chapter by chapter; the stages are what each step adds after the one before it ends."""
        total = sum(secs) or 1.0
        slots = [0.0] * max(1, min(int(parallel), len(sizes)))
        cum, drawn = 0.0, []
        for s, a in zip(sizes, secs):
            cum += a
            ready = voice * cum / total  # its voice is done (scenes are voiced in order)
            k = slots.index(min(slots))
            start = max(slots[k], ready)
            slots[k] = start + (8.0 if visuals_cached else self.chapter_seconds(s, mode))
            drawn.append(slots[k])
        timed = voice + timing
        key = "html-tpl" if mode == "templates" else "html"
        rate = self.data["render"].get(key + "@gpu" if gpu else key) or self.data["render"].get(key, 0.013)
        rec = 0.0
        for when, a in sorted(zip(drawn, secs)):  # the recorders take chapters as they come
            rec = max(rec, when, timed) + math.ceil(a * fps) * rate * width * height / 1e6
        rec += self.data["render_fixed"]
        visuals_end = max(timed, max(drawn))
        return {"voice": voice, "timing": timing, "visuals": visuals_end - timed,
                "render": max(1.0, rec - visuals_end), "finish": self.data["finish"]}

    # ------------------------------------------------------------------ learning
    def learn_voice(self, engine: str, chars: int, scenes: int, seconds: float, audio_seconds: float, pace: float,
                    parallel: int = 1):
        if chars <= 0 or scenes <= 0:
            return
        r = self.data["tts"][engine]
        # back to one-at-a-time work: `parallel` scenes were voiced at once
        work = max(0.0, (seconds - r["fixed"]) * max(1, min(parallel, scenes)) - r["per_scene"] * scenes)
        r["per_char"] = round(0.6 * r["per_char"] + 0.4 * (work / chars), 5)
        if audio_seconds > 1:
            r["cps"] = round(0.6 * r["cps"] + 0.4 * (chars / audio_seconds / max(0.5, pace)), 3)

    def learn_startup(self, engine: str, first_scene_seconds: float, first_scene_chars: int):
        """The time to the first voiced scene, less that scene's own work, is the engine's start-up."""
        r = self.data["tts"][engine]
        fixed = max(0.0, first_scene_seconds - r["per_scene"] - r["per_char"] * first_scene_chars)
        r["fixed"] = round(0.6 * r["fixed"] + 0.4 * fixed, 2)

    def learn_visuals(self, sentences: int, seconds: float):
        v = self.data["visuals"]
        v["fixed"] = round(0.6 * v["fixed"] + 0.4 * max(30.0, seconds - v["per_sentence"] * sentences), 1)

    def learn_templates(self, sentences: int, seconds: float):
        """One template chapter's time: Claude's one turn grows with its sentences (output tokens), so both parts
        are learnt: the per-sentence part from long chapters, the fixed part from what is left."""
        v = self.data["templates"]
        if sentences >= 20:
            per = max(0.2, (seconds - v["fixed"]) / sentences)
            v["per_sentence"] = round(0.7 * v["per_sentence"] + 0.3 * per, 3)
        v["fixed"] = round(0.6 * v["fixed"] + 0.4 * max(10.0, seconds - v["per_sentence"] * sentences), 1)

    def learn_render(self, style: str, width: int, height: int, frames: int, seconds: float, gpu: bool = False):
        if frames <= 0:
            return
        key = style + "@gpu" if gpu else style
        per = max(0.0, seconds - self.data["render_fixed"]) / frames / (width * height / 1e6)
        old = self.data["render"].get(key, per)
        self.data["render"][key] = round(0.6 * old + 0.4 * per, 6)


class Live:
    """The live estimate of one running job."""

    def __init__(self, stages: dict[str, float], order: tuple[str, ...] = STAGES, labels: dict | None = None):
        self.est = dict(stages)
        self.order = tuple(order)
        self.labels = labels or LABELS
        self.started = time.time()
        self.stage = self.order[0]
        self.stage_started = self.started
        self.fraction = 0.0
        self.done: dict[str, float] = {}
        self._finish_at: float | None = None

    def enter(self, stage: str) -> None:
        now = time.time()
        self.done[self.stage] = now - self.stage_started
        self.stage, self.stage_started, self.fraction = stage, now, 0.0

    def set_estimate(self, stage: str, seconds: float) -> None:
        self.est[stage] = seconds

    def progress(self, fraction: float) -> None:
        self.fraction = max(self.fraction, min(1.0, fraction))

    def remaining(self) -> float:
        now = time.time()
        e = now - self.stage_started
        # past its estimate with no news: keep promising a little more, in proportion, rather than "any second"
        prior_left = max(self.est.get(self.stage, 0) - e, 0.2 * e, 1.0)
        f = self.fraction
        if f >= 0.02 and e >= 1.0:
            measured_left = e * (1 - f) / f
            w = min(1.0, 0.25 + f * 1.2)
            left = w * measured_left + (1 - w) * prior_left
        else:
            left = prior_left
        later = self.order[self.order.index(self.stage) + 1:]
        return left + sum(self.est.get(s, 0) for s in later)

    def snapshot(self) -> dict:
        now = time.time()
        target = now + self.remaining()
        if self._finish_at is None or target > self._finish_at or \
                self._finish_at - target > 0.35 * max(5.0, self._finish_at - now):
            self._finish_at = target  # later than promised, or much sooner: say so at once
        else:
            self._finish_at = 0.75 * self._finish_at + 0.25 * target  # a little sooner: glide
        left = max(0.0, self._finish_at - now)
        total = (now - self.started) + left
        idx = self.order.index(self.stage)
        stages = []
        for i, s in enumerate(self.order):
            state = "done" if i < idx else ("running" if i == idx else "pending")
            stages.append({"key": s, "label": self.labels.get(s, s.title()), "state": state,
                           "fraction": 1.0 if state == "done" else (self.fraction if state == "running" else 0.0),
                           "seconds": round(self.done.get(s, self.est.get(s, 0)), 1)})
        return {"elapsed": round(now - self.started, 1), "remaining": round(left, 1),
                "finish_at": self._finish_at, "overall": min(0.995, (now - self.started) / total) if total else 0,
                "stages": stages}
