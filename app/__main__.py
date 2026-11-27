"""Start the app:  python -m app [project folder]"""
import sys


def main() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    # Per-monitor DPI awareness is Qt 6's default on Windows; keep fractional scales (125 %, 150 %) exact
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("Animated Video Generator")
    app.setOrganizationName("LocalAnimatedVideoGenerator")

    from .ui.state import AppState
    from .ui.theme import theme
    state = AppState()
    theme.install(app, state.settings.value("ui/theme", "system"))

    from .ui.main_window import MainWindow
    win = MainWindow(state)
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args:
        win.open_project(args[0])
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
