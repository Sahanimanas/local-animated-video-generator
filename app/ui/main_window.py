"""The main window: menu bar, toolbar, the start screen or the three-pane workspace (segments, editor,
preview and settings), the Output panel, and the status bar with progress."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QKeySequence, QTextCursor
from PySide6.QtWidgets import (QApplication, QDialog, QDockWidget, QFileDialog, QLabel, QMainWindow, QMessageBox,
                               QPlainTextEdit, QProgressBar, QSplitter, QStackedWidget, QToolBar, QWidget)

from ..core import narration
from ..core import scriptmodel as sm
from ..core.progress import Readable
from ..core.project import QUALITIES, Project
from . import icons
from .dialogs import ABOUT, CheckSetupDialog, NewProjectDialog, OptionsDialog, default_location
from .editor import EditorTabs
from .jobs import Generator, check_python, display
from .segments import SegmentsPane
from .sidepanel import SidePane, VoiceCombo
from .start import StartScreen
from .state import ROOT, AppState
from .theme import mono_font, theme

APP = "Animated Video Generator"


class OutputDock(QDockWidget):
    """View > Output: by default a line as each segment starts and finishes, plus warnings and errors;
    "Show Full Log" (its context menu, or View) switches to everything the engine printed."""

    def __init__(self, parent=None):
        super().__init__("Output", parent)
        self.full: list[str] = []
        self.short: list[str] = []
        self.readable = Readable("render")
        self.full_action = QAction("Show &Full Log", self, checkable=True)
        self.full_action.setStatusTip("Show every line the engine printed, not just segments, warnings and errors")
        self.full_action.toggled.connect(self._refill)
        self.setObjectName("OutputDock")
        self.setAllowedAreas(Qt.BottomDockWidgetArea | Qt.RightDockWidgetArea)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        self.log.setFont(mono_font(9))
        self.log.setAccessibleName("Output")
        self.log.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.log.setPlaceholderText("Narration and rendering print here")
        self.log.setContextMenuPolicy(Qt.CustomContextMenu)
        self.log.customContextMenuRequested.connect(self._menu)
        self.setWidget(self.log)

    def begin(self, kind: str, title: str):
        self.readable = Readable(kind)
        self.full, self.short = [], []
        self.log.clear()
        self.note(title)

    def note(self, text: str):
        """The app's own words: in both views."""
        self.full.append(text)
        self.short.append(text)
        self.log.appendPlainText(text)

    def feed(self, raw: str, shorten=lambda t: t):
        f = display(raw)
        if f is not None:
            self.full.append(shorten(f))
            if self.full_action.isChecked():
                self.log.appendPlainText(self.full[-1])
        for line in self.readable.feed(raw):
            self.short.append(shorten(line))
            if not self.full_action.isChecked():
                self.log.appendPlainText(self.short[-1])
        for lst in (self.full, self.short):
            if len(lst) > 20000:
                del lst[:5000]

    def append(self, text: str):
        self.note(text)

    def _refill(self, *_):
        self.log.setPlainText("\n".join(self.full if self.full_action.isChecked() else self.short))
        self.log.moveCursor(QTextCursor.MoveOperation.End)

    def _menu(self, pos):
        m = self.log.createStandardContextMenu()
        m.addSeparator()
        m.addAction(self.full_action)
        clear = m.addAction("C&lear")
        clear.triggered.connect(lambda: (self.full.clear(), self.short.clear(), self.log.clear()))
        m.exec(self.log.mapToGlobal(pos))


class MainWindow(QMainWindow):
    def __init__(self, state: AppState | None = None, interactive: bool = True):
        super().__init__()
        self.state = state or AppState()
        self.interactive = interactive  # False in tests: no modal message boxes
        self.gen = Generator(self.state.settings, self)
        self.t0 = 0.0
        self.last_failure = None
        self.setWindowTitle(APP)
        self.setWindowIcon(icons.app_mark(32))
        self.resize(1440, 900)
        self.setMinimumSize(960, 600)

        self._make_actions()
        self._make_menus()
        self._make_toolbar()

        # ---------------------------------------------------------------- centre: start screen or workspace
        self.stack = QStackedWidget()
        self.start = StartScreen(self.state.settings)
        self.start.newRequested.connect(self.new_project)
        self.start.openRequested.connect(self.open_dialog)
        self.start.openFolder.connect(self.open_project)
        self.start.checkRequested.connect(self.check_setup)
        self.stack.addWidget(self.start)

        self.split = QSplitter(Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        a = self.act
        self.segments = SegmentsPane(self.state, [a["add"], a["dup"], a["up"], a["down"], None, a["del"]])
        self.segments.selected.connect(self._select_segment)
        self.editor = EditorTabs(self.state)
        self.editor.problemActivated.connect(self._select_from_problem)
        self.editor.status.connect(lambda t: self.statusBar().showMessage(t, 8000))
        self.side = SidePane(self.state)
        self.side.previewVoice.connect(self.preview_voice)
        self.split.addWidget(self.segments)
        self.split.addWidget(self.editor)
        self.split.addWidget(self.side)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setStretchFactor(2, 0)
        self.split.setSizes([260, 760, 400])
        self.stack.addWidget(self.split)
        self.setCentralWidget(self.stack)

        self.output = OutputDock(self)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.output)
        self.resizeDocks([self.output], [170], Qt.Vertical)
        out_act = self.output.toggleViewAction()
        out_act.setText("&Output")
        out_act.setShortcut(QKeySequence("Ctrl+Shift+U"))
        icons.bind(out_act, "terminal")
        self.view_menu.insertAction(self.view_menu.actions()[0], out_act)
        self.view_menu.insertAction(self.view_menu.actions()[1], self.output.full_action)
        self.output.hide()

        # ---------------------------------------------------------------- status bar
        sb = self.statusBar()
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setFixedWidth(180)
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName("Progress")
        self.progress.hide()
        self.elapsed = QLabel()
        self.engine_label = QLabel()
        self.engine_label.setAccessibleName("Engine")
        sb.addPermanentWidget(self.progress)
        sb.addPermanentWidget(self.elapsed)
        sb.addPermanentWidget(self.engine_label)
        self.tick = QTimer(self, interval=1000, timeout=lambda: self.elapsed.setText(self._took()))

        # ---------------------------------------------------------------- wiring
        s, g = self.state, self.gen
        s.projectChanged.connect(self._project_changed)
        s.scriptChanged.connect(self._script_changed)
        s.structureChanged.connect(lambda: self.segments.rebuild())
        s.dirtyChanged.connect(lambda _d: self._title())
        g.started.connect(self._job_started)
        g.line.connect(self._output_line)
        g.progressed.connect(self._job_progress)
        g.done.connect(self._job_done)
        theme.changed.connect(self._retheme)
        self._project_changed()
        self.statusBar().showMessage("Ready")

    # ================================================================== actions and menus
    def _action(self, key, text, icon=None, shortcut=None, tip="", slot=None, checkable=False):
        a = QAction(text, self)
        if icon:
            icons.bind(a, icon)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        tip = tip or text.replace("&", "").replace("...", "")
        a.setStatusTip(tip)
        a.setToolTip(f"{tip} ({a.shortcut().toString(QKeySequence.NativeText)})" if shortcut else tip)
        a.setCheckable(checkable)
        if slot:
            a.triggered.connect(slot)
        self.act[key] = a
        return a

    def _make_actions(self):
        self.act = {}
        A = self._action
        A("new", "&New Project...", "file-plus", QKeySequence.New, "Start a video from the sample script", self.new_project)
        A("open", "&Open Project...", "folder-open", QKeySequence.Open, "Open a project folder", self.open_dialog)
        A("save", "&Save", "save", QKeySequence.Save, "Save the script", self.save)
        A("save_as", "Save &As...", None, QKeySequence.SaveAs, "Save a copy of the project in another folder", self.save_as)
        A("close", "&Close Project", None, None, "Back to the start screen", self.close_project)
        A("reveal", "Open Output &Folder", "external", None, "Show the rendered videos in Explorer", lambda: self.side.player.reveal())
        A("exit", "E&xit", None, QKeySequence.Quit, "Quit", self.close)
        A("add", "&Add Segment", "plus", "Ctrl+Shift+A", "Add a segment after the selected one", self.add_segment)
        A("dup", "&Duplicate Segment", "copy", "Ctrl+D", "Duplicate the selected segment", self.duplicate_segment)
        A("del", "D&elete Segment", "trash", "Ctrl+Del", "Delete the selected segment", self.delete_segment)
        A("up", "Move Segment &Up", "up", "Alt+Up", "Move the selected segment up", lambda: self.move_segment(-1))
        A("down", "Move Segment Do&wn", "down", "Alt+Down", "Move the selected segment down", lambda: self.move_segment(1))
        A("insert", "&Insert Piece", None, "Ctrl+I", "Add a template of any piece to the selected segment",
          lambda: (self.editor.setCurrentIndex(0), self.editor.form.insert.showMenu()))
        A("narrate", "&Narrate", "mic", "Ctrl+Shift+N", "Speak every segment that has no narration for its current words and voice", self.narrate)
        A("preview", "Render &Preview", "play-circle", "F5", "Render a quick 480p preview", lambda: self.render("480p"))
        A("final", "Render &Final", "film", "Ctrl+F5", "Render the final video (quality in Options)", lambda: self.render(self.final_quality()))
        A("stop", "&Stop", "stop", "Shift+F5", "Stop the running job", self.gen.cancel)
        A("check", "&Check Setup...", "pulse", None, "Check the engine Python, its packages, fonts and the voice model", self.check_setup)
        A("options", "&Options...", "gear", None, "Engine Python, theme and render quality", self.options)
        A("readme", "&Read Me", "help", "F1", "Open README.md", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(ROOT / "README.md"))))
        A("about", "&About", "info", None, f"About {APP}", lambda: QMessageBox.about(self, f"About {APP}", ABOUT))
        self.act["final"].setText("Render &Final")
        self.act["stop"].setEnabled(False)
        self.theme_group = QActionGroup(self)
        for key, text in (("system", "&System"), ("light", "&Light"), ("dark", "&Dark")):
            a = QAction(text, self, checkable=True)
            a.setData(key)
            a.setStatusTip(f"{text.replace('&', '')} theme")
            self.theme_group.addAction(a)
            self.act[f"theme_{key}"] = a
        self.theme_group.triggered.connect(lambda a: self.set_theme(a.data()))
        self.quality_group = QActionGroup(self)
        for q in ("720p", "1080p"):
            a = QAction(f"{q}, {QUALITIES[q][1][-2:]} fps", self, checkable=True)
            a.setData(q)
            self.quality_group.addAction(a)
            self.act[f"q_{q}"] = a
        self.quality_group.triggered.connect(lambda a: self.state.settings.set_value("render/final", a.data()))

    def _make_menus(self):
        mb = self.menuBar()
        a = self.act
        f = mb.addMenu("&File")
        f.addActions([a["new"], a["open"]])
        self.recent_menu = f.addMenu("Open &Recent")
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        f.addSeparator()
        f.addActions([a["save"], a["save_as"]])
        f.addSeparator()
        f.addActions([a["reveal"], a["close"]])
        f.addSeparator()
        f.addAction(a["exit"])
        e = mb.addMenu("&Edit")
        e.addActions([a["add"], a["dup"], a["del"]])
        e.addSeparator()
        e.addActions([a["up"], a["down"]])
        e.addSeparator()
        e.addAction(a["insert"])
        r = mb.addMenu("&Render")
        r.addActions([a["narrate"], a["preview"], a["final"]])
        q = r.addMenu("Final &Quality")
        q.addActions(self.quality_group.actions())
        r.addSeparator()
        r.addAction(a["stop"])
        self.view_menu = mb.addMenu("&View")
        self.view_menu.addSeparator()
        t = self.view_menu.addMenu("&Theme")
        t.addActions(self.theme_group.actions())
        tools = mb.addMenu("&Tools")
        tools.addActions([a["check"], a["options"]])
        h = mb.addMenu("&Help")
        h.addActions([a["readme"], a["about"]])
        mode = self.state.settings.value("ui/theme", "system")
        a.get(f"theme_{mode}", a["theme_system"]).setChecked(True)
        a.get(f"q_{self.final_quality()}", a["q_720p"]).setChecked(True)

    def _make_toolbar(self):
        tb = QToolBar("Main")
        tb.setObjectName("MainToolbar")
        tb.setMovable(False)
        tb.setIconSize(QSize(16, 16))
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        a = self.act
        tb.addActions([a["new"], a["open"], a["save"]])
        tb.addSeparator()
        for key, label in (("new", "New"), ("open", "Open"), ("save", "Save"), ("narrate", "Narrate"),
                           ("preview", "Preview"), ("final", "Render"), ("stop", "Stop")):
            a[key].setIconText(label)  # the toolbar's short label; menus keep the full text
        for key in ("narrate", "preview", "final", "stop"):
            tb.addAction(a[key])
        tb.addSeparator()
        lbl = QLabel(" Voice: ")
        tb.addWidget(lbl)
        self.voice = VoiceCombo()
        lbl.setBuddy(self.voice)
        self.voice.currentIndexChanged.connect(self._voice_changed)
        tb.addWidget(self.voice)
        self.addToolBar(tb)
        self.toolbar = tb

    # ================================================================== project
    def final_quality(self) -> str:
        q = self.state.settings.value("render/final", "720p")
        return q if q in ("720p", "1080p") else "720p"

    def _fill_recent(self):
        self.recent_menu.clear()
        for folder in self.state.settings.recent():
            act = self.recent_menu.addAction(folder)
            act.setEnabled(Project.is_project(Path(folder)))
            act.triggered.connect(lambda _=False, f=folder: self.open_project(f))
        if not self.recent_menu.actions():
            self.recent_menu.addAction("(none)").setEnabled(False)

    def _confirm_discard(self) -> bool:
        if not self.state.dirty or not self.interactive:
            return True
        r = QMessageBox.question(self, APP, "Save changes to the script?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if r == QMessageBox.Save:
            return self.save()
        return r == QMessageBox.Discard

    def _busy_refusal(self) -> bool:
        if self.gen.busy:
            self._message("warning", "A job is running", "Wait for it to finish, or stop it (Shift+F5).")
            return True
        return False

    def new_project(self):
        if self._busy_refusal():
            return
        loc = self.state.settings.value("projects/location", "")
        dlg = NewProjectDialog(self, Path(loc) if loc else None)
        if dlg.exec() == QDialog.Accepted:
            self.state.settings.set_value("projects/location", dlg.where.text().strip())
            self.create_project(str(dlg.folder()), dlg.title.text().strip())

    def open_dialog(self):
        start = self.state.settings.value("projects/location", "") or str(default_location())
        d = QFileDialog.getExistingDirectory(self, "Open Project", start)
        if not d:
            return
        if not Project.is_project(Path(d)):
            self._message("warning", "Not a project", f"{d} has no script.json.")
            return
        self.open_project(d)

    def open_project(self, folder: str):
        if self._busy_refusal() or not self._confirm_discard():
            return
        try:
            self.side.player.release()
            self.state.open(folder)
        except (OSError, ValueError) as e:
            self._message("warning", "Cannot open the project", f"{folder}\n\n{e}")

    def create_project(self, folder: str, title: str):
        if not self._confirm_discard():
            return
        try:
            self.side.player.release()
            self.state.create(folder, title)
        except (OSError, ValueError) as e:
            self._message("warning", "Cannot create the project", f"{folder}\n\n{e}")

    def close_project(self):
        if self._busy_refusal() or not self._confirm_discard():
            return
        self.side.player.release()
        self.state.project = None
        self.state.script = {}
        self.state._set_dirty(False)
        self.state.projectChanged.emit()

    def save(self) -> bool:
        if not self.state.project:
            return True
        try:
            self.state.save()
            self.statusBar().showMessage(f"Saved {self.state.project.script_path}", 4000)
            return True
        except OSError as e:
            self._message("warning", "Not saved", str(e))
            return False

    def save_as(self):
        if not self.state.project:
            return
        d = QFileDialog.getExistingDirectory(self, "Save Project As (choose an empty folder)", str(self.state.project.folder.parent))
        if not d:
            return
        dest = Path(d)
        if Project.is_project(dest):
            self._message("warning", "Save As", f"{dest} is already a project.")
            return
        import shutil
        src = self.state.project
        dest.mkdir(parents=True, exist_ok=True)
        for sub in ("audio", "output"):
            if (src.folder / sub).exists():
                shutil.copytree(src.folder / sub, dest / sub, dirs_exist_ok=True)
        if src.logo_path.exists():
            shutil.copyfile(src.logo_path, dest / "logo.png")
        Project(dest).save(self.state.script)
        self.state.open(str(dest))
        self.statusBar().showMessage(f"Saved as {dest}", 5000)

    def _title(self):
        p = self.state.project
        dirty = "*" if self.state.dirty else ""
        self.setWindowTitle(f"{dirty}{p.name} - {APP}" if p else APP)

    def _project_changed(self):
        p = self.state.project
        self.stack.setCurrentWidget(self.split if p else self.start)
        for k in ("save", "save_as", "close", "reveal", "add", "dup", "del", "up", "down", "insert", "narrate", "preview", "final"):
            self.act[k].setEnabled(p is not None and not (self.gen.busy and k in ("narrate", "preview", "final")))
        self.voice.setEnabled(p is not None)
        self.start.refresh()
        if p:
            self.voice.set_voice(self.state.script.get("voice", "af_heart"))
            self.side.load()
            self.side.player.refresh()
            self.segments.rebuild(keep=0)
            self.editor.refresh_problems()
            self.editor.refresh_raw()
            self._narration_status()
        self._title()
        self._engine_indicator()

    def _script_changed(self, source):
        if not self.state.project:
            return
        if source is not self.side:
            self.side.load()
        if source is not self:
            self.voice.set_voice(self.state.script.get("voice", "af_heart"))
        if source is not self.editor and source is not None:
            self.editor.reload_segment()
        self.segments.refresh_counts()
        self.editor.script_changed(source)
        self._narration_status()
        self._update_segment_actions()

    def _narration_status(self):
        st = narration.status(self.state.script, self.state.project.audio_dir)
        vals = list(st.values())
        self.side.show_narration(vals.count("ok"), len(vals), vals.count("stale"))

    def _retheme(self):
        """Colours that come from the theme rather than the style: redo them."""
        self._engine_indicator()
        if self.state.project:
            self._narration_status()
            self.segments.refresh_counts()
            self.editor.refresh_problems()
            self.editor.form._check_visual()

    def _engine_indicator(self):
        py = self.state.settings.engine_python
        bad = check_python(py)
        env = Path(py).parent.parent
        self.engine_label.setText(f"Engine: {env.parent.name}\\{env.name}" if not bad else "Engine: not found")
        self.engine_label.setToolTip(py if not bad else f"{bad.title}: {py}. Tools > Options.")
        self.engine_label.setStyleSheet("" if not bad else f"color: {theme.status('error')};")

    # ================================================================== segments
    def _select_segment(self, i: int):
        self.editor.show_segment(i)
        self._update_segment_actions()

    def _select_from_problem(self, i: int):
        self.segments.tree.setCurrentItem(self.segments.tree.topLevelItem(i))
        self.editor.form.visual.setFocus()

    def _update_segment_actions(self):
        n, i = len(self.state.segments) if self.state.project else 0, self.segments.current()
        self.act["dup"].setEnabled(i >= 0)
        self.act["del"].setEnabled(i >= 0 and n > 1)
        self.act["up"].setEnabled(i > 0)
        self.act["down"].setEnabled(0 <= i < n - 1)

    def add_segment(self):
        if self.state.project:
            self.segments.rebuild(keep=self.state.add_segment(self.segments.current()))
            self.editor.form.say.setFocus()

    def duplicate_segment(self):
        i = self.segments.current()
        if self.state.project and i >= 0:
            self.segments.rebuild(keep=self.state.duplicate_segment(i))

    def delete_segment(self):
        i = self.segments.current()
        if not self.state.project or i < 0 or len(self.state.segments) < 2:
            return
        sid = self.state.segments[i].get("id", "")
        if self.interactive and QMessageBox.question(self, "Delete Segment", f"Delete segment {i + 1} ({sid})?") != QMessageBox.Yes:
            return
        self.segments.rebuild(keep=self.state.delete_segment(i))

    def move_segment(self, d: int):
        i = self.segments.current()
        if self.state.project and i >= 0:
            self.segments.rebuild(keep=self.state.move_segment(i, i + d))
            self.segments.tree.setFocus()

    def _voice_changed(self):
        v = self.voice.voice()
        if v and self.state.project:
            self.state.set_field("voice", v, self)
            if v[:1] == "h" and self.state.script.get("font") != "Nirmala UI":
                self.statusBar().showMessage("A Hindi voice: for captions in Devanagari set the caption font to Nirmala UI", 10000)

    # ================================================================== jobs
    def _preflight(self, render: bool) -> bool:
        if self.state.project is None or self._busy_refusal():
            return False
        errs = sm.errors(sm.validate(self.state.script))
        if errs:
            self.editor.setCurrentIndex(2)
            self._message("warning", "The script has errors",
                          f"{errs[0].where(self.state.script)}: {errs[0].message}" + (f"\n\nand {len(errs) - 1} more (see Problems)." if len(errs) > 1 else ""))
            return False
        if not self.save():
            return False
        if render and self.interactive:
            st = narration.status(self.state.script, self.state.project.audio_dir)
            todo = [k for k, v in st.items() if v != "ok"]
            if todo:
                box = QMessageBox(QMessageBox.Question, "Render", f"{len(todo)} of {len(st)} segments have no narration "
                                  "for their current words and voice. Without it they are silent and timed by estimate.", parent=self)
                narr = box.addButton("Narrate First", QMessageBox.AcceptRole)
                anyway = box.addButton("Render Anyway", QMessageBox.DestructiveRole)
                box.addButton(QMessageBox.Cancel)
                box.setDefaultButton(narr)
                box.exec()
                if box.clickedButton() is narr:
                    self.narrate()
                    return False
                return box.clickedButton() is anyway
        return True

    def narrate(self):
        if self._preflight(False):
            self.gen.narrate(self.state.project)

    def render(self, quality: str):
        if self._preflight(True):
            self.gen.render(self.state.project, quality)

    def preview_voice(self, text: str, speed: float):
        if self.state.project and not self._busy_refusal():
            self.gen.preview_voice(self.state.script.get("voice", "af_heart"), speed, text,
                                   self.state.project.build_dir / "voice-preview.wav")

    def _output_line(self, text: str):
        p = self.state.project
        self.output.feed(text, (lambda t: t.replace(str(p.folder), ".")) if p else (lambda t: t))  # project paths, shortened

    def _took(self) -> str:
        s = int(time.monotonic() - self.t0)
        return f"{s // 60}:{s % 60:02d}"

    def _job_started(self, kind, label):
        if kind == "render":
            self.side.player.release("Rendering...")  # Windows locks an open file; the render replaces it
        if kind in ("narrate", "render"):
            self.output.show()
            self.output.begin(kind, f"{label} {self.state.project.name if self.state.project else ''}".strip())
        self.t0 = time.monotonic()
        self.progress.setRange(0, 0 if kind in ("preview", "doctor") else 1000)
        self.progress.setValue(0)
        self.progress.show()
        self.elapsed.setText("0:00")
        self.tick.start()
        self.statusBar().showMessage(f"{label}...")
        for k in ("narrate", "preview", "final"):
            self.act[k].setEnabled(False)
        self.act["stop"].setEnabled(True)

    def _job_progress(self, p):
        if self.progress.maximum():
            self.progress.setValue(int(p.fraction * 1000))
        self.statusBar().showMessage(f"{p.stage}{': ' + p.detail if p.detail else ''}")

    def _job_done(self, kind, ok, failure, result):
        self.tick.stop()
        self.progress.hide()
        self.elapsed.setText("")
        self.act["stop"].setEnabled(False)
        for k in ("narrate", "preview", "final"):
            self.act[k].setEnabled(self.state.project is not None)
        took = self._took()
        self.last_failure = failure
        if kind == "preview":
            if ok:
                self.side.play_wav(result)
                self.statusBar().showMessage("Playing the voice sample", 4000)
            else:
                self._message("warning", failure.title, failure.hint)
            return
        if kind == "doctor":
            self.statusBar().showMessage("Checks finished" if ok else failure.title, 5000)
            return
        if kind == "render":
            self.side.player.refresh(select=str(result) if ok else None)
        if self.state.project:
            self._narration_status()
        if ok:
            msg = f"Narration finished in {took}" if kind == "narrate" else f"Rendered {Path(result).name} in {took}"
            self.output.append(msg)
            self.statusBar().showMessage(msg, 15000)
        elif failure.title == "Stopped":
            self.output.append("Stopped.")
            self.statusBar().showMessage("Stopped", 8000)
        else:
            self.output.append(f"\n{failure.title}\n{failure.hint}")
            self.statusBar().showMessage(failure.title, 15000)
            self.output.show()
            self._message("critical", failure.title, failure.hint)

    def _message(self, kind: str, title: str, text: str):
        self.statusBar().showMessage(title, 10000)
        if not self.interactive:
            return
        {"warning": QMessageBox.warning, "critical": QMessageBox.critical}.get(kind, QMessageBox.information)(self, title, text)

    # ================================================================== tools
    def check_setup(self):
        dlg = CheckSetupDialog(self.state, self.gen, self)
        QTimer.singleShot(0, dlg.run)
        dlg.exec()

    def options(self):
        dlg = OptionsDialog(self.state, self)
        if dlg.exec() == QDialog.Accepted:
            self.set_theme(self.state.settings.value("ui/theme", "system"))
            self.act.get(f"q_{self.final_quality()}", self.act["q_720p"]).setChecked(True)
            self._engine_indicator()

    def set_theme(self, mode: str):
        self.state.settings.set_value("ui/theme", mode)
        self.act.get(f"theme_{mode}", self.act["theme_system"]).setChecked(True)
        theme.set_mode(mode)

    def closeEvent(self, e):
        if self.gen.busy:
            if self.interactive and QMessageBox.question(self, APP, "A job is running. Stop it and quit?") != QMessageBox.Yes:
                e.ignore()
                return
            self.gen.cancel()
        if not self._confirm_discard():
            e.ignore()
            return
        self.side.player.release()
        e.accept()
