"""A JSON text editor: monospace, colour for keys, strings and numbers, two-space indents on Tab."""
from __future__ import annotations

import json
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import QPlainTextEdit

from .theme import mono_family


class JsonHighlighter(QSyntaxHighlighter):
    RULES = [
        (re.compile(r'"(?:[^"\\]|\\.)*"(?=\s*:)'), "#7A2E8E", False),   # keys
        (re.compile(r'(?<=:)\s*"(?:[^"\\]|\\.)*"'), "#0E6B3B", False),  # string values
        (re.compile(r'(?<=[\[,])\s*"(?:[^"\\]|\\.)*"'), "#0E6B3B", False),
        (re.compile(r"-?\b\d+(?:\.\d+)?\b"), "#9A4A06", False),
        (re.compile(r"\b(?:true|false|null)\b"), "#0A55EB", True),
    ]

    def __init__(self, doc):
        super().__init__(doc)
        self.formats = []
        for rx, color, bold in self.RULES:
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.DemiBold)
            self.formats.append((rx, f))

    def highlightBlock(self, text):
        for rx, f in self.formats:
            for m in rx.finditer(text):
                self.setFormat(m.start(), m.end() - m.start(), f)


class JsonEdit(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("code", True)
        f = QFont(mono_family(), 10)
        f.setStyleHint(QFont.Monospace)
        self.setFont(f)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabChangesFocus(False)
        self.hl = JsonHighlighter(self.document())

    def keyPressEvent(self, e):
        # Tab indents; Ctrl+Tab / Esc then Tab leave the editor, so keyboard users are never trapped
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
        if self.property("invalid") != bad:
            self.setProperty("invalid", bad)
            self.style().unpolish(self)
            self.style().polish(self)


def dump_pieces(pieces: list) -> str:
    """One piece per line, like the engine's own scripts: easy to read, reorder and comment on."""
    if not pieces:
        return "[\n]"
    return "[\n" + ",\n".join("  " + json.dumps(p, ensure_ascii=False) for p in pieces) + "\n]"
