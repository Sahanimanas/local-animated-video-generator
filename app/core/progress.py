"""Reading the engine's output: progress while it runs, and a plain explanation when it fails.

Narration (runner/narrate.py + engine/tts_kokoro.py) prints "LAVG-TOTAL <segments> <to do>", then a
line per segment ("  s01_title: 4.2s" or "  s01_title: kept (4.2s)"). A render (runner/app_scene.py
under Manim) prints "LAVG-SEGMENT <n> <total> <id>" as each segment starts, and Manim logs
"Animation <k> : Partial movie file written" after every animation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SEG_DONE = re.compile(r"^\s+([A-Za-z0-9_\-]+): (kept \()?([\d.]+)s\)?\s*$")
TOTAL = re.compile(r"^LAVG-TOTAL (\d+) (\d+)")
SEGMENT = re.compile(r"^LAVG-SEGMENT (\d+) (\d+) (\S+)")
ANIM = re.compile(r"Animation (\d+)\s*:\s*Partial movie file written")
ANIM_CACHED = re.compile(r"Animation (\d+)\s*:\s*Using cached data")
COMBINING = re.compile(r"Combining to Movie file|Combining partial|File ready at|Rendered AppExplainer", re.I)


@dataclass
class Progress:
    kind: str                       # "narrate" or "render"
    weights: list[float] = field(default_factory=list)  # render: a weight per segment (its duration)
    fraction: float = 0.0
    stage: str = "Starting"
    detail: str = ""
    total: int = 0
    done: int = 0
    segment: int = 0
    segment_id: str = ""
    animations: int = 0
    seg_anim_start: int = 0

    def feed(self, line: str) -> bool:
        """Read one line of output; True when the progress changed."""
        line = line.rstrip("\r\n")
        if self.kind == "narrate":
            return self._narrate(line)
        return self._render(line)

    def _narrate(self, line: str) -> bool:
        m = TOTAL.match(line)
        if m:
            self.total, todo = int(m.group(1)), int(m.group(2))
            self.stage = "Loading the narrator"
            self.detail = f"{todo} of {self.total} segments to narrate" if todo else "Every segment is already narrated"
            return True
        if line.startswith("Loading Kokoro"):
            self.stage = "Loading the narrator"
            return True
        m = SEG_DONE.match(line)
        if m and self.total:
            self.done += 1
            kept = bool(m.group(2))
            self.fraction = min(self.done / self.total, 1.0) * 0.98
            self.stage = f"Narrating segment {min(self.done + 1, self.total)} of {self.total}" if self.done < self.total else "Saving"
            self.detail = f"{m.group(1)}: {'kept, ' if kept else ''}{float(m.group(3)):.1f} s of speech"
            return True
        if line.startswith("Done:") or line.startswith("LAVG-NARRATED"):
            self.fraction, self.stage = 1.0, "Narration finished"
            self.detail = line.replace("Done: ", "") if line.startswith("Done:") else self.detail
            return True
        return False

    def _render(self, line: str) -> bool:
        m = SEGMENT.match(line)
        if m:
            self.segment, self.total, self.segment_id = int(m.group(1)), int(m.group(2)), m.group(3)
            self.seg_anim_start = self.animations
            self.fraction = self._before(self.segment - 1) * 0.96
            self.stage = f"Rendering segment {self.segment} of {self.total}"
            self.detail = f"{self.segment_id} · {self.animations} animations so far"
            return True
        m = ANIM.search(line) or ANIM_CACHED.search(line)
        if m:
            self.animations = int(m.group(1)) + 1
            if self.segment:
                self.detail = f"{self.segment_id} · {self.animations} animations so far"
                # each animation moves the bar part of the way to the next segment's start, never past it
                lo, hi = self._before(self.segment - 1), self._before(self.segment)
                k = self.animations - self.seg_anim_start
                self.fraction = max(self.fraction, (lo + (hi - lo) * 0.9 * (1 - 0.8 ** k)) * 0.96)
            return True
        if line.startswith("LAVG-RENDERED") or COMBINING.search(line):
            self.fraction, self.stage = max(self.fraction, 0.97), "Writing the video file"
            return True
        return False

    def _before(self, n: int) -> float:
        """Share of the video before segment n (0-based)."""
        if not self.total:
            return 0.0
        w = self.weights if len(self.weights) == self.total else [1.0] * self.total
        tot = sum(w) or 1.0
        return sum(w[:max(0, min(n, self.total))]) / tot


@dataclass
class Failure:
    title: str
    hint: str


PKG_HINT = ("Run setup.ps1 to create .venv-engine with everything the engine needs, or choose an interpreter that "
            "has it in Settings. The Doctor page lists what is missing.")


def explain(kind: str, log: str, exit_code: int | None) -> Failure:
    """Turn the tail of a failed run's output into what went wrong and what to do about it."""
    what = {"narrate": "Narration", "render": "Rendering", "preview": "The voice preview", "doctor": "The check"}.get(kind, "The job")
    m = re.search(r"No module named '([^']+)'", log)
    if m:
        return Failure(f"{what} failed: the engine Python has no {m.group(1).split('.')[0]}", PKG_HINT)
    if "JSONDecodeError" in log:
        return Failure(f"{what} failed: script.json is not valid JSON", "Fix it on the Script page (Raw JSON shows where), save, and run again.")
    m = re.search(r"ValueError: unknown visual (\S+)", log)
    if m:
        return Failure(f"{what} failed: the engine has no piece called \"{m.group(1)}\"",
                       "Change the piece's \"t\" on the Script page. The Insert piece menu lists every type the engine draws.")
    m = re.search(r"KeyError: '([^']+)'", log)
    if m and kind == "render":
        return Failure(f"{what} failed: a piece is missing \"{m.group(1)}\"",
                       "The Script page's Problems tab points at the piece. Insert a fresh template of that piece to see every key it needs.")
    if re.search(r"LocalEntryNotFoundError|ConnectionError|MaxRetryError|getaddrinfo failed|offline mode", log):
        return Failure(f"{what} failed: the Kokoro model or voice could not be downloaded",
                       "The first run with a voice downloads it from Hugging Face. Connect to the internet once, then it works offline.")
    if re.search(r"PermissionError|being used by another process|WinError 32", log):
        return Failure(f"{what} failed: a file is in use",
                       "Close the video in any other player (and stop it on the Preview page), then run again.")
    if re.search(r"MemoryError|out of memory|DefaultCPUAllocator", log, re.I):
        return Failure(f"{what} failed: the PC ran out of memory", "Close other programs, or render the preview (480p) first.")
    if re.search(r"No space left|WinError 112", log):
        return Failure(f"{what} failed: the disk is full", "Free some space (each project's build folder can be deleted).")
    m = re.search(r"unrecognized arguments|No such option|Error: No such command", log)
    if m:
        return Failure(f"{what} failed: the engine Python's Manim does not take these options",
                       "The app is built for Manim Community 0.19 or later (tested with 0.22). Update it with setup.ps1.")
    m = re.search(r"IndexError: (.*)", log)
    if m and kind == "render":
        return Failure(f"{what} failed: a list in the script is shorter than the engine expects ({m.group(1)})",
                       "Check pieces whose \"at\" is a list (steps, cards, roadmap, crew): one sentence number per item.")
    last = ""
    for ln in reversed(log.strip().splitlines()):
        if re.match(r"^\s*[A-Za-z_.]+(Error|Exception|Exit)\b.*", ln) or ln.startswith("SystemExit"):
            last = ln.strip()
            break
    if not last:
        lines = [ln.strip() for ln in log.strip().splitlines() if ln.strip()]
        last = lines[-1] if lines else ""
    code = f" (exit code {exit_code})" if exit_code not in (None, 0) else ""
    return Failure(f"{what} failed{code}", (last[:300] + "\n\n" if last else "") + "The log below has the full output.")


class Readable:
    """The Output panel's default view: a line as each segment starts and finishes, plus warnings and errors.
    feed(raw line) returns the lines to show (often none). The full log keeps every line."""

    WARN = re.compile(r"^\s*(WARNING|ERROR|CRITICAL)\b")
    NOISE = re.compile(r"(FutureWarning|UserWarning|DeprecationWarning|RuntimeWarning):")
    ERROR = re.compile(r"^\s*([A-Za-z_.]+(Error|Exception)|SystemExit)\b|^Traceback ")

    def __init__(self, kind: str, clock=None):
        import time as _t
        self.kind = kind
        self.clock = clock or _t.monotonic
        self.seg: tuple | None = None   # (n, total, id, started, animations at start)
        self.animations = 0
        self.in_traceback = False
        self.skip_next_indented = False

    def _seg_done(self) -> list[str]:
        if not self.seg:
            return []
        n, total, sid, t0, a0 = self.seg
        s = int(self.clock() - t0)
        self.seg = None
        return [f"  done: {self.animations - a0} animations, {s // 60}:{s % 60:02d}"]

    def feed(self, line: str) -> list[str]:
        line = line.rstrip()
        if not line.strip():
            return []
        if self.in_traceback or line.startswith("Traceback "):
            self.in_traceback = True
            return [line]
        if self.NOISE.search(line):          # library deprecation notices, and the source line under them
            self.skip_next_indented = True
            return []
        if self.skip_next_indented and line.startswith((" ", "\t")):
            self.skip_next_indented = False
            return []
        self.skip_next_indented = False
        if line.startswith("> "):            # the command line
            return []
        m = SEGMENT.match(line)
        if m:
            out = self._seg_done()
            self.seg = (int(m.group(1)), int(m.group(2)), m.group(3), self.clock(), self.animations)
            return out + [f"Segment {m.group(1)} of {m.group(2)}: {m.group(3)}"]
        m = ANIM.search(line) or ANIM_CACHED.search(line)
        if m:
            self.animations = int(m.group(1)) + 1
            return []
        if line.startswith("LAVG-RENDERED"):
            return self._seg_done() + ["Writing the video file"]
        m = TOTAL.match(line)
        if m:
            total, todo = int(m.group(1)), int(m.group(2))
            return [f"Narrating {todo} of {total} segments" if todo else f"All {total} segments already narrated"]
        m = SEG_DONE.match(line)
        if m:
            return [f"{m.group(1)}: {'kept, ' if m.group(2) else ''}{float(m.group(3)):.1f} s of speech"]
        if line.startswith(("Loading Kokoro", "Re-narrating", "Voice ", "Done:")):
            return [line]
        if line.startswith("LAVG-"):
            return []
        if self.WARN.match(line) or self.ERROR.search(line):
            return [line.strip()]
        return []
