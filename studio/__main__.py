"""Start Video Studio.

    .venv-app\\Scripts\\pythonw -m studio             the desktop window (the web UI inside QtWebEngine)
    .venv-app\\Scripts\\python  -m studio --browser   the same UI in your browser (keeps running until Ctrl+C)
    ... --port 8765                                   a fixed port (default: a free one)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import webbrowser

from pathlib import Path

from . import APP_NAME, server

ICON = Path(__file__).resolve().parent / "assets" / "icon.ico"


def run_browser(port: int) -> int:
    srv = server.start(port)
    url = f"http://127.0.0.1:{srv.server_port}/"
    print(f"{APP_NAME} is running at {url}  (Ctrl+C to stop)", flush=True)
    webbrowser.open(url)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        srv.shutdown()
    return 0


def run_window(port: int) -> int:
    from PySide6.QtCore import QObject, QUrl, Signal, Slot
    from PySide6.QtGui import QColor, QIcon
    from PySide6.QtWebEngineCore import QWebEnginePage
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow

    if sys.platform == "win32":  # its own taskbar button and icon, not python's
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Brainwave.VideoStudio")
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(QIcon(str(ICON)))

    # one window at a time (one job queue, one GPU): a second start brings the open window to the front
    from PySide6.QtNetwork import QLocalServer, QLocalSocket

    key = "BrainwaveVideoStudio"
    probe = QLocalSocket()
    probe.connectToServer(key)
    if probe.waitForConnected(400):
        probe.write(b"show")
        probe.waitForBytesWritten(400)
        probe.disconnectFromServer()
        return 0
    QLocalServer.removeServer(key)  # a stale name left by a crash
    single = QLocalServer()
    single.listen(key)

    srv = server.start(port)
    server.State.windowed = True
    from . import settings

    settings.HOME.mkdir(parents=True, exist_ok=True)
    window_file = settings.HOME / "window.json"  # where `python -m studio.send` finds the open window
    window_file.write_text(json.dumps({"port": srv.server_port, "pid": os.getpid()}), encoding="utf-8")

    class Bridge(QObject):
        ask = Signal(str)
        ask_file = Signal(str, str)

        def __init__(self):
            super().__init__()
            self.answer: str | None = None
            self.ready = threading.Event()
            self.ask.connect(self.pick)
            self.ask_file.connect(self.pick_file)

        @Slot(str, str)
        def pick_file(self, title: str, kind: str) -> None:
            filters = {"pdf": "PDF (*.pdf)", "text": "Text, subtitles, Word (*.txt *.md *.srt *.vtt *.docx)"}
            flt = filters.get(kind, "Sources (*.pdf *.txt *.md *.srt *.vtt *.docx);;All files (*.*)")
            self.answer = QFileDialog.getOpenFileName(win, title, "", flt)[0] or None
            self.ready.set()

        def file_picker(self, title: str, kind: str):
            self.ready.clear()
            self.ask_file.emit(title, kind)
            self.ready.wait(600)
            return self.answer

        @Slot(str)
        def pick(self, title: str) -> None:
            self.answer = QFileDialog.getExistingDirectory(win, title) or None
            self.ready.set()

        def picker(self, title: str):  # called on the HTTP thread; the dialog runs on the GUI thread
            self.ready.clear()
            self.ask.emit(title)
            self.ready.wait(600)
            return self.answer

    class Page(QWebEnginePage):
        def acceptNavigationRequest(self, url, nav_type, is_main_frame):
            if url.host() not in ("127.0.0.1", "localhost") and url.scheme() in ("http", "https"):
                webbrowser.open(url.toString())  # links to the web open in the browser, not in the app
                return False
            return super().acceptNavigationRequest(url, nav_type, is_main_frame)

    bridge = Bridge()
    server.State.picker = bridge.picker
    server.State.file_picker = bridge.file_picker

    win = QMainWindow()
    win.setWindowTitle(APP_NAME)
    win.setWindowIcon(QIcon(str(ICON)))
    view = QWebEngineView()
    page = Page(view)
    page.setBackgroundColor(QColor("#0F1020" if app.styleHints().colorScheme().name == "Dark" else "#F5F3FF"))
    view.setPage(page)
    view.setUrl(QUrl(f"http://127.0.0.1:{srv.server_port}/"))
    win.setCentralWidget(view)
    def bring_to_front() -> None:
        conn = single.nextPendingConnection()
        if conn:
            conn.close()
        if win.isMinimized():
            win.showNormal()
        win.raise_()
        win.activateWindow()

    single.newConnection.connect(bring_to_front)
    win.resize(1440, 940)
    win.setMinimumSize(960, 640)
    win.show()
    code = app.exec()
    window_file.unlink(missing_ok=True)
    srv.shutdown()
    return code


def main() -> int:
    ap = argparse.ArgumentParser(prog="studio", description=f"{APP_NAME}: plain script to narrated video")
    ap.add_argument("--browser", action="store_true", help="open the UI in the browser instead of a window")
    ap.add_argument("--port", type=int, default=0)
    a = ap.parse_args()
    return run_browser(a.port) if a.browser else run_window(a.port)


if __name__ == "__main__":
    sys.exit(main())
