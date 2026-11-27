"""Screenshots of the app, drawn off screen with the real Windows style (no window appears):

    .venv-app\Scripts\python tests\screenshots.py <project folder> [--live-render]

Saves docs/screenshots/*.png: the start screen, the main window in light and dark, the Output panel while
a render runs (with --live-render: a 480p render that is stopped part-way), and the dialogs.
"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
WORK = ROOT / "tests" / "_work"
WORK.mkdir(parents=True, exist_ok=True)
if "LAVG_SETTINGS" not in os.environ:  # a fresh settings file, so Recent shows only this run's projects
    (WORK / "shots-settings.ini").unlink(missing_ok=True)
    os.environ["LAVG_SETTINGS"] = str(WORK / "shots-settings.ini")

from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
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


def offscreen(w):
    w.setAttribute(Qt.WA_DontShowOnScreen)
    w.show()
    return w


def save(w, name):
    pump(300)
    path = OUT / f"{name}.png"
    w.grab().save(str(path))
    print("saved", path)


def main() -> int:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    folder = Path(sys.argv[1]).resolve()
    live = "--live-render" in sys.argv
    app = QApplication(sys.argv)
    from app.ui.state import AppState
    from app.ui.theme import theme
    state = AppState()
    theme.install(app, "light")
    from app.ui.dialogs import CheckSetupDialog, NewProjectDialog, OptionsDialog
    from app.ui.main_window import MainWindow

    for extra in (WORK / "e2e" / "the-pythagorean-theorem", folder):
        if extra.exists():
            state.settings.add_recent(str(extra))
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    win = offscreen(MainWindow(state, interactive=False))
    win.resize(1440, 900)
    save(win, "01-start")

    win.open_project(str(folder))
    seg = win.segments.tree
    seg.setCurrentItem(seg.topLevelItem(1))
    ed = win.editor.form.visual
    ed.setFocus()
    cur = ed.textCursor()
    cur.movePosition(QTextCursor.MoveOperation.Start)
    cur.movePosition(QTextCursor.MoveOperation.Down, n=3)
    ed.setTextCursor(cur)
    save(win, "02-main-light")
    theme.set_mode("dark")
    save(win, "03-main-dark")
    theme.set_mode("light")

    if live:
        win.render("480p")
        wait_for(lambda: win.progress.value() > 380 or not win.gen.busy, 600)
        save(win, "04-output-running")
        win.output.full_action.setChecked(True)
        save(win, "04b-output-full-log")
        win.output.full_action.setChecked(False)
        win.gen.cancel()
        wait_for(lambda: not win.gen.busy, 30)
        pump(500)

    win.editor.setCurrentIndex(1)
    save(win, "05-raw-json")
    win.editor.setCurrentIndex(0)

    menu = win.editor.form.insert.menu()
    menu.popup(win.editor.form.insert.mapToGlobal(win.editor.form.insert.rect().bottomLeft()))
    pump(200)
    sub = menu.actions()[3].menu()
    sub.popup(menu.mapToGlobal(menu.rect().topRight()))
    pump(300)
    save(sub, "06-insert-piece-menu")
    sub.hide()
    menu.hide()

    dlg = offscreen(CheckSetupDialog(state, win.gen, win))
    dlg.run()
    wait_for(lambda: not win.gen.busy, 60)
    save(dlg, "07-check-setup")
    dlg.close()
    dlg = offscreen(OptionsDialog(state, win))
    save(dlg, "08-options")
    dlg.close()
    dlg = offscreen(NewProjectDialog(win))
    save(dlg, "09-new-project")
    dlg.close()

    state._set_dirty(False)
    win.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
