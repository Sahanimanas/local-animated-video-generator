"""Settings: which Python runs the engine, and housekeeping for the open project."""
from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from ..jobs import check_python
from ..state import ROOT, default_engine_python
from ..theme import T
from ..widgets import Card, Field, PageHeader, button, label, page


class SettingsPage(QWidget):
    runDoctor = Signal()

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        w, lay = page()
        outer.addWidget(w)
        lay.addWidget(PageHeader("Settings", "The app itself is light; the engine (Manim, Kokoro, torch) runs in its own Python."))

        card = Card("Engine Python")
        card.body.addWidget(label("The interpreter that narrates and renders. setup.ps1 makes one in .venv-engine; any "
                                  "Python with manim, kokoro, torch and soundfile works too.", "Muted", wrap=True))
        row = QHBoxLayout()
        self.path = QLineEdit()
        self.path.setPlaceholderText(default_engine_python())
        browse = button("Browse...", "folder-open")
        browse.clicked.connect(self.browse)
        row.addWidget(self.path, 1)
        row.addWidget(browse)
        holder = QWidget()
        holder.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        f = Field("&Path to python.exe", holder)
        f.label.setBuddy(self.path)
        self.path.setAccessibleName("Path to the engine python.exe")
        card.body.addWidget(f)
        self.check = label("", "", wrap=True)
        card.body.addWidget(self.check)
        brow = QHBoxLayout()
        save = button("Save", "save", "primary")
        save.clicked.connect(self.save)
        use_default = button("Use the app's .venv-engine", "refresh")
        use_default.clicked.connect(self.use_default)
        doctor = button("Save and run the Doctor", "pulse")
        doctor.clicked.connect(lambda: (self.save(), self.runDoctor.emit()))
        brow.addWidget(save)
        brow.addWidget(use_default)
        brow.addWidget(doctor)
        brow.addStretch(1)
        card.body.addLayout(brow)
        lay.addWidget(card)

        pc = Card("This project")
        pc.body.addWidget(label("Manim keeps its working files (partial movies, text images) in the project's build "
                                "folder so a second render is faster. Deleting them is safe.", "Muted", wrap=True))
        prow = QHBoxLayout()
        self.clear = button("Delete build files", "trash", "danger")
        self.clear.clicked.connect(self.clear_build)
        self.clear_audio = button("Delete narration", "trash", "danger")
        self.clear_audio.clicked.connect(self.delete_narration)
        prow.addWidget(self.clear)
        prow.addWidget(self.clear_audio)
        prow.addStretch(1)
        pc.body.addLayout(prow)
        self.pinfo = label("", "Hint", wrap=True)
        pc.body.addWidget(self.pinfo)
        lay.addWidget(pc)

        about = Card("About")
        about.body.addWidget(label(f"App folder: {ROOT}<br>Engine files: {ROOT / 'engine'} (re-copy them with "
                                   "scripts\\sync-engine.ps1)", "Muted", wrap=True))
        lay.addWidget(about)
        lay.addStretch(1)
        self.path.textChanged.connect(self._validate)
        state.projectChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.path.setText(str(Path(self.state.settings.engine_python)))
        p = self.state.project
        self.clear.setEnabled(p is not None)
        self.clear_audio.setEnabled(p is not None)
        self.pinfo.setText(f"{p.folder}" if p else "No project open.")

    def _validate(self):
        bad = check_python(self.path.text().strip())
        if bad:
            self.check.setText(f"<span style='color:{T['danger']}'>{bad.title}.</span>")
        else:
            self.check.setText(f"<span style='color:{T['success']}'>Found. Run the Doctor to check its packages.</span>")

    def browse(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose the engine's python.exe", str(Path(self.path.text()).parent),
                                           "Python (python.exe pythonw.exe);;All files (*)")
        if f:
            self.path.setText(f)

    def use_default(self):
        self.path.setText(default_engine_python())
        self.save()

    def save(self):
        self.state.settings.engine_python = self.path.text().strip()

    def clear_build(self):
        p = self.state.project
        if p and QMessageBox.question(self, "Delete build files", f"Delete {p.build_dir}?\n\nThe finished videos in "
                                      "output/ stay.") == QMessageBox.Yes:
            p.clear_build()
            self.pinfo.setText("Build files deleted.")

    def delete_narration(self):
        p = self.state.project
        if p and QMessageBox.question(self, "Delete narration", "Delete every narration WAV of this project? "
                                      "The next Narrate makes them again.") == QMessageBox.Yes:
            shutil.rmtree(p.audio_dir, ignore_errors=True)
            p.audio_dir.mkdir(parents=True, exist_ok=True)
            self.pinfo.setText("Narration deleted.")
            self.state.scriptChanged.emit(None)
