"""Text editors: JSON with colour for keys, strings and numbers, and the narration editor whose gutter
shows each sentence's number (the number pieces are cued to)."""
from __future__ import annotations

import json
import re

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QSyntaxHighlighter, QTextCharFormat, QTextOption
from PySide6.QtWidgets import QPlainTextEdit, QWidget

from .theme import mono_font, theme

COLORS = {  # (light, dark)
    "key": ("#7A2E8E", "#D7A6E8"),
    "string": ("#0B6A2E", "#9CDCAE"),
    "number": ("#8A4A00", "#F2C38B"),
    "literal": ("#0A55EB", "#99BFFF"),
}


class JsonHighlighter(QSyntaxHighlighter):
    RULES = [
        (re.compile(r'"(?:[^"\\]|\\.)*"(?=\s*:)'), "key"),
        (re.compile(r'(?<=:)\s*"(?:[^"\\]|\\.)*"'), "string"),
        (re.compile(r'(?<=[\[,])\s*"(?:[^"\\]|\\.)*"'), "string"),
        (re.compile(r"-?\b\d+(?:\.\d+)?\b"), "number"),
        (re.compile(r"\b(?:true|false|null)\b"), "literal"),
    ]

    def __init__(self, doc):
        super().__init__(doc)
        self.formats = {}
        self.recolor()
        theme.changed.connect(self.recolor)

    def recolor(self):
        for name, (light, dark) in COLORS.items():
            f = QTextCharFormat()
            f.setForeground(QColor(dark if theme.dark else light))
            self.formats[name] = f
        self.rehighlight()

    def highlightBlock(self, text):
        for rx, name in self.RULES:
            for m in rx.finditer(text):
                self.setFormat(m.start(), m.end() - m.start(), self.formats[name])


class JsonEdit(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(mono_font(9.5))
        # long pieces wrap at the editor's width instead of running off behind a scrollbar
        self.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setTabChangesFocus(False)
        self.hl = JsonHighlighter(self.document())
        self._bad = False

    def keyPressEvent(self, e):
        # Tab indents; Esc moves focus on, so keyboard users are never trapped in the editor
        if e.key() == Qt.Key_Tab and not e.modifiers():
            self.insertPlainText("  ")
            return
        if e.key() == Qt.Key_Escape:
            self.focusNextChild()
            return
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            line = self.textCursor().block().text()
            indent = len(line) - len(line.lstrip(" "))
            if line.rstrip().endswith(("{", "[")):
                indent += 2
            super().keyPressEvent(e)
            self.insertPlainText(" " * indent)
            return
        super().keyPressEvent(e)

    def set_invalid(self, bad: bool):
        """A red frame while the text is not valid JSON."""
        if bad != self._bad:
            self._bad = bad
            self.setStyleSheet(f"QPlainTextEdit {{ border: 1px solid {theme.status('error')}; border-radius: 4px; }}" if bad else "")


class _Gutter(QWidget):
    def __init__(self, edit):
        super().__init__(edit)
        self.edit = edit

    def sizeHint(self):
        return QSize(self.edit.gutter_width(), 0)

    def paintEvent(self, e):
        self.edit.paint_gutter(e)


class SentenceEdit(QPlainTextEdit):
    """One sentence per line; the gutter numbers the sentences from 0, skipping blank lines, which is the
    number a piece's "at" refers to."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTabChangesFocus(True)
        self.gutter = _Gutter(self)
        self.blockCountChanged.connect(self._margins)
        self.updateRequest.connect(self._update_gutter)
        self.textChanged.connect(self.gutter.update)
        self._margins()

    def gutter_width(self) -> int:
        return 12 + self.fontMetrics().horizontalAdvance("00")

    def _margins(self, *_):
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def _update_gutter(self, rect, dy):
        if dy:
            self.gutter.scroll(0, dy)
        else:
            self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        cr = self.contentsRect()
        self.gutter.setGeometry(QRect(cr.left(), cr.top(), self.gutter_width(), cr.height()))

    def paint_gutter(self, e):
        p = QPainter(self.gutter)
        pal = self.palette()
        p.fillRect(e.rect(), pal.color(QPalette.AlternateBase))
        p.setPen(QColor(theme.accent()))
        f = QFont(self.font())
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        n = 0
        block = self.document().firstBlock()
        while block.isValid():
            if block.text().strip():
                geo = self.blockBoundingGeometry(block).translated(self.contentOffset())
                if geo.bottom() >= e.rect().top() and geo.top() <= e.rect().bottom() and block.isVisible():
                    p.drawText(0, int(geo.top()), self.gutter.width() - 6, self.fontMetrics().height(),
                               Qt.AlignRight, str(n))
                n += 1
            block = block.next()
        p.end()


def dump_pieces(pieces: list) -> str:
    """One piece per line, like the engine's own scripts: easy to read, reorder and compare."""
    if not pieces:
        return "[\n]"
    return "[\n" + ",\n".join("  " + json.dumps(p, ensure_ascii=False) for p in pieces) + "\n]"
