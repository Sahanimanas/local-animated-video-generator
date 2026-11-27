"""The main window: a sidebar of pages, the open project in the header, and the shared job runner."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QStackedWidget, QVBoxLayout, QWidget)

from . import icons
from .jobs import Generator
from .pages.doctor import DoctorPage
from .pages.generate import GeneratePage
from .pages.preview import PreviewPage
from .pages.projects import ProjectsPage
from .pages.script import ScriptPage
from .pages.settings import SettingsPage
from .pages.voice import VoicePage
from .state import AppState
from .theme import T
from .widgets import button, label

class NavList(QListWidget):
    """The page list. Its focus ring shows for keyboard focus (Tab), not after a mouse click."""

    def focusInEvent(self, e):
        kb = e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)
        self.setProperty("kb", kb)
        self.style().unpolish(self)
        self.style().polish(self)
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self.setProperty("kb", False)
        self.style().unpolish(self)
        self.style().polish(self)
        super().focusOutEvent(e)


PAGES = [("projects", "Projects", "folder"), ("script", "Script", "script"), ("voice", "Voice", "mic"),
         ("generate", "Generate", "clapper"), ("preview", "Preview", "play-circle"), ("doctor", "Doctor", "pulse"),
         ("settings", "Settings", "sliders")]


class MainWindow(QMainWindow):
    def __init__(self, state: AppState | None = None):
        super().__init__()
        self.state = state or AppState()
        self.gen = Generator(self.state.settings, self)
        self.setWindowTitle("Animated Video Generator")
        self.setWindowIcon(icons.app_mark(64))
        self.resize(1360, 880)
        self.setMinimumSize(1040, 680)

        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.setCentralWidget(root)

        # ---------------------------------------------------------------- sidebar
        side = QWidget()
        side.setObjectName("Sidebar")
        side.setFixedWidth(224)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(10, 18, 10, 14)
        sl.setSpacing(6)
        brand = QHBoxLayout()
        brand.setContentsMargins(10, 0, 0, 10)
        mark = QLabel()
        mark.setPixmap(icons.app_mark(34))
        mark.setFixedSize(34, 34)
        mark.setAccessibleName("App mark")
        brand.addWidget(mark)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label("Video Generator", "AppName"))
        names.addWidget(label("Animated explainers, offline", "AppTag"))
        brand.addLayout(names, 1)
        sl.addLayout(brand)
        self.nav = NavList()
        self.nav.setObjectName("Nav")
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setAccessibleName("Pages")
        self.nav.setIconSize(QSize(20, 20))
        self.nav.setCursor(Qt.PointingHandCursor)
        for i, (key, text, ic) in enumerate(PAGES):
            it = QListWidgetItem(icons.icon(ic, T["text_muted"], selected=T["primary"]), f"  {text}")
            it.setToolTip(f"{text} (Ctrl+{i + 1})")
            it.setData(Qt.UserRole, key)
            self.nav.addItem(it)
        sl.addWidget(self.nav, 1)
        self.side_foot = label("", "SideFoot", wrap=True)
        sl.addWidget(self.side_foot)
        h.addWidget(side)

        # ---------------------------------------------------------------- content
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        bar = QWidget()
        bar.setObjectName("TopBar")
        bar.setStyleSheet(f"#TopBar {{ background: {T['surface']}; border-bottom: 1px solid {T['border']}; }}")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(28, 10, 20, 10)
        bl.setSpacing(10)
        self.project_pill = label("No project open", "ProjectPill")
        self.project_pill.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bl.addWidget(label("Project", "FieldLabel"))
        bl.addWidget(self.project_pill)
        self.dirty = label("", "DirtyDot")
        bl.addWidget(self.dirty)
        bl.addStretch(1)
        self.job_label = label("", "Muted")
        bl.addWidget(self.job_label)
        self.save_btn = button("Save", "save", tip="Save the script (Ctrl+S)")
        self.save_btn.clicked.connect(self.save)
        bl.addWidget(self.save_btn)
        cl.addWidget(bar)

        self.stack = QStackedWidget()
        cl.addWidget(self.stack, 1)
        h.addWidget(content, 1)

        s, g = self.state, self.gen
        self.pages = {
            "projects": ProjectsPage(s), "script": ScriptPage(s), "voice": VoicePage(s, g),
            "generate": GeneratePage(s, g), "preview": PreviewPage(s), "doctor": DoctorPage(s, g),
            "settings": SettingsPage(s),
        }
        for key, *_ in PAGES:
            self.stack.addWidget(self.pages[key])
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)

        p = self.pages
        p["projects"].openRequested.connect(self.open_project)
        p["projects"].createRequested.connect(self.create_project)
        p["script"].goToVoice.connect(lambda: self.go("voice"))
        p["generate"].showVideo.connect(self._show_video)
        p["generate"].showProblems.connect(lambda: (self.go("script"), p["script"].tabs.setCurrentIndex(2)))
        p["generate"].showDoctor.connect(lambda: (self.go("doctor"), p["doctor"].run()))
        p["generate"].showSettings.connect(lambda: self.go("settings"))
        p["doctor"].openSettings.connect(lambda: self.go("settings"))
        p["settings"].runDoctor.connect(lambda: (self.go("doctor"), p["doctor"].run()))
        s.projectChanged.connect(self._project_changed)
        s.dirtyChanged.connect(self._dirty_changed)
        g.started.connect(self._job_started)
        g.done.connect(self._job_done)

        QShortcut(QKeySequence.Save, self, activated=self.save)
        for i, (key, *_r) in enumerate(PAGES):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda k=key: self.go(k))
        self.statusBar().showMessage("Ready")
        self._project_changed()

    # ------------------------------------------------------------------ navigation
    def go(self, key: str):
        for i, (k, *_r) in enumerate(PAGES):
            if k == key:
                self.nav.setCurrentRow(i)
                return

    def _show_video(self, path: str):
        self.go("preview")
        self.pages["preview"].show_file(path)

    # ------------------------------------------------------------------ project
    def _confirm_discard(self) -> bool:
        if not self.state.dirty:
            return True
        r = QMessageBox.question(self, "Unsaved changes", "Save the changes to the script first?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if r == QMessageBox.Save:
            return self.save()
        return r == QMessageBox.Discard

    def open_project(self, folder: str):
        if self.gen.busy:
            QMessageBox.information(self, "A job is running", "Wait for it to finish, or cancel it on the Generate page.")
            return
        if not self._confirm_discard():
            return
        try:
            self.pages["preview"].release()
            self.state.open(folder)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Cannot open the project", f"{folder}\n\n{e}")
            return
        self.go("script")

    def create_project(self, folder: str, title: str):
        if not self._confirm_discard():
            return
        try:
            self.pages["preview"].release()
            self.state.create(folder, title)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Cannot create the project", f"{folder}\n\n{e}")
            return
        self.go("script")

    def save(self) -> bool:
        if not self.state.project:
            return True
        try:
            self.state.save()
            self.statusBar().showMessage(f"Saved {self.state.project.script_path}", 4000)
            return True
        except OSError as e:
            QMessageBox.warning(self, "Not saved", str(e))
            return False

    def _project_changed(self):
        p = self.state.project
        self.project_pill.setText(f"{p.name}  ·  {p.folder.parent}" if p else "No project open")
        self.project_pill.setToolTip(str(p.folder) if p else "")
        self.save_btn.setEnabled(p is not None)
        for i, (key, *_r) in enumerate(PAGES):
            if key in ("script", "voice", "generate", "preview"):
                it = self.nav.item(i)
                it.setFlags(it.flags() | Qt.ItemIsEnabled if p else it.flags() & ~Qt.ItemIsEnabled)
        self.pages["projects"].refresh()
        env = Path(self.state.settings.engine_python).parent.parent
        self.side_foot.setText(f"Engine Python: {env.parent.name}\{env.name}")
        self.side_foot.setToolTip(self.state.settings.engine_python)
        self.setWindowTitle(f"{p.name} - Animated Video Generator" if p else "Animated Video Generator")

    def _dirty_changed(self, d: bool):
        self.dirty.setText("Unsaved changes" if d else "")
        self.dirty.setAccessibleName("Unsaved changes" if d else "")

    # ------------------------------------------------------------------ jobs
    def _job_started(self, kind, text):
        if kind == "render":
            self.pages["preview"].release()  # Windows locks a playing file; the render replaces it
        self.job_label.setText(f"{text}...")

    def _job_done(self, kind, ok, failure, result):
        self.job_label.setText("")
        if kind == "render":
            self.pages["preview"].refresh(select=str(result) if ok else None)
        msg = {"narrate": "Narration", "render": "Render", "preview": "Voice preview", "doctor": "Checks"}.get(kind, kind)
        self.statusBar().showMessage(f"{msg} {'finished' if ok else 'stopped: ' + failure.title}", 8000)

    def closeEvent(self, e):
        if self.gen.busy:
            if QMessageBox.question(self, "A job is running", "Stop it and quit?") != QMessageBox.Yes:
                e.ignore()
                return
            self.gen.cancel()
        if not self._confirm_discard():
            e.ignore()
            return
        self.pages["preview"].release()
        e.accept()
