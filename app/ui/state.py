"""App-wide state: settings (QSettings) and the open project with its script, shared by every page."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Signal

from ..core import scriptmodel as sm
from ..core.project import Project

ROOT = Path(__file__).resolve().parents[2]


def default_engine_python() -> str:
    return str(ROOT / ".venv-engine" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python"))


class Settings:
    """Stored in the user's registry (or LAVG_SETTINGS, an .ini file, for tests and portable use)."""

    def __init__(self):
        ini = os.environ.get("LAVG_SETTINGS")
        self.q = QSettings(ini, QSettings.IniFormat) if ini else QSettings("LocalAnimatedVideoGenerator", "App")

    @property
    def engine_python(self) -> str:
        """Chosen in Settings; else LAVG_ENGINE_PYTHON; else the one setup.ps1 -EnginePython recorded in
        .engine-python; else the app's own .venv-engine."""
        v = self.q.value("engine/python", "")
        if v:
            return v
        if os.environ.get("LAVG_ENGINE_PYTHON"):
            return os.environ["LAVG_ENGINE_PYTHON"]
        rec = ROOT / ".engine-python"
        if rec.is_file():
            line = rec.read_text(encoding="utf-8-sig", errors="replace").strip()
            if line:
                return line
        return default_engine_python()

    @engine_python.setter
    def engine_python(self, path: str) -> None:
        self.q.setValue("engine/python", path)

    def recent(self) -> list[str]:
        v = self.q.value("projects/recent", [])
        if isinstance(v, str):
            v = [v] if v else []
        return [p for p in (v or []) if p]

    def add_recent(self, folder: str) -> None:
        folder = str(Path(folder).resolve())
        items = [folder] + [p for p in self.recent() if Path(p).resolve() != Path(folder)]
        self.q.setValue("projects/recent", items[:12])

    def remove_recent(self, folder: str) -> None:
        self.q.setValue("projects/recent", [p for p in self.recent() if p != folder])

    def value(self, key, default=None):
        return self.q.value(key, default)

    def set_value(self, key, value):
        self.q.setValue(key, value)


class AppState(QObject):
    projectChanged = Signal()           # a project was opened or closed
    scriptChanged = Signal(object)      # the script changed; the argument is who changed it
    structureChanged = Signal()         # segments added, removed or moved
    dirtyChanged = Signal(bool)
    saved = Signal()

    def __init__(self, settings: Settings | None = None):
        super().__init__()
        self.settings = settings or Settings()
        self.project: Project | None = None
        self.script: dict = {}
        self._dirty = False

    # ------------------------------------------------------------------ project
    def open(self, folder) -> None:
        p = Project(Path(folder))
        script = p.load()  # raises on bad JSON: the caller shows it
        self.project, self.script = p, script
        self.settings.add_recent(str(p.folder))
        self._set_dirty(False)
        self.projectChanged.emit()
        self.scriptChanged.emit(None)
        self.structureChanged.emit()

    def create(self, folder, title: str) -> None:
        Project.create(Path(folder), title)
        self.open(folder)

    def save(self) -> None:
        if self.project:
            self.project.save(self.script)
            self._set_dirty(False)
            self.saved.emit()

    @property
    def dirty(self) -> bool:
        return self._dirty

    def _set_dirty(self, d: bool) -> None:
        if d != self._dirty:
            self._dirty = d
            self.dirtyChanged.emit(d)

    # ------------------------------------------------------------------ edits
    def touch(self, source=None, structure: bool = False) -> None:
        self._set_dirty(True)
        self.scriptChanged.emit(source)
        if structure:
            self.structureChanged.emit()

    def set_field(self, key: str, value, source=None) -> None:
        if self.script.get(key) == value:
            return
        self.script[key] = value
        self.touch(source)

    def replace_script(self, script: dict, source=None) -> None:
        self.script = script
        self.touch(source, structure=True)

    @property
    def segments(self) -> list:
        return self.script.setdefault("segments", [])

    def update_segment(self, i: int, seg: dict, source=None) -> None:
        self.segments[i] = seg
        self.touch(source)

    def add_segment(self, after: int) -> int:
        ids = [s.get("id", "") for s in self.segments]
        self.segments.insert(after + 1, sm.new_segment(ids))
        self.touch(None, structure=True)
        return after + 1

    def duplicate_segment(self, i: int) -> int:
        seg = sm.clone(self.segments[i])
        seg["id"] = sm.unique_id(f"{seg.get('id', 'segment')}_copy", [s.get("id", "") for s in self.segments])
        self.segments.insert(i + 1, seg)
        self.touch(None, structure=True)
        return i + 1

    def delete_segment(self, i: int) -> int:
        del self.segments[i]
        self.touch(None, structure=True)
        return min(i, len(self.segments) - 1)

    def move_segment(self, i: int, to: int) -> int:
        if not (0 <= to < len(self.segments)) or i == to:
            return i
        seg = self.segments.pop(i)
        self.segments.insert(to, seg)
        self.touch(None, structure=True)
        return to
