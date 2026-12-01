"""The clock every backend renders to: narration first, then frames.

Kokoro (engine/tts_kokoro.py, via runner/narrate.py) writes one WAV per segment plus two files in
<project>/audio/script/:

    durations.json   {segment id: seconds of narration}
    cues.json        {segment id: [where each sentence starts, as a fraction of that segment's WAV]}

From those, the script's "fps" and each segment's "tail" (the pause after its narration), this module
works out exactly which frames each segment owns. Times are rounded to frames on the running total,
never per segment, so a long video cannot drift: segment k always starts at round(t_k * fps).

    timeline = build(script, audio_dir, fps)
    timeline["segments"][0] == {"id": "s01_intro", "start": 0, "end": 251, "frames": 251,
                                "narration_end": 240, "cues": [0, 96, 180], "t0": 0.0, ...}

Every frame number in a segment entry except "start" and "end" is local to the segment (0 = its first
frame): that is what a backend keyframes against. Standard library only.
"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_FPS = 30
DEFAULT_TAIL = 0.35   # the engine's own default pause after a segment's narration
CHARS_PER_S = 13      # engine/explainer.py: the silent-preview estimate when there is no narration
SENTENCE_GAP_S = 0.3


class TimelineError(ValueError):
    pass


def estimate(seg: dict) -> tuple[float, list[float]]:
    """Narration length and sentence starts when there is no WAV yet (the engine's own estimate)."""
    say = seg.get("say") or [""]
    dur = sum(len(s) for s in say) / CHARS_PER_S + SENTENCE_GAP_S * len(say)
    lens = [len(s) + 4 for s in say]
    total, acc, cues = sum(lens), 0, []
    for n in lens:
        cues.append(acc / total)
        acc += n
    return dur, cues


def load_narration(audio_dir: Path) -> tuple[dict, dict]:
    audio_dir = Path(audio_dir)
    dur_f, cue_f = audio_dir / "durations.json", audio_dir / "cues.json"
    durations = json.loads(dur_f.read_text(encoding="utf-8")) if dur_f.exists() else {}
    cues = json.loads(cue_f.read_text(encoding="utf-8")) if cue_f.exists() else {}
    return durations, cues


def build(script: dict, audio_dir: Path | None = None, fps: int | None = None, *,
          durations: dict | None = None, cues: dict | None = None, allow_estimate: bool = False) -> dict:
    """The frame timeline of a script. Raises TimelineError when a segment has no narration, unless
    allow_estimate (a silent preview), which falls back to the engine's character-count estimate."""
    if durations is None or cues is None:
        d, c = load_narration(audio_dir) if audio_dir is not None else ({}, {})
        durations = d if durations is None else durations
        cues = c if cues is None else cues
    fps = int(fps or script.get("fps") or DEFAULT_FPS)
    if fps <= 0:
        raise TimelineError("fps must be a positive whole number")

    out, t, missing = [], 0.0, []
    for seg in script["segments"]:
        sid = seg["id"]
        n_sent = len(seg.get("say") or [""])
        dur = durations.get(sid)
        seg_cues = cues.get(sid)
        estimated = False
        if dur is None or seg_cues is None or len(seg_cues) != n_sent:
            if not allow_estimate:
                missing.append(sid)
                continue
            dur, seg_cues = estimate(seg)
            estimated = True
        tail = float(seg.get("tail", DEFAULT_TAIL))
        hold = float(seg.get("hold", 0.0))   # extra time before the narration starts (a 3D reveal)
        t0, t1 = t, t + hold + dur + tail
        start, end = round(t0 * fps), round(t1 * fps)
        voice0 = t0 + hold
        out.append({
            "id": sid,
            "source": seg.get("source", "manim"),
            "start": start,
            "end": end,
            "frames": end - start,
            "t0": round(t0, 6),
            "seconds": round(t1 - t0, 6),
            "hold": hold,
            "narration": round(dur, 6),
            "narration_start": round(voice0 * fps) - start,
            "narration_end": min(end, round((voice0 + dur) * fps)) - start,
            "cues": [round((voice0 + f * dur) * fps) - start for f in seg_cues],
            "estimated": estimated,
        })
        t = t1
    if missing:
        raise TimelineError("no narration yet for: " + ", ".join(missing) + " (narrate first)")
    return {"fps": fps, "frames": out[-1]["end"] if out else 0, "seconds": round(t, 6), "segments": out}


def write(timeline: dict, path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(timeline, indent=1), encoding="utf-8")


def by_id(timeline: dict) -> dict:
    return {s["id"]: s for s in timeline["segments"]}
