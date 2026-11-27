"""The look: Qt's native "windows11" style, following the system light or dark scheme (or the one chosen
in View > Theme), the Windows UI font, and the brand blue as the accent. Style sheets only for the few
things the native style has no say in (the primary button, link buttons, muted labels)."""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

BRAND = "#0A55EB"          # primary action fill and text selection; white text on it is 5.9:1
BRAND_ON_DARK = "#5A93FF"  # the accent lifted for dark mode, so marks and outlines keep 3:1 on the dark window

# Windows 11 status colours; each keeps 4.5:1 on its window background
STATUS = {
    False: {"ok": "#0F7B0F", "warn": "#8A5100", "error": "#C42B1C", "muted": "#5C5C5C", "link": BRAND},
    True: {"ok": "#6CCB5F", "warn": "#FCE100", "error": "#FF99A4", "muted": "#C5C5C5", "link": "#99BFFF"},
}


def _family(*names: str) -> str:
    fams = set(QFontDatabase.families())
    return next((n for n in names if n in fams), names[-1])


def ui_family() -> str:
    return _family("Segoe UI Variable Text", "Segoe UI")


def display_family() -> str:
    return _family("Segoe UI Variable Display", "Segoe UI")


def mono_family() -> str:
    return _family("Cascadia Mono", "Consolas", "Courier New")


def mono_font(pt: float = 9) -> QFont:
    f = QFont(mono_family())
    f.setPointSizeF(pt)
    f.setStyleHint(QFont.Monospace)
    return f


def heading_font(pt: float, weight=QFont.DemiBold) -> QFont:
    f = QFont(display_family())
    f.setPointSizeF(pt)
    f.setWeight(weight)
    return f


class Theme(QObject):
    """The app's one theme: install() once, set_mode("system" | "light" | "dark"), `changed` when colours change."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.mode = "system"
        self.app: QApplication | None = None

    def install(self, app: QApplication, mode: str = "system") -> None:
        self.app = app
        if "windows11" in [k.lower() for k in QStyleFactory.keys()]:
            app.setStyle(QStyleFactory.create("windows11"))
        else:
            app.setStyle("Fusion")
        f = QFont(ui_family())
        f.setPointSizeF(9)
        app.setFont(f)
        app.styleHints().colorSchemeChanged.connect(lambda *_: self._repaint())
        self.set_mode(mode)

    def set_mode(self, mode: str) -> None:
        self.mode = mode if mode in ("light", "dark") else "system"
        hints = self.app.styleHints()
        target = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}.get(self.mode, Qt.ColorScheme.Unknown)
        if hasattr(hints, "setColorScheme"):
            hints.setColorScheme(target)  # Unknown: follow Windows
        self._repaint()

    @property
    def dark(self) -> bool:
        if self.app is None:
            return False
        return self.app.palette().color(QPalette.Window).lightness() < 128

    def accent(self) -> str:
        return BRAND_ON_DARK if self.dark else BRAND

    def fg(self) -> str:
        return self.app.palette().color(QPalette.WindowText).name() if self.app else "#1A1A1A"

    def status(self, key: str) -> str:
        return STATUS[self.dark][key]

    def _repaint(self) -> None:
        if self.app is None:
            return
        self.app.processEvents()
        pal = self.app.palette()
        for group in (QPalette.Active, QPalette.Inactive):
            pal.setColor(group, QPalette.Accent, QColor(self.accent()))
            pal.setColor(group, QPalette.Highlight, QColor(BRAND))
            pal.setColor(group, QPalette.HighlightedText, QColor("#FFFFFF"))
            pal.setColor(group, QPalette.Link, QColor(STATUS[self.dark]["link"]))
        self.app.setPalette(pal)
        self.app.setStyleSheet(STYLE.format(brand=BRAND, hover="#0848C8", press="#063BA3",
                                            muted=STATUS[self.dark]["muted"]))
        self.changed.emit()


# Small touches only; everything else is drawn by the native style.
STYLE = """
QPushButton[primary="true"] {{
    background: {brand}; color: #FFFFFF; border: 1px solid {brand}; border-radius: 4px;
    padding: 5px 16px; min-height: 18px; }}
QPushButton[primary="true"]:hover {{ background: {hover}; border-color: {hover}; }}
QPushButton[primary="true"]:pressed {{ background: {press}; border-color: {press}; }}
QPushButton[primary="true"]:focus {{ border: 2px solid palette(window-text); padding: 4px 15px; }}
QPushButton[primary="true"]:disabled {{ background: #9DB5EA; border-color: #9DB5EA; color: #FFFFFF; }}
QPushButton[link="true"] {{ border: 1px solid transparent; background: transparent; color: palette(link);
    text-align: left; padding: 3px 4px; }}
QPushButton[link="true"]:hover {{ text-decoration: underline; }}
QPushButton[link="true"]:focus {{ border: 1px solid palette(window-text); border-radius: 4px; }}
QLabel[muted="true"] {{ color: {muted}; }}
QLabel[pane="true"] {{ font-weight: 600; }}
"""

theme = Theme()
