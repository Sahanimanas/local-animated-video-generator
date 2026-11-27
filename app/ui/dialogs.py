"""Dialogs: New Project, Check Setup (the engine's health), Options."""
from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtMultimedia import QMediaFormat
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from ..core.project import Project, slug
from . import icons
from .jobs import ENGINE, check_python
from .state import ROOT, default_engine_python
from .theme import theme, ui_family


def default_location() -> Path:
    docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home())
    return Path(docs) / "Explainer videos"


def _browse_row(edit: QLineEdit, button: QPushButton) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(4)
    row.addWidget(edit, 1)
    row.addWidget(button)
    return row


def _primary(box: QDialogButtonBox, button):
    button.setProperty("primary", True)
    button.setDefault(True)


# ==================================================================== New Project
class NewProjectDialog(QDialog):
    def __init__(self, parent=None, location: Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("New Project")
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        self.title = QLineEdit("The Pythagorean theorem")
        self.title.selectAll()
        self.title.setToolTip("Shown on the title card and in the header; also names the folder")
        self.where = QLineEdit(str(location or default_location()))
        browse = QPushButton("Browse...")
        browse.clicked.connect(self.browse)
        form.addRow("&Title:", self.title)
        loc = QLabel("&Location:")
        loc.setBuddy(self.where)
        form.addRow(loc, _browse_row(self.where, browse))
        self.final = QLabel()
        self.final.setProperty("muted", True)
        self.final.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow("", self.final)
        lay.addLayout(form)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.hide()
        lay.addWidget(self.error)
        lay.addStretch(1)
        bb = QDialogButtonBox()
        self.ok = bb.addButton("Create", QDialogButtonBox.AcceptRole)
        _primary(bb, self.ok)
        bb.addButton(QDialogButtonBox.Cancel)
        bb.accepted.connect(self.try_accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.title.textChanged.connect(self.update_final)
        self.where.textChanged.connect(self.update_final)
        self.update_final()

    def folder(self) -> Path:
        return Path(self.where.text().strip()) / slug(self.title.text())

    def update_final(self):
        self.final.setText(str(self.folder()))
        self.ok.setEnabled(bool(self.title.text().strip() and self.where.text().strip()))

    def browse(self):
        d = QFileDialog.getExistingDirectory(self, "Location", self.where.text())
        if d:
            self.where.setText(d)

    def try_accept(self):
        f = self.folder()
        if Project.is_project(f):
            self.error.setText(f"<span style='color:{theme.status('error')}'>{f} is already a project.</span>")
            self.error.show()
            return
        self.accept()


# ==================================================================== Check Setup
STATUS = {"ok": ("check-circle", "ok", "OK"), "warn": ("alert", "warn", "Note"), "fail": ("x-circle", "error", "Problem")}


def local_checks(settings) -> list[dict]:
    out = []
    py = settings.engine_python
    bad = check_python(py)
    out.append({"group": "App", "name": "Engine Python", "status": "fail" if bad else "ok",
                "detail": py if not bad else f"not found: {py}", "fix": bad.hint if bad else ""})
    missing = [f for f in ("explainer.py", "characters.py", "look.py", "tts_kokoro.py") if not (ENGINE / f).exists()]
    synced = ""
    src = ENGINE / "SOURCE.txt"
    if src.exists():
        synced = next((ln for ln in src.read_text(encoding="utf-8", errors="replace").splitlines() if ln.startswith("synced:")), "")
    out.append({"group": "App", "name": "Engine files", "status": "fail" if missing else "ok",
                "detail": f"missing: {', '.join(missing)}" if missing else f"all four present ({synced})",
                "fix": "Run scripts\\sync-engine.ps1." if missing else ""})
    out.append({"group": "App", "name": "Interface font", "status": "ok", "detail": ui_family()})
    try:
        h264 = QMediaFormat.VideoCodec.H264 in QMediaFormat().supportedVideoCodecs(QMediaFormat.Decode)
    except Exception:  # noqa: BLE001
        h264 = True
    out.append({"group": "App", "name": "Video playback", "status": "ok" if h264 else "warn",
                "detail": "H.264 playback available" if h264 else "no H.264 decoder in this Qt build",
                "fix": "" if h264 else "Play the videos from the output folder in another player."})
    return out


class CheckSetupDialog(QDialog):
    """Tools > Check Setup: what the engine needs, each with a fix when it is missing."""

    def __init__(self, state, generator, parent=None):
        super().__init__(parent)
        self.state, self.gen = state, generator
        self.setWindowTitle("Check Setup")
        self.resize(760, 520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(8)
        self.summary = QLabel("Checking...")
        self.summary.setTextFormat(Qt.RichText)
        lay.addWidget(self.summary)
        self.tree = QTreeWidget()
        self.tree.setAccessibleName("Checks")
        self.tree.setHeaderLabels(["Check", "Result", "Details"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.setIconSize(icons.SIZE)
        self.tree.currentItemChanged.connect(self._show_fix)
        lay.addWidget(self.tree, 1)
        fl = QLabel("&Fix:")
        lay.addWidget(fl)
        self.fix = QPlainTextEdit()
        self.fix.setReadOnly(True)
        self.fix.setMaximumHeight(72)
        self.fix.setPlaceholderText("Select a check to see how to fix it")
        fl.setBuddy(self.fix)
        lay.addWidget(self.fix)
        bb = QDialogButtonBox()
        self.again = bb.addButton("Run Again", QDialogButtonBox.ActionRole)
        self.again.clicked.connect(self.run)
        close = bb.addButton(QDialogButtonBox.Close)
        close.clicked.connect(self.accept)
        lay.addWidget(bb)
        generator.done.connect(self._done)

    def run(self):
        self.show_checks(local_checks(self.state.settings))
        if self.gen.busy:
            self.summary.setText("Another job is running; run the checks again when it has finished.")
            return
        if check_python(self.state.settings.engine_python):
            self._finish(local_checks(self.state.settings))
            return
        self.again.setEnabled(False)
        self.summary.setText("Checking the engine Python...")
        self.gen.doctor(self.state.script.get("voice", "af_heart") if self.state.project else "af_heart")

    def _done(self, kind, ok, failure, result):
        if kind != "doctor":
            return
        self.again.setEnabled(True)
        checks = local_checks(self.state.settings)
        if ok:
            checks += result
        else:
            checks.append({"group": "Interpreter", "name": "Engine Python", "status": "fail", "detail": failure.title, "fix": failure.hint})
        self._finish(checks)

    def _finish(self, checks):
        self.show_checks(checks)
        fails = sum(1 for c in checks if c["status"] == "fail")
        warns = sum(1 for c in checks if c["status"] == "warn")
        if fails:
            self.summary.setText(f"<b style='color:{theme.status('error')}'>{fails} problem{'s' if fails > 1 else ''}</b>: "
                                 "select one to see the fix.")
        elif warns:
            self.summary.setText(f"Ready, with {warns} note{'s' if warns > 1 else ''}.")
        else:
            self.summary.setText(f"<span style='color:{theme.status('ok')}'>Everything the engine needs is in place.</span>")

    def show_checks(self, checks):
        self.tree.clear()
        groups = {}
        for c in checks:
            g = groups.get(c["group"])
            if g is None:
                g = groups[c["group"]] = QTreeWidgetItem([c["group"]])
                f = g.font(0)
                f.setBold(True)
                g.setFont(0, f)
                g.setFirstColumnSpanned(False)
                self.tree.addTopLevelItem(g)
            name, color, word = STATUS.get(c["status"], STATUS["warn"])
            it = QTreeWidgetItem([c["name"], word, c.get("detail", "")])
            it.setIcon(1, icons.icon(name, theme.status(color)))
            it.setData(0, Qt.UserRole, c.get("fix", ""))
            it.setToolTip(2, c.get("detail", ""))
            g.addChild(it)
        self.tree.expandAll()
        first_bad = next((self.tree.topLevelItem(i).child(j) for i in range(self.tree.topLevelItemCount())
                          for j in range(self.tree.topLevelItem(i).childCount())
                          if self.tree.topLevelItem(i).child(j).data(0, Qt.UserRole)), None)
        if first_bad:
            self.tree.setCurrentItem(first_bad)

    def _show_fix(self, it, _prev):
        self.fix.setPlainText((it.data(0, Qt.UserRole) or "Nothing to fix.") if it and it.parent() else "")


# ==================================================================== Options
class OptionsDialog(QDialog):
    """Tools > Options: the engine Python, the theme, the final render quality, and project clean-up."""

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        self.setWindowTitle("Options")
        self.setMinimumWidth(680)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        self.path = QLineEdit(str(Path(state.settings.engine_python)))
        self.path.setToolTip("python.exe of a virtual environment with manim, kokoro, torch and soundfile "
                             "(setup.ps1 makes one in .venv-engine)")
        browse = QPushButton("Browse...")
        browse.clicked.connect(self.browse)
        default = QPushButton("Use .venv-engine")
        default.setToolTip(default_engine_python())
        default.clicked.connect(lambda: self.path.setText(default_engine_python()))
        row = _browse_row(self.path, browse)
        row.addWidget(default)
        pl = QLabel("&Engine Python:")
        pl.setBuddy(self.path)
        form.addRow(pl, row)
        self.check = QLabel()
        self.check.setTextFormat(Qt.RichText)
        form.addRow("", self.check)
        self.theme_box = QComboBox()
        for k, t in (("system", "Use the Windows setting"), ("light", "Light"), ("dark", "Dark")):
            self.theme_box.addItem(t, k)
        self.theme_box.setCurrentIndex(max(0, self.theme_box.findData(state.settings.value("ui/theme", "system"))))
        form.addRow("&Theme:", self.theme_box)
        self.quality = QComboBox()
        self.quality.addItem("720p, 30 fps", "720p")
        self.quality.addItem("1080p, 60 fps", "1080p")
        self.quality.setCurrentIndex(max(0, self.quality.findData(state.settings.value("render/final", "720p"))))
        form.addRow("&Final render:", self.quality)
        lay.addLayout(form)

        p = state.project
        prow = QHBoxLayout()
        self.clear_build = QPushButton("Delete Build Files")
        self.clear_build.setToolTip("Manim's working files in the project's build folder; the next render is slower")
        self.clear_build.clicked.connect(self._clear_build)
        self.clear_audio = QPushButton("Delete Narration")
        self.clear_audio.setToolTip("Every narration WAV; the next Narrate makes them again")
        self.clear_audio.clicked.connect(self._clear_audio)
        prow.addWidget(self.clear_build)
        prow.addWidget(self.clear_audio)
        prow.addStretch(1)
        self.clear_build.setEnabled(p is not None)
        self.clear_audio.setEnabled(p is not None)
        project_form = QFormLayout()
        project_form.addRow("Project:", prow)
        lay.addLayout(project_form)
        lay.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        _primary(bb, bb.button(QDialogButtonBox.Ok))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.path.textChanged.connect(self._validate)
        self._validate()

    def _validate(self):
        bad = check_python(self.path.text().strip())
        self.check.setText(f"<span style='color:{theme.status('error')}'>{bad.title}</span>" if bad
                           else f"<span style='color:{theme.status('ok')}'>Found</span>")

    def browse(self):
        f, _ = QFileDialog.getOpenFileName(self, "Engine Python", str(Path(self.path.text()).parent),
                                           "Python (python.exe pythonw.exe);;All files (*)")
        if f:
            self.path.setText(str(Path(f)))

    def accept(self):
        self.state.settings.engine_python = self.path.text().strip()
        self.state.settings.set_value("ui/theme", self.theme_box.currentData())
        self.state.settings.set_value("render/final", self.quality.currentData())
        super().accept()

    def _clear_build(self):
        p = self.state.project
        if p and QMessageBox.question(self, "Delete Build Files", f"Delete {p.build_dir}?\n\nThe videos in output stay.") == QMessageBox.Yes:
            p.clear_build()

    def _clear_audio(self):
        p = self.state.project
        if p and QMessageBox.question(self, "Delete Narration", "Delete every narration WAV of this project?") == QMessageBox.Yes:
            shutil.rmtree(p.audio_dir, ignore_errors=True)
            p.audio_dir.mkdir(parents=True, exist_ok=True)
            self.state.scriptChanged.emit(None)


ABOUT = (f"<h3>Animated Video Generator</h3><p>Narrated, animated explainer videos made on this PC: Kokoro "
         f"speaks the narration, Manim draws the video.</p><p>App: {ROOT}<br>Engine: {ROOT / 'engine'}</p>")
