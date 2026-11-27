"""Generate: narrate, render a 480p preview, render the final video; with progress, the live log,
cancel, and a plain explanation when something fails."""
from __future__ import annotations

import os
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QMessageBox, QPlainTextEdit, QProgressBar, QVBoxLayout,
                               QWidget)

from ...core import narration
from ...core import scriptmodel as sm
from ...core.project import QUALITIES
from ..theme import T
from ..widgets import Banner, Card, PageHeader, button, label, page


def fmt_time(s: float) -> str:
    s = int(s)
    return f"{s // 60}:{s % 60:02d}"


class StepCard(Card):
    def __init__(self, no: int, title: str, text: str):
        super().__init__("", margins=(18, 16, 18, 16), spacing=8)
        head = QHBoxLayout()
        n = label(str(no), "StepNo")
        n.setAccessibleName(f"Step {no}")
        head.addWidget(n)
        head.addWidget(label(title, "CardTitle"), 1)
        self.body.addLayout(head)
        self.text = label(text, "Muted", wrap=True)
        self.body.addWidget(self.text)
        self.state = label("", "Hint", wrap=True)
        self.body.addWidget(self.state)
        self.body.addStretch(1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        self.body.addLayout(self.actions)


class GeneratePage(QWidget):
    showVideo = Signal(str)
    showProblems = Signal()
    showDoctor = Signal()
    showSettings = Signal()

    def __init__(self, state, generator, parent=None):
        super().__init__(parent)
        self.state, self.gen = state, generator
        self.t0 = 0.0
        self.last_output = ""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        w, lay = page()
        outer.addWidget(w)
        lay.addWidget(PageHeader("Generate", "Narrate first, check a quick 480p preview, then render the final video. "
                                             "The script is saved before every run."))
        self.banner = Banner()
        self.banner.action.connect(self._banner_action)
        lay.addWidget(self.banner)

        steps = QHBoxLayout()
        steps.setSpacing(14)
        self.c_narr = StepCard(1, "Narrate", "Kokoro reads each segment aloud and records where every sentence starts.")
        self.b_narr = button("Narrate", "mic", "primary")
        self.b_narr.setToolTip("Narrate (Ctrl+Shift+N)")
        self.b_narr.setShortcut("Ctrl+Shift+N")
        self.b_narr.clicked.connect(self.narrate)
        self.c_narr.actions.addWidget(self.b_narr)
        self.c_narr.actions.addStretch(1)
        self.c_prev = StepCard(2, "Render preview", "480p at 15 frames a second: the quickest look at timing and layout.")
        self.b_prev = button("Render preview", "play-circle", "primary")
        self.b_prev.setToolTip("Render a 480p preview (Ctrl+R)")
        self.b_prev.setShortcut("Ctrl+R")
        self.b_prev.clicked.connect(lambda: self.render("480p"))
        self.c_prev.actions.addWidget(self.b_prev)
        self.c_prev.actions.addStretch(1)
        self.c_final = StepCard(3, "Render final", "720p at 30 or 1080p at 60 frames a second. Scenes with characters "
                                                   "take a while: about 5 minutes per minute of video at 720p.")
        self.quality = QComboBox()
        self.quality.addItem("720p (medium)", "720p")
        self.quality.addItem("1080p (high)", "1080p")
        self.quality.setAccessibleName("Final quality")
        self.b_final = button("Render final", "film", "primary")
        self.b_final.clicked.connect(lambda: self.render(self.quality.currentData()))
        self.c_final.actions.addWidget(self.quality)
        self.c_final.actions.addWidget(self.b_final)
        self.c_final.actions.addStretch(1)
        for c in (self.c_narr, self.c_prev, self.c_final):
            steps.addWidget(c, 1)
        lay.addLayout(steps)

        run = Card("")
        top = QHBoxLayout()
        self.stage = label("Nothing running", "CardTitle")
        self.stage.setAccessibleName("Job status")
        top.addWidget(self.stage, 1)
        self.elapsed = label("", "Muted")
        top.addWidget(self.elapsed)
        self.cancel = button("Cancel", "stop", "danger")
        self.cancel.setToolTip("Stop the running job (Esc)")
        self.cancel.setShortcut("Esc")
        self.cancel.clicked.connect(self.gen.cancel)
        self.cancel.setEnabled(False)
        top.addWidget(self.cancel)
        run.body.addLayout(top)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setAccessibleName("Progress")
        run.body.addWidget(self.bar)
        self.detail = label("", "Muted", wrap=True)
        run.body.addWidget(self.detail)
        logrow = QHBoxLayout()
        logrow.addWidget(label("Log", "FieldLabel"))
        logrow.addStretch(1)
        self.copy = button("Copy log", "copy", "ghost")
        self.copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.log.toPlainText()))
        logrow.addWidget(self.copy)
        run.body.addLayout(logrow)
        self.log = QPlainTextEdit()
        self.log.setObjectName("Log")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        self.log.setAccessibleName("Engine log")
        self.log.setMinimumHeight(160)
        run.body.addWidget(self.log, 1)
        lay.addWidget(run, 1)

        self.tick = QTimer(self, interval=1000, timeout=self._tick)
        generator.started.connect(self._started)
        generator.line.connect(self._line)
        generator.progressed.connect(self._progress)
        generator.done.connect(self._done)
        state.projectChanged.connect(self.refresh)
        state.scriptChanged.connect(lambda *_: self.refresh())
        self.refresh()

    # ------------------------------------------------------------------ state
    def refresh(self):
        has = self.state.project is not None
        busy = self.gen.busy
        for b in (self.b_narr, self.b_prev, self.b_final, self.quality):
            b.setEnabled(has and not busy)
        if not has:
            for c in (self.c_narr, self.c_prev, self.c_final):
                c.state.setText("Open or create a project first.")
            return
        st = narration.status(self.state.script, self.state.project.audio_dir)
        ok = sum(1 for v in st.values() if v == "ok")
        stale = sum(1 for v in st.values() if v == "stale")
        if ok == len(st) and st:
            self.c_narr.state.setText(f"<span style='color:{T['success']}'>All {ok} segments narrated "
                                      f"({self.state.script.get('voice', 'af_heart')}).</span>")
        else:
            more = f", {stale} out of date" if stale else ""
            self.c_narr.state.setText(f"{ok} of {len(st)} segments narrated{more}.")
        p = self.state.project
        for c, q in ((self.c_prev, "480p"), (self.c_final, self.quality.currentData())):
            f = p.output_file(q)
            c.state.setText(f"Last: {f.name}, {time.strftime('%d %b %H:%M', time.localtime(f.stat().st_mtime))}"
                            if f.exists() else "Not rendered yet.")

    def _preflight(self, need_render: bool) -> bool:
        if self.state.project is None:
            return False
        errs = sm.errors(sm.validate(self.state.script))
        if errs:
            more = f" and {len(errs) - 1} more" if len(errs) > 1 else ""
            self.banner.show_message("error", "The script has errors",
                                     f"{errs[0].where(self.state.script)}: {errs[0].message}{more}. Fix them on the Script page first.",
                                     [("problems", "Show problems")])
            return False
        try:
            self.state.save()
        except OSError as e:
            self.banner.show_message("error", "The script could not be saved", str(e))
            return False
        if need_render:
            st = narration.status(self.state.script, self.state.project.audio_dir)
            todo = [k for k, v in st.items() if v != "ok"]
            if todo:
                box = QMessageBox(self)
                box.setWindowTitle("Narration is not up to date")
                box.setText(f"{len(todo)} of {len(st)} segments have no narration for the current words and voice.")
                box.setInformativeText("Without it those segments are silent and timed by estimate.")
                narr = box.addButton("Narrate first", QMessageBox.AcceptRole)
                anyway = box.addButton("Render anyway", QMessageBox.DestructiveRole)
                box.addButton(QMessageBox.Cancel)
                box.setDefaultButton(narr)
                box.exec()
                if box.clickedButton() is narr:
                    self.narrate()
                    return False
                if box.clickedButton() is not anyway:
                    return False
        return True

    # ------------------------------------------------------------------ actions
    def narrate(self):
        if self._preflight(False):
            self.gen.narrate(self.state.project)

    def render(self, quality: str):
        if self._preflight(True):
            self.gen.render(self.state.project, quality)

    def _banner_action(self, key):
        if key == "problems":
            self.showProblems.emit()
        elif key == "play":
            self.showVideo.emit(self.last_output)
        elif key == "folder":
            os.startfile(str(self.state.project.output_dir))  # noqa: S606 (Windows only, the user's own folder)
        elif key == "doctor":
            self.showDoctor.emit()
        elif key == "settings":
            self.showSettings.emit()

    # ------------------------------------------------------------------ job feedback
    def _started(self, kind, label_text):
        self.banner.hide()
        self.log.clear()
        self.bar.setValue(0)
        if kind in ("preview", "doctor"):
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, 1000)
        self.stage.setText(f"{label_text}...")
        self.detail.setText("Starting the engine")
        self.t0 = time.monotonic()
        self.elapsed.setText("0:00")
        self.tick.start()
        self.cancel.setEnabled(True)
        self.refresh()

    def _tick(self):
        self.elapsed.setText(fmt_time(time.monotonic() - self.t0))

    def _line(self, text):
        self.log.appendPlainText(text)

    def _progress(self, p):
        if self.bar.maximum():
            self.bar.setValue(int(p.fraction * 1000))
        self.stage.setText(p.stage)
        if p.detail:
            self.detail.setText(p.detail)

    def _done(self, kind, ok, failure, result):
        self.tick.stop()
        self.cancel.setEnabled(False)
        self.bar.setRange(0, 1000)
        took = fmt_time(time.monotonic() - self.t0)
        self.refresh()
        if kind in ("preview", "doctor"):
            self.stage.setText("Nothing running")
            self.detail.setText("")
            self.bar.setValue(0)
            return
        if ok:
            self.bar.setValue(1000)
            if kind == "narrate":
                self.stage.setText(f"Narration finished in {took}")
                self.banner.show_message("success", "Narration is ready",
                                         "Render a preview to see the video timed to it.")
            else:
                self.last_output = str(result)
                self.stage.setText(f"Rendered in {took}")
                self.detail.setText(str(result))
                self.banner.show_message("success", "The video is ready", str(result),
                                         [("play", "Play it"), ("folder", "Open folder")])
        else:
            self.stage.setText("Stopped" if failure.title == "Stopped" else "Failed")
            self.detail.setText(f"After {took}. The log below has the engine's own words." if self.log.blockCount() > 1
                                else "The engine did not start.")
            kind_b = "warning" if failure.title == "Stopped" else "error"
            acts = []
            if "engine Python" in failure.title:
                acts = [("settings", "Settings"), ("doctor", "Run the Doctor")]
            elif "script" in failure.title.lower() or "piece" in failure.title:
                acts = [("problems", "Show problems")]
            self.banner.show_message(kind_b, failure.title, failure.hint, acts)
