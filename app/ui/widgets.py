"""Small building blocks shared by the pages: cards, banners, buttons, labelled fields."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QToolButton, QVBoxLayout,
                               QWidget)

from . import icons
from .theme import T


def button(text: str, icon: str | None = None, variant: str = "", tip: str = "", parent=None) -> QPushButton:
    b = QPushButton(text, parent)
    if variant:
        b.setProperty("variant", variant)
    if icon:
        color = "#FFFFFF" if variant == "primary" else (T["danger"] if variant == "danger" else T["text"])
        b.setIcon(icons.icon(icon, color))
        b.setIconSize(icons.ICON_SIZE)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    b.setAccessibleName(text or tip)
    return b


def icon_button(icon: str, tip: str, parent=None) -> QToolButton:
    """An icon-only button: still has a tooltip and an accessible name for screen readers."""
    b = QToolButton(parent)
    b.setIcon(icons.icon(icon, T["text"]))
    b.setIconSize(icons.ICON_SIZE)
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    b.setProperty("iconOnly", True)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.StrongFocus)
    return b


def label(text: str = "", obj: str = "", wrap: bool = False, parent=None) -> QLabel:
    lb = QLabel(text, parent)
    if obj:
        lb.setObjectName(obj)
    lb.setWordWrap(wrap)
    return lb


class Card(QFrame):
    def __init__(self, title: str = "", parent=None, margins=(18, 16, 18, 16), spacing=10):
        super().__init__(parent)
        self.setObjectName("Card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(spacing)
        if title:
            self.title = label(title, "CardTitle")
            self.body.addWidget(self.title)


class Field(QWidget):
    """A visible label above its control (never a placeholder-only label), with an optional hint below."""

    def __init__(self, text: str, control: QWidget, hint: str = "", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.label = label(text, "FieldLabel")
        self.label.setBuddy(control)
        lay.addWidget(self.label)
        lay.addWidget(control)
        self.control = control
        self.hint = label(hint, "Hint", wrap=True)
        self.hint.setVisible(bool(hint))
        lay.addWidget(self.hint)
        if not control.accessibleName():
            control.setAccessibleName(text.replace("&", ""))


class Banner(QFrame):
    """A message box inside the page: error, warning, success or info, with up to two actions."""
    action = Signal(str)
    ICON = {"error": ("x-circle", "danger"), "warning": ("alert", "warning"), "success": ("check-circle", "success"),
            "info": ("info", "primary")}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Banner")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(12)
        self.icon = QLabel()
        self.icon.setFixedSize(22, 22)
        self.icon.setAlignment(Qt.AlignTop)
        lay.addWidget(self.icon, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(3)
        self.title = label("", "BannerTitle", wrap=True)
        self.text = label("", "", wrap=True)
        self.text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        col.addWidget(self.title)
        col.addWidget(self.text)
        lay.addLayout(col, 1)
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(8)
        lay.addLayout(self.buttons)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self.hide()

    def show_message(self, kind: str, title: str, text: str = "", actions: list[tuple[str, str]] | None = None):
        self.setProperty("kind", kind)
        name, color = self.ICON[kind]
        self.icon.setPixmap(icons.pixmap(name, T[color], 20))
        self.icon.setAccessibleName(kind)
        self.title.setText(title)
        self.text.setText(text)
        self.text.setVisible(bool(text))
        while self.buttons.count():
            w = self.buttons.takeAt(0).widget()
            if w:
                w.deleteLater()
        for key, caption in actions or []:
            b = button(caption)
            b.clicked.connect(lambda _=False, k=key: self.action.emit(k))
            self.buttons.addWidget(b)
        self.style().unpolish(self)
        self.style().polish(self)
        for w in self.findChildren(QLabel):
            w.style().unpolish(w)
            w.style().polish(w)
        self.show()


class PageHeader(QWidget):
    def __init__(self, title: str, sub: str = "", parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title = label(title, "PageTitle")
        self.title.setAccessibleName(title)
        self.sub = label(sub, "PageSub", wrap=True)
        col.addWidget(self.title)
        col.addWidget(self.sub)
        lay.addLayout(col, 1)
        self.right = QHBoxLayout()
        self.right.setSpacing(8)
        lay.addLayout(self.right)


def page(parent=None) -> tuple[QWidget, QVBoxLayout]:
    w = QWidget(parent)
    w.setObjectName("Page")
    lay = QVBoxLayout(w)
    lay.setContentsMargins(28, 22, 28, 22)
    lay.setSpacing(16)
    return w, lay


def hline() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.HLine)
    f.setStyleSheet(f"color: {T['border']}; background: {T['border']}; max-height: 1px; border: none;")
    return f
