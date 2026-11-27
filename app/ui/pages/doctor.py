"""Doctor: is everything the engine needs in place? Checks the engine Python, its packages, the fonts
(as Manim sees them), the Kokoro model, and the app's own pieces, each with a fix when it fails."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontDatabase
from PySide6.QtMultimedia import QMediaFormat
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QScrollArea, QVBoxLayout, QWidget

from .. import icons
from ..jobs import ENGINE, check_python
from ..theme import T, ui_font_family
from ..widgets import Banner, Card, PageHeader, button, label, page

STATUS = {"ok": ("check-circle", "success", "OK"), "warn": ("alert", "warning", "Warning"), "fail": ("x-circle", "danger", "Problem")}


class CheckRow(QWidget):
    def __init__(self, c: dict):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 6)
        lay.setSpacing(12)
        name, color, word = STATUS.get(c["status"], STATUS["warn"])
        ic = QLabel()
        ic.setPixmap(icons.pixmap(name, T[color], 20))
        ic.setFixedSize(22, 22)
        ic.setAccessibleName(word)
        lay.addWidget(ic, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        title = label(f"<b>{c['name']}</b> <span style='color:{T[color]}'>· {word}</span>")
        col.addWidget(title)
        d = label(c.get("detail", ""), "Muted", wrap=True)
        d.setTextInteractionFlags(Qt.TextSelectableByMouse)
        col.addWidget(d)
        if c.get("fix"):
            f = label(f"Fix: {c['fix']}", "", wrap=True)
            f.setStyleSheet(f"color: {T['text']}; background: {T['surface_alt']}; border-radius: 6px; padding: 6px 8px;")
            f.setTextInteractionFlags(Qt.TextSelectableByMouse)
            col.addWidget(f)
        lay.addLayout(col, 1)
        self.setAccessibleName(f"{c['name']}: {word}. {c.get('detail', '')}")


def local_checks(settings) -> list[dict]:
    out = []
    py = settings.engine_python
    bad = check_python(py)
    out.append({"group": "App", "name": "Engine Python", "status": "fail" if bad else "ok",
                "detail": py if not bad else f"not found: {py}", "fix": bad.hint if bad else ""})
    missing = [f for f in ("explainer.py", "characters.py", "look.py", "tts_kokoro.py") if not (ENGINE / f).exists()]
    src = (ENGINE / "SOURCE.txt")
    synced = ""
    if src.exists():
        lines = src.read_text(encoding="utf-8", errors="replace").splitlines()
        synced = next((ln for ln in lines if ln.startswith("synced:")), "")
    out.append({"group": "App", "name": "Engine files", "status": "fail" if missing else "ok",
                "detail": (f"missing: {', '.join(missing)}" if missing else f"engine/ has all four files. {synced}"),
                "fix": "Run scripts\\sync-engine.ps1 to copy them from the engine's repository." if missing else ""})
    fam = ui_font_family()
    out.append({"group": "App", "name": "Interface font", "status": "ok",
                "detail": f"{fam}" + ("" if fam == "Inter" else " (Inter is not installed; the app falls back to Segoe UI)")})
    try:
        codecs = QMediaFormat().supportedVideoCodecs(QMediaFormat.Decode)
        h264 = QMediaFormat.VideoCodec.H264 in codecs
    except Exception:  # noqa: BLE001
        h264 = True
    out.append({"group": "App", "name": "Video playback", "status": "ok" if h264 else "warn",
                "detail": "H.264 playback is available for the Preview page" if h264 else "this Qt build reports no H.264 decoder",
                "fix": "" if h264 else "Open the output folder and play the video in another player."})
    return out


class DoctorPage(QWidget):
    openSettings = Signal()

    def __init__(self, state, generator, parent=None):
        super().__init__(parent)
        self.state, self.gen = state, generator
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        w, lay = page()
        outer.addWidget(w)
        head = PageHeader("Doctor", "Checks everything the engine needs: the Python it runs on, its packages, the fonts "
                                    "and the Kokoro model.")
        self.run_btn = button("Run checks", "refresh", "primary")
        self.run_btn.clicked.connect(self.run)
        settings_btn = button("Settings", "sliders")
        settings_btn.clicked.connect(self.openSettings)
        head.right.addWidget(settings_btn)
        head.right.addWidget(self.run_btn)
        lay.addWidget(head)
        self.banner = Banner()
        lay.addWidget(self.banner)
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setAccessibleName("Checking")
        self.busy.hide()
        lay.addWidget(self.busy)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.body = QWidget()
        self.rows = QVBoxLayout(self.body)
        self.rows.setContentsMargins(0, 0, 8, 0)
        self.rows.setSpacing(12)
        self.rows.addStretch(1)
        scroll.setWidget(self.body)
        lay.addWidget(scroll, 1)
        generator.done.connect(self._done)
        generator.started.connect(lambda *_: self.run_btn.setEnabled(False))

    def run(self):
        if self.gen.busy:
            self.banner.show_message("info", "Another job is running", "The checks run when it finishes or is cancelled.")
            return
        self.show_checks(local_checks(self.state.settings), partial=True)
        if check_python(self.state.settings.engine_python):
            self.banner.show_message("error", "The engine Python was not found",
                                     "Run setup.ps1, or choose an interpreter in Settings, then run the checks again.")
            self.run_btn.setEnabled(True)
            return
        voice = self.state.script.get("voice", "af_heart") if self.state.project else "af_heart"
        self.busy.show()
        self.banner.show_message("info", "Checking the engine...", "Asking the engine Python what it has. A few seconds.")
        self.gen.doctor(voice)

    def _done(self, kind, ok, failure, result):
        self.run_btn.setEnabled(not self.gen.busy)
        if kind != "doctor":
            return
        self.busy.hide()
        checks = local_checks(self.state.settings)
        if ok:
            checks += result
        else:
            checks.append({"group": "Interpreter", "name": "Engine Python", "status": "fail", "detail": failure.title,
                           "fix": failure.hint})
        self.show_checks(checks)

    def show_checks(self, checks: list[dict], partial: bool = False):
        while self.rows.count() > 1:
            it = self.rows.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        groups: dict[str, list] = {}
        for c in checks:
            groups.setdefault(c["group"], []).append(c)
        for i, (g, cs) in enumerate(groups.items()):
            card = Card(g, margins=(18, 12, 18, 12), spacing=2)
            for c in cs:
                card.body.addWidget(CheckRow(c))
            self.rows.insertWidget(i, card)
        if partial:
            return
        fails = [c for c in checks if c["status"] == "fail"]
        warns = [c for c in checks if c["status"] == "warn"]
        if fails:
            self.banner.show_message("error", f"{len(fails)} problem{'s' if len(fails) > 1 else ''} to fix",
                                     "Each one says how below. Rendering or narration will fail until they are fixed.")
        elif warns:
            self.banner.show_message("warning", f"Ready, with {len(warns)} note{'s' if len(warns) > 1 else ''}",
                                     "Everything needed is there; the notes below explain what happens on first use.")
        else:
            self.banner.show_message("success", "Everything is ready", "Narration and rendering have all they need.")
