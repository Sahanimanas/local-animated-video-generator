"""Settings, kept outside the repository (they hold the Sarvam API key):
%LOCALAPPDATA%\\VideoStudio\\settings.json. SARVAM_API_KEY in the environment is used when no key is saved."""
from __future__ import annotations

import json
import os
import shutil
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAINWAVE = ROOT.parent
HOME = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "VideoStudio"
FILE = HOME / "settings.json"

DEFAULTS = {
    "sarvam_api_key": "",
    "output_dir": str(Path.home() / "Documents" / "Video Studio"),
    # local voices: the speech engine (prep, QC, loudness; Kokoro, Parler, Indic-TTS) from the reel pipeline
    "speech_engine_dir": str(BRAINWAVE / "insta reel" / "_pipeline" / "speech_engine"),
    "ffmpeg": "",
    "encoder": "auto",     # auto (NVENC when it works here, else x264) | libx264 (CPU) | h264_nvenc (NVIDIA)
    "theme": "system",     # system | light | dark
    "claude": "",          # the claude CLI for AI scenes ("" = found on PATH / winget)
    "claude_model": "",    # "" = Claude Code's default; opus | sonnet
    "claude_config_dir": "",  # CLAUDE_CONFIG_DIR for that CLI ("" = its default)
    "claude_parallel": 6,  # AI scenes: Claude agents drawing chapters at the same time (1-12)
    "template_minutes": 10,  # AI scenes: videos at least this long fill in scene templates instead (0 = never)
    "sarvam_parallel": 4,  # Sarvam requests at the same time (1-8)
    "last": {},            # the form as it was last used
}

_lock = threading.Lock()


def _int(data: dict, key: str, lo: int, hi: int) -> int:
    try:
        v = data.get(key)
        return max(lo, min(hi, int(DEFAULTS[key] if v is None or v == "" else v)))
    except (TypeError, ValueError):
        return DEFAULTS[key]


def template_minutes(data: dict | None = None) -> int:
    """AI scenes switch from free-form pages to filled-in templates for videos at least this many minutes long."""
    return _int(data if data is not None else load(), "template_minutes", 0, 600)


def sarvam_parallel(data: dict | None = None) -> int:
    """How many scenes Sarvam voices at the same time."""
    return _int(data if data is not None else load(), "sarvam_parallel", 1, 8)


def claude_parallel(data: dict | None = None) -> int:
    """How many Claude agents draw AI-scene chapters at once."""
    return _int(data if data is not None else load(), "claude_parallel", 1, 12)


def load() -> dict:
    data = dict(DEFAULTS)
    try:
        data.update(json.loads(FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return data


def save(changes: dict) -> dict:
    with _lock:
        data = load()
        for k, v in changes.items():
            if k in DEFAULTS:
                data[k] = v
        HOME.mkdir(parents=True, exist_ok=True)
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(FILE)
        return data


def sarvam_key(data: dict | None = None) -> str:
    data = data or load()
    return (data.get("sarvam_api_key") or os.environ.get("SARVAM_API_KEY", "")).strip()


def masked(key: str) -> str:
    return "" if not key else ("•" * 8 + key[-4:] if len(key) > 8 else "•" * len(key))


def ffmpeg(data: dict | None = None) -> str:
    data = data or load()
    exe = data.get("ffmpeg") or shutil.which("ffmpeg") or ""
    if not exe:  # winget installs Gyan.FFmpeg under Packages without always updating PATH for running apps
        base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
        found = sorted(base.glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe")) if base.exists() else []
        exe = str(found[-1]) if found else ""
    return exe


def ffprobe(data: dict | None = None) -> str:
    exe = ffmpeg(data)
    if not exe:
        return ""
    probe = Path(exe).with_name("ffprobe.exe" if exe.lower().endswith(".exe") else "ffprobe")
    return str(probe) if probe.exists() else (shutil.which("ffprobe") or "")


_nvenc_ok: bool | None = None


def nvenc_ok(data: dict | None = None) -> bool:
    """Whether FFmpeg can really encode on the NVIDIA GPU here (listed is not enough: it needs the driver)."""
    global _nvenc_ok
    if _nvenc_ok is None:
        import subprocess
        import sys

        exe = ffmpeg(data)
        try:
            r = subprocess.run([exe, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                                "color=c=black:s=256x256:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"],
                               capture_output=True, timeout=30,
                               creationflags=0x08000000 if sys.platform == "win32" else 0) if exe else None
            _nvenc_ok = bool(r and r.returncode == 0)
        except (OSError, subprocess.SubprocessError):
            _nvenc_ok = False
    return _nvenc_ok


def encoder(data: dict | None = None) -> str:
    data = data or load()
    choice = data.get("encoder") or "auto"
    if choice == "auto":
        return "h264_nvenc" if nvenc_ok(data) else "libx264"
    return choice


def app_python() -> str:
    """The Python running the window (PySide6): it also runs the frame renderer."""
    import sys

    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        exe = exe.with_name("python.exe")
    return str(exe)


def engine_python() -> str:
    """The engine Python (manim, kokoro) named in .engine-python: the direct Kokoro path for non-Hindi voices."""
    f = ROOT / ".engine-python"
    try:
        p = f.read_text(encoding="utf-8-sig").strip()
        return p if p and Path(p).exists() else ""
    except OSError:
        return ""
