"""Local voices, each in its own Python, run as child processes the job can cancel.

- Kokoro (Hindi voices), Indic Parler-TTS, Indic-TTS: the reel pipeline's speech engine,
      <speech_engine>/venv/Scripts/python -m se.cli scenes --script s.json --out dir --engine E --voice V
  It prepares the text (numbers, English words), checks every take (Whisper for Parler), evens out the
  loudness, and writes <id>.wav per scene, printing "[<id>] 3.2s ..." as each one is done.
- Kokoro (English voices): studio/tts/kokoro_direct.py on the engine Python.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable

SE_ENGINE = {"kokoro": "kokoro", "parler": "parler", "indictts": "indic-tts"}
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_SCENE_DONE = re.compile(r"^\[(?P<id>[^\]]+)\]\s+(?P<s>[\d.]+)s\b")


class LocalVoiceError(RuntimeError):
    pass


def _run(cmd: list[str], cwd: Path, on_line: Callable[[str], None], register: Callable[[subprocess.Popen], None],
         log: Path) -> None:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    with open(log, "a", encoding="utf-8") as lf:
        lf.write("$ " + " ".join(cmd) + "\n")
        proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                                text=True, encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
        register(proc)
        tail = []
        for line in proc.stdout:
            line = line.rstrip()
            lf.write(line + "\n")
            lf.flush()
            tail = (tail + [line])[-12:]
            on_line(line)
        code = proc.wait()
    if code != 0:
        if code in (-9, 1) and getattr(proc, "_studio_cancelled", False):
            raise LocalVoiceError("cancelled")
        raise LocalVoiceError("The local voice stopped (exit %s):\n%s" % (code, "\n".join(tail[-6:])))


def speech_engine(scenes: list[dict], out_dir: Path, *, engine: str, voice: str, pace: float, se_dir: Path,
                  on_scene: Callable[[str, float], None], on_log: Callable[[str], None],
                  register: Callable[[subprocess.Popen], None], log: Path,
                  on_take: Callable[[], None] | None = None) -> None:
    """scenes: [{"id", "say"}]; writes out_dir/<id>.wav."""
    py = se_dir / "venv" / "Scripts" / "python.exe"
    if not py.exists():
        raise LocalVoiceError(f"The speech engine is not set up: {py} is missing. Check its folder in Settings.")
    out_dir.mkdir(parents=True, exist_ok=True)
    spec = out_dir / "scenes.json"
    spec.write_text(json.dumps({"voice": voice, "scenes": [{"id": s["id"], "say": s["say"]} for s in scenes]},
                               ensure_ascii=False, indent=1), encoding="utf-8")
    cmd = [str(py), "-m", "se.cli", "scenes", "--script", str(spec), "--out", str(out_dir),
           "--engine", SE_ENGINE[engine], "--voice", voice]
    if engine != "parler":
        cmd += ["--speed", f"{min(2.0, max(0.5, pace)):.2f}"]

    def line(text: str) -> None:
        m = _SCENE_DONE.match(text)
        if m:
            on_scene(m["id"], float(m["s"]))
        elif on_take and _TAKE.search(text):
            on_take()  # Parler: one take of a section generated (the scene is not done yet)
        on_log(text)

    _run(cmd, se_dir, line, register, log)
    missing = [s["id"] for s in scenes if not (out_dir / f"{s['id']}.wav").exists()]
    if missing:
        raise LocalVoiceError(f"The speech engine made no audio for {', '.join(missing)}.")


def kokoro_direct(scenes: list[dict], out_dir: Path, *, voice: str, pace: float, engine_python: str,
                  on_scene: Callable[[str, float], None], on_log: Callable[[str], None],
                  register: Callable[[subprocess.Popen], None], log: Path) -> None:
    if not engine_python:
        raise LocalVoiceError("English Kokoro voices need the engine Python (.engine-python), which is not set.")
    out_dir.mkdir(parents=True, exist_ok=True)
    spec = out_dir / "kokoro.json"
    spec.write_text(json.dumps({"voice": voice, "speed": pace, "scenes": [
        {"id": s["id"], "say": s["say"], "out": str(out_dir / f"{s['id']}.wav")} for s in scenes]},
        ensure_ascii=False), encoding="utf-8")

    def line(text: str) -> None:
        if text.startswith("@@SCENE "):
            _, sid, secs = text.split()
            on_scene(sid, float(secs))
        elif text.startswith("@@LOADING"):
            on_log("Loading Kokoro…")
        else:
            on_log(text)

    _run([engine_python, str(Path(__file__).with_name("kokoro_direct.py")), str(spec)], out_dir, line, register, log)
