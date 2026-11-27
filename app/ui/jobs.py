"""Running the engine: every heavy step (narrate, render, voice preview, doctor) is a QProcess on the
engine Python, with its output streamed line by line, progress read from it, and a cancel that stops
the whole process tree. The GUI never imports manim, kokoro or torch itself."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from ..core import narration
from ..core.progress import Failure, Progress, explain
from ..core.project import QUALITIES, Project
from .state import ROOT

RUNNER = ROOT / "runner"
ENGINE = ROOT / "engine"


def child_python(python: str) -> str:
    """When the GUI runs without a console (pythonw), run the engine with pythonw too, so no console
    window pops up for every job. Output still arrives through the pipes."""
    p = Path(python)
    if sys.platform == "win32" and (sys.stdout is None or Path(sys.executable).name.lower() == "pythonw.exe"):
        w = p.with_name("pythonw.exe")
        if p.name.lower() == "python.exe" and w.exists():
            return str(w)
    return python


def check_python(python: str) -> Failure | None:
    if not python:
        return Failure("No engine Python is set", "Choose one in Settings, or run setup.ps1 to create .venv-engine.")
    p = Path(python)
    if not p.is_file():
        return Failure("The engine Python was not found",
                       f"Looked for {python}.\nRun setup.ps1 to create .venv-engine, or choose an interpreter that has "
                       "manim and kokoro in Settings.")
    return None


def kill_tree(pid: int) -> None:
    if not pid:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass


RICH_PATH = re.compile(r"(^|\s{2,})[\w.]+\.py:\d+$")  # the source-file column at the end of Manim's log lines


def display(text: str) -> str | None:
    """How a line of engine output reads in the app's log (None hides it). The job keeps the raw text."""
    text = RICH_PATH.sub("", text)
    if not text.strip():
        return None
    if text.startswith("LAVG-SEGMENT "):
        n, total, sid = text.split()[1:4]
        return f"--- segment {n} of {total}: {sid}"
    if text.startswith(("LAVG-DOCTOR ", "LAVG-TOTAL ", "LAVG-RENDERED", "LAVG-NARRATED", "LAVG-PREVIEW")):
        return None
    return text


class EngineJob(QObject):
    """One run of the engine Python. Emits each output line, progress, and finished(ok, failure)."""
    line = Signal(str)
    progressed = Signal(object)
    finished = Signal(bool, object)

    def __init__(self, kind: str, python: str, args: list[str], cwd: Path, env: dict | None = None,
                 weights: list[float] | None = None, stdin_text: str | None = None, parent=None):
        super().__init__(parent)
        self.kind, self.python, self.args, self.cwd = kind, python, args, Path(cwd)
        self.env, self.stdin_text = env or {}, stdin_text
        self.progress = Progress("narrate" if kind == "narrate" else "render", weights or [])
        self.log: list[str] = []
        self.cancelled = False
        self._buf = b""
        self._done = False
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._read)
        self.proc.finished.connect(self._finished)
        self.proc.errorOccurred.connect(self._error)

    def start(self) -> None:
        bad = check_python(self.python)
        if bad:
            QTimer.singleShot(0, lambda: self._finish(False, bad))
            return
        env = QProcessEnvironment.systemEnvironment()
        base = {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "COLUMNS": "1000",
                "PYTHONPATH": os.pathsep.join([str(ENGINE), str(ROOT)]), "TERM": "dumb", "NO_COLOR": "1"}
        for k, v in {**base, **self.env}.items():
            env.insert(k, v)
        env.remove("VIRTUAL_ENV")
        env.remove("PYTHONHOME")
        self.proc.setProcessEnvironment(env)
        self.proc.setWorkingDirectory(str(self.cwd))
        exe = child_python(self.python)
        self._emit_line(f"> {Path(exe).name} {' '.join(self.args)}")
        self.proc.start(exe, ["-u", *self.args])
        if self.stdin_text is not None:
            self.proc.waitForStarted(5000)
            self.proc.write(self.stdin_text.encode("utf-8"))
            self.proc.closeWriteChannel()

    def cancel(self) -> None:
        if self.proc.state() != QProcess.NotRunning:
            self.cancelled = True
            kill_tree(int(self.proc.processId()))
            self.proc.kill()

    @property
    def running(self) -> bool:
        return self.proc.state() != QProcess.NotRunning

    def text(self) -> str:
        return "\n".join(self.log)

    # ------------------------------------------------------------------ internals
    def _read(self) -> None:
        self._buf += bytes(self.proc.readAllStandardOutput())
        while True:
            cut = [i for i in (self._buf.find(b"\n"), self._buf.find(b"\r")) if i >= 0]
            if not cut:
                break
            i = min(cut)
            raw, self._buf = self._buf[:i], self._buf[i + 1:]
            self._emit_line(raw.decode("utf-8", "replace"))

    def _emit_line(self, text: str) -> None:
        # Manim's log is laid out in columns as wide as COLUMNS (so it never wraps): squeeze the gaps
        text = text.rstrip()
        lead = len(text) - len(text.lstrip(" "))
        text = text[:lead] + re.sub(r" {3,}", "  ", text[lead:])
        if not text.strip():
            return
        self.log.append(text)
        if len(self.log) > 20000:
            del self.log[:5000]
        if self.progress.feed(text):
            self.progressed.emit(self.progress)
        shown = display(text)
        if shown is not None:
            self.line.emit(shown)

    def _error(self, err) -> None:
        if err == QProcess.FailedToStart:
            self._finish(False, Failure("The engine Python could not start",
                                        f"{self.python} did not run. Check the path in Settings (it must be python.exe "
                                        "inside a virtual environment that has manim and kokoro)."))

    def _finished(self, code, status) -> None:
        if self._buf:
            self._emit_line(self._buf.decode("utf-8", "replace"))
            self._buf = b""
        if self.cancelled:
            self._finish(False, Failure("Stopped", "The job was cancelled. Run it again to continue; finished "
                                                    "narration segments are kept."))
        elif status == QProcess.NormalExit and code == 0:
            self._finish(True, None)
        else:
            self._finish(False, explain(self.kind, "\n".join(self.log[-400:]), code))

    def _finish(self, ok: bool, failure) -> None:
        if self._done:
            return
        self._done = True
        self.finished.emit(ok, failure)


class Generator(QObject):
    """Narrate, render, preview a voice, run the doctor: one job at a time, for the whole app."""
    started = Signal(str, str)          # kind, what it is doing ("Narrating", "Rendering 480p")
    line = Signal(str)
    progressed = Signal(object)
    done = Signal(str, bool, object, object)  # kind, ok, Failure | None, result (output path, doctor list, ...)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.job: EngineJob | None = None
        self.kind = ""

    @property
    def busy(self) -> bool:
        return self.job is not None and self.job.running

    def cancel(self) -> None:
        if self.job:
            self.job.cancel()

    def _run(self, kind: str, label: str, args, cwd, env=None, weights=None, stdin_text=None, after=None) -> bool:
        if self.busy:
            return False
        self.kind = kind
        job = EngineJob(kind, self.settings.engine_python, [str(a) for a in args], cwd, env, weights, stdin_text, self)
        self.job = job
        job.line.connect(self.line)
        job.progressed.connect(self.progressed)

        def finished(ok, failure):
            result = None
            if ok and after:
                try:
                    result = after(job)
                except Exception as e:  # noqa: BLE001
                    ok, failure = False, Failure(f"{label} finished, but the result could not be saved", str(e))
            self.done.emit(kind, ok, failure, result)
        job.finished.connect(finished)
        self.started.emit(kind, label)
        job.start()
        return True

    # ------------------------------------------------------------------ the jobs
    def narrate(self, project: Project) -> bool:
        return self._run("narrate", "Narrating", [RUNNER / "narrate.py", project.folder], project.folder)

    def render(self, project: Project, quality: str = "480p") -> bool:
        flag = QUALITIES[quality][0]
        project.build_dir.mkdir(parents=True, exist_ok=True)
        stale = project.manim_file(quality)
        stale.unlink(missing_ok=True)

        def collect(job):
            src = project.manim_file(quality)
            if not src.exists():
                found = sorted(project.build_dir.glob("videos/**/AppExplainer.mp4"), key=lambda p: p.stat().st_mtime)
                if not found:
                    raise FileNotFoundError("Manim finished but wrote no video; see the log.")
                src = found[-1]
            dst = project.output_file(quality)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            return dst
        args = ["-m", "manim", "render", flag, "--media_dir", project.build_dir, "--progress_bar", "none",
                RUNNER / "app_scene.py", "AppExplainer"]
        # cwd runner/: Manim reads runner/manim.cfg from there (a shorter log); every path given is absolute
        return self._run("render", f"Rendering {QUALITIES[quality][2].split(', ')[1]}", args, RUNNER,
                         env={"LAVG_PROJECT": str(project.folder)}, weights=render_weights(project), after=collect)

    def preview_voice(self, voice: str, speed: float, text: str, out: Path) -> bool:
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        return self._run("preview", f"Saying a sentence as {voice}", [RUNNER / "preview_voice.py", voice, f"{speed:.2f}", out],
                         out.parent, stdin_text=text, after=lambda job: out)

    def doctor(self, voice: str = "") -> bool:
        def parse(job):
            for ln in reversed(job.log):
                if ln.startswith("LAVG-DOCTOR "):
                    return json.loads(ln[len("LAVG-DOCTOR "):])
            raise ValueError("the check printed no result")
        return self._run("doctor", "Checking the engine", [RUNNER / "doctor_check.py", voice], ROOT, after=parse)


def render_weights(project: Project) -> list[float]:
    """How long each segment plays (its narration, or an estimate), so progress moves with the video."""
    try:
        script = project.load()
    except (OSError, ValueError):
        return []
    try:
        durations = json.loads((project.audio_dir / "durations.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        durations = {}
    st = narration.status(script, project.audio_dir)
    out = []
    for seg in script.get("segments", []):
        d = durations.get(seg.get("id")) if st.get(seg.get("id")) == "ok" else None
        out.append(float(d) if d else sum(len(s) for s in seg.get("say", [])) / 13 + 0.3 * len(seg.get("say", [])))
    return out
