"""Screenshots of every page, headless:

    set QT_QPA_PLATFORM=offscreen
    set LAVG_ENGINE_PYTHON=C:\\path\\to\\engine\\python.exe
    .venv-app\\Scripts\\python tests\\screenshots.py [project folder] [--live-render]

Opens the project (a fresh copy of the sample if none is given), visits each page and saves
docs/screenshots/<nn>-<page>.png. With --live-render it starts a 480p render and captures the Generate
page part-way through, then cancels it.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
WORK = ROOT / "tests" / "_work"
WORK.mkdir(parents=True, exist_ok=True)
if "LAVG_SETTINGS" not in os.environ:  # a fresh settings file, so the recent list shows only this run
    (WORK / "shots-settings.ini").unlink(missing_ok=True)
    os.environ["LAVG_SETTINGS"] = str(WORK / "shots-settings.ini")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QTextCursor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

OUT = ROOT / "docs" / "screenshots"


def pump(ms: int):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_for(cond, timeout_s: float):
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        if cond():
            return True
        pump(100)
    return False


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    live = "--live-render" in sys.argv
    app = QApplication(sys.argv)
    from app.ui import theme
    theme.apply(app)
    from app.ui.main_window import MainWindow
    from app.ui.pages.projects import NewProjectDialog

    if args:
        folder = Path(args[0])
    else:
        folder = Path(tempfile.mkdtemp(prefix="shots-", dir=WORK)) / "the-pythagorean-theorem"
    win = MainWindow()
    win.resize(1360, 860)
    win.show()
    OUT.mkdir(parents=True, exist_ok=True)

    def shot(name):
        pump(250)
        win.grab().save(str(OUT / f"{name}.png"))
        print("saved", OUT / f"{name}.png")

    if args:
        win.open_project(str(folder))
    else:
        win.create_project(str(folder), "The Pythagorean theorem")
    win.go("projects")
    shot("01-projects")

    dlg = NewProjectDialog(win)
    dlg.show()
    pump(250)
    dlg.grab().save(str(OUT / "02-new-project.png"))
    print("saved", OUT / "02-new-project.png")
    dlg.close()

    win.go("script")
    sp = win.pages["script"]
    sp.list.setCurrentRow(1)
    sp.editor.visual.setFocus()
    cur = sp.editor.visual.textCursor()
    cur.movePosition(QTextCursor.MoveOperation.Start)
    cur.movePosition(QTextCursor.MoveOperation.Down)
    sp.editor.visual.setTextCursor(cur)
    shot("03-script-segments")
    scroll = sp.editor.parentWidget().parentWidget()  # the QScrollArea round the segment editor
    scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
    shot("03b-script-pieces")
    menu = sp.editor.insert.menu()
    menu.popup(sp.editor.insert.mapToGlobal(sp.editor.insert.rect().bottomLeft()))
    pump(200)
    sub = menu.actions()[3].menu()  # Characters and scenes
    sub.popup(menu.mapToGlobal(menu.rect().topRight()))
    pump(300)
    menu.grab().save(str(OUT / "04-insert-piece-menu.png"))
    sub.grab().save(str(OUT / "04b-insert-piece-submenu.png"))
    print("saved", OUT / "04-insert-piece-menu.png")
    sub.hide()
    menu.hide()
    sp.tabs.setCurrentIndex(1)
    shot("05-script-raw-json")
    sp.tabs.setCurrentIndex(2)
    shot("06-script-problems")
    sp.tabs.setCurrentIndex(0)

    win.go("voice")
    shot("07-voice")
    win.go("generate")
    shot("08-generate")
    if live:
        gp = win.pages["generate"]
        gp.render("480p")
        wait_for(lambda: gp.bar.value() > 350 or not win.gen.busy, 600)
        shot("09-generate-rendering")
        win.gen.cancel()
        wait_for(lambda: not win.gen.busy, 30)
        pump(500)
    win.go("preview")
    pump(1500)
    shot("10-preview")
    win.go("doctor")
    win.pages["doctor"].run()
    wait_for(lambda: not win.gen.busy, 60)
    shot("11-doctor")
    win.go("settings")
    shot("12-settings")
    # a failure, as the user sees it: the engine Python is missing
    keep = win.state.settings.engine_python
    win.state.settings.engine_python = r"C:\missing\python.exe"
    win.go("generate")
    win.pages["generate"].narrate()
    wait_for(lambda: not win.gen.busy, 10)
    shot("13-generate-error")
    win.state.settings.engine_python = keep
    win.state._set_dirty(False)
    win.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
