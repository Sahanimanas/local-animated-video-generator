"""Finding the external programs: Blender and FFmpeg (ffprobe beside it).

Looked for, in order: the environment (LAVG_BLENDER, LAVG_FFMPEG), the PATH, then where the usual
installers put them (winget's Blender LTS and Gyan.FFmpeg packages, a portable Blender under
%LOCALAPPDATA%\\Programs or C:\\Blender). Standard library only.
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
from pathlib import Path

LOCAL = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
PROGRAMS = [Path(os.environ.get("ProgramFiles", r"C:\Program Files")), Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))]


def _version_key(p: str):
    return [int(n) for n in re.findall(r"\d+", p)]


def _newest(patterns: list[str]) -> str | None:
    hits = [h for pat in patterns for h in glob.glob(pat)]
    return sorted(hits, key=_version_key)[-1] if hits else None


def blender() -> str | None:
    env = os.environ.get("LAVG_BLENDER")
    if env and Path(env).is_file():
        return env
    on_path = shutil.which("blender")
    if on_path:
        return on_path
    pats = [str(pf / "Blender Foundation" / "Blender*" / "blender.exe") for pf in PROGRAMS]
    pats += [str(LOCAL / "Programs" / "Blender*" / "blender.exe"), str(LOCAL / "Programs" / "blender*" / "blender.exe"),
             r"C:\Blender*\blender.exe", str(Path.home() / "blender*" / "blender.exe")]
    return _newest(pats)


def ffmpeg() -> str | None:
    env = os.environ.get("LAVG_FFMPEG")
    if env and Path(env).is_file():
        return env
    on_path = shutil.which("ffmpeg")
    if on_path:
        return on_path
    pats = [str(LOCAL / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"),
            str(LOCAL / "Microsoft" / "WinGet" / "Packages" / "Gyan.FFmpeg*" / "ffmpeg-*" / "bin" / "ffmpeg.exe"),
            r"C:\ffmpeg\bin\ffmpeg.exe"]
    return _newest(pats)


def ffprobe() -> str | None:
    ff = ffmpeg()
    if not ff:
        return None
    beside = Path(ff).with_name("ffprobe" + Path(ff).suffix)
    return str(beside) if beside.exists() else shutil.which("ffprobe")


def version(exe: str, flag: str = "--version") -> str:
    try:
        out = subprocess.run([exe, flag], capture_output=True, text=True, timeout=60,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return out.strip().splitlines()[0] if out.strip() else ""


def require(name: str) -> str:
    exe = {"blender": blender, "ffmpeg": ffmpeg, "ffprobe": ffprobe}[name]()
    if not exe:
        hint = {"blender": "winget install BlenderFoundation.Blender.LTS.4.5  (or set LAVG_BLENDER to blender.exe)",
                "ffmpeg": "winget install Gyan.FFmpeg  (or set LAVG_FFMPEG to ffmpeg.exe)",
                "ffprobe": "it comes with FFmpeg: winget install Gyan.FFmpeg"}[name]
        raise SystemExit(f"{name} was not found. Install it: {hint}")
    return exe
