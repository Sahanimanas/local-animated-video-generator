"""The scene the app renders: engine/explainer.py's Explainer, reading a project folder instead of the
engine's own scripts/ and audio/, with the project's logo (or none) in the corner instead of the
engine's built-in mark. The engine files stay untouched; everything app-specific is here.

Runs inside the engine Python (manim, kokoro, torch), started by the app:

    set LAVG_PROJECT=C:\\path\\to\\project
    python -m manim render -ql --media_dir <project>\\build runner\\app_scene.py AppExplainer

It prints "LAVG-SEGMENT <n> <total> <id>" as each segment starts, which the app reads for progress.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (str(ROOT / "engine"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import explainer  # noqa: E402  (engine/)
import look  # noqa: E402
from explainer import Explainer  # noqa: E402
from manim import RIGHT, UR, Group, ImageMobject  # noqa: E402

# The engine shows its own mark when ../../brand/skolar-bot-mark.png exists beside it. The app draws
# the project's logo instead, so point the engine at a file that is never there.
explainer.MARK = ROOT / "engine" / "__no_engine_mark__.png"


def project_dir() -> Path:
    env = os.environ.get("LAVG_PROJECT")
    if not env:
        raise SystemExit("LAVG_PROJECT is not set: the app sets it to the project folder before rendering")
    folder = Path(env)
    if not (folder / "script.json").is_file():
        raise SystemExit(f"No script.json in {folder}")
    return folder


class AppExplainer(Explainer):
    SCRIPT = "script"

    def setup(self):
        # Explainer.setup() with the project's paths (it reads HERE/scripts/<SCRIPT>.json and HERE/audio/<SCRIPT>)
        folder = project_dir()
        self.project = folder
        self.script = json.loads((folder / "script.json").read_text(encoding="utf-8"))
        self.audio = folder / "audio" / "script"
        dur = self.audio / "durations.json"
        self.durations = json.loads(dur.read_text(encoding="utf-8")) if dur.exists() else {}
        cues = self.audio / "cues.json"
        self.known_cues = json.loads(cues.read_text(encoding="utf-8")) if cues.exists() else {}
        look.UI = self.script.get("font", "Segoe UI")
        self.caption, self.clock, self.env, self.env_start = None, 0.0, None, 0.0
        self.segment_no = 0
        self.add_brand()

    def add_brand(self):
        """The project's logo.png and the script's "brand" words, top right, where the engine puts its mark."""
        logo = self.project / "logo.png"
        text = (self.script.get("brand") or "").strip()
        parts = []
        if logo.is_file():
            parts.append(ImageMobject(str(logo)).scale_to_fit_height(0.55))
        if text:
            parts.append(look.words(text, 20, "muted"))
        if parts:
            self.add(Group(*parts).arrange(RIGHT, buff=0.15).to_corner(UR, buff=0.35))

    def begin(self, seg):
        self.segment_no += 1
        print(f"LAVG-SEGMENT {self.segment_no} {len(self.script['segments'])} {seg['id']}", flush=True)
        super().begin(seg)

    def construct(self):
        super().construct()
        print("LAVG-RENDERED", flush=True)
