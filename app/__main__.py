"""Start the app:  python -m app [project folder]"""
import sys
from pathlib import Path


def main() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("Animated Video Generator")
    app.setOrganizationName("LocalAnimatedVideoGenerator")

    from .ui import theme
    theme.load_bundled_fonts(Path(__file__).parent / "assets" / "fonts")
    theme.apply(app)

    from .ui.main_window import MainWindow
    win = MainWindow()
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args:
        win.open_project(args[0])
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
