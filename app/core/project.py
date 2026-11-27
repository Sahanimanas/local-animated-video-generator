"""A project is a folder:

    script.json      the video script (scriptmodel.py)
    audio/script/    narration: one WAV per segment, durations.json, cues.json (engine/tts_kokoro.py)
    output/          finished videos, <folder>_<quality>.mp4
    build/           Manim's working files (partial movies, text cache); safe to delete
    logo.png         optional: shown in the video's top-right corner, beside the script's "brand" words
"""
from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path

from . import scriptmodel as sm

SCRIPT = "script.json"
LOGO = "logo.png"

QUALITIES = {  # app name -> (manim flag, the folder manim writes, label)
    "480p": ("-ql", "480p15", "Preview, 480p"),
    "720p": ("-qm", "720p30", "Final, 720p"),
    "1080p": ("-qh", "1080p60", "Final, 1080p"),
}


def slug(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", name.strip()).strip("-").lower()
    return s or "video"


class Project:
    def __init__(self, folder: Path):
        self.folder = Path(folder).resolve()

    # ------------------------------------------------------------------ paths
    @property
    def script_path(self) -> Path:
        return self.folder / SCRIPT

    @property
    def audio_dir(self) -> Path:
        # engine/tts_kokoro.py writes to <its folder>/audio/<script stem>; runner/narrate.py points
        # "its folder" at the project, and the stem of script.json is "script"
        return self.folder / "audio" / "script"

    @property
    def output_dir(self) -> Path:
        return self.folder / "output"

    @property
    def build_dir(self) -> Path:
        return self.folder / "build"

    @property
    def logo_path(self) -> Path:
        return self.folder / LOGO

    @property
    def name(self) -> str:
        return self.folder.name

    def output_file(self, quality: str) -> Path:
        return self.output_dir / f"{slug(self.name)}_{quality}.mp4"

    def manim_file(self, quality: str) -> Path:
        """Where Manim writes the video for runner/app_scene.py (before the app copies it to output/)."""
        return self.build_dir / "videos" / "app_scene" / QUALITIES[quality][1] / "AppExplainer.mp4"

    def videos(self) -> list[Path]:
        if not self.output_dir.exists():
            return []
        return sorted(self.output_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)

    # ------------------------------------------------------------------ files
    @classmethod
    def create(cls, folder: Path, title: str) -> "Project":
        folder = Path(folder)
        if (folder / SCRIPT).exists():
            raise FileExistsError(f"{folder} already has a {SCRIPT}")
        folder.mkdir(parents=True, exist_ok=True)
        p = cls(folder)
        p.audio_dir.mkdir(parents=True, exist_ok=True)
        p.output_dir.mkdir(exist_ok=True)
        p.save(sm.template(title))
        return p

    @classmethod
    def is_project(cls, folder: Path) -> bool:
        return (Path(folder) / SCRIPT).is_file()

    def load(self) -> dict:
        return sm.loads(self.script_path.read_text(encoding="utf-8"))

    def save(self, script: dict) -> None:
        """Write script.json atomically, so a crash never leaves half a script."""
        text = sm.dumps(script)
        fd, tmp = tempfile.mkstemp(prefix=".script-", suffix=".json", dir=self.folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            os.replace(tmp, self.script_path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def set_logo(self, png_bytes: bytes | None) -> None:
        if png_bytes is None:
            self.logo_path.unlink(missing_ok=True)
        else:
            self.logo_path.write_bytes(png_bytes)

    def clear_build(self) -> None:
        shutil.rmtree(self.build_dir, ignore_errors=True)
