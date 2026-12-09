"""WAV helpers and caption timing, standard library only (the window's Python has no numpy).

Every voice WAV is first normalised by FFmpeg to RATE Hz, mono, 16-bit (engines differ: Sarvam 24 kHz,
Kokoro 24 kHz, Parler 44.1 kHz, Indic-TTS 22.05 kHz), so the rest is plain sample arithmetic.

Timing: a scene is voiced in one pass, so where each sentence starts is not reported by the engine. It is
estimated from the sentence lengths, then snapped to the nearest pause in the audio (a speaker pauses
between sentences). Words inside a sentence are spread by their length.
"""
from __future__ import annotations

import array
import math
import subprocess
import sys
import wave
from pathlib import Path

RATE = 48000
HOP_S = 0.02  # loudness frames of 20 ms

try:  # fast RMS while it exists (removed in Python 3.13)
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        import audioop  # type: ignore
except ImportError:  # pragma: no cover
    audioop = None

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def normalise(ffmpeg: str, src: Path, dst: Path) -> None:
    """Any audio file -> RATE Hz mono 16-bit WAV, with leading/trailing silence trimmed to ~80 ms."""
    trim = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08,"
            "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.12,areverse")
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(src), "-af", trim, "-ac", "1", "-ar", str(RATE),
           "-c:a", "pcm_s16le", str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=_NO_WINDOW)
    if r.returncode != 0 or not dst.exists():
        raise RuntimeError(f"FFmpeg could not read the voice audio {src.name}: {r.stderr.strip()[-400:]}")


def read(path: Path) -> array.array:
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            raise ValueError(f"{path.name}: expected 16-bit mono")
        data = array.array("h")
        data.frombytes(w.readframes(w.getnframes()))
        return data


def write(path: Path, samples: array.array, rate: int = RATE) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())


def silence(seconds: float, rate: int = RATE) -> array.array:
    return array.array("h", bytes(2 * int(round(seconds * rate))))


def duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()


def loudness(samples: array.array, rate: int = RATE, hop_s: float = HOP_S) -> list[float]:
    hop = max(1, int(rate * hop_s))
    out = []
    raw = samples.tobytes()
    for i in range(0, len(samples) - hop + 1, hop):
        if audioop:
            out.append(float(audioop.rms(raw[2 * i:2 * (i + hop)], 2)))
        else:
            chunk = samples[i:i + hop]
            out.append(math.sqrt(sum(x * x for x in chunk) / hop))
    return out


def pauses(levels: list[float], hop_s: float = HOP_S, min_len_s: float = 0.12) -> list[tuple[float, float, float]]:
    """Quiet stretches (start, end, length) in seconds; quiet = under 8% of the 95th-percentile loudness."""
    if not levels:
        return []
    ref = sorted(levels)[int(0.95 * (len(levels) - 1))] or 1.0
    quiet = [v < 0.08 * ref for v in levels]
    out, i = [], 0
    while i < len(quiet):
        if quiet[i]:
            j = i
            while j < len(quiet) and quiet[j]:
                j += 1
            if (j - i) * hop_s >= min_len_s:
                out.append((i * hop_s, j * hop_s, (j - i) * hop_s))
            i = j
        else:
            i += 1
    return out


def sentence_starts(sentences: list[str], total: float, gaps: list[tuple[float, float, float]]) -> list[float]:
    """Where each sentence starts (seconds into the scene). The estimate from the sentence lengths is moved to the
    end of the longest pause near it, so a caption changes when the voice does."""
    if not sentences:
        return []
    weights = [len(s) + 6 for s in sentences]
    whole = sum(weights)
    starts, acc = [0.0], 0
    for w in weights[:-1]:
        acc += w
        est = total * acc / whole
        window = max(0.6, 0.18 * total / len(sentences))
        near = [g for g in gaps if abs((g[0] + g[1]) / 2 - est) <= window and g[1] > starts[-1] + 0.2]
        if near:
            best = max(near, key=lambda g: g[2] - 0.15 * abs((g[0] + g[1]) / 2 - est))
            est = best[1] - 0.04
        starts.append(max(starts[-1] + 0.2, min(est, total - 0.2)))
    return starts


def word_times(words: list[str], start: float, end: float) -> list[tuple[float, float]]:
    """Each word's (start, end), spread over the sentence by length (+2 for the gap after it)."""
    if not words:
        return []
    speak_end = start + (end - start) * 0.94  # the tail of a sentence is mostly the pause before the next
    weights = [len(w) + 2 for w in words]
    whole = sum(weights)
    out, t = [], start
    for w in weights:
        d = (speak_end - start) * w / whole
        out.append((t, t + d))
        t += d
    return out
