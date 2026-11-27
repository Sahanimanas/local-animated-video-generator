"""The left pane: the script's segments in order, with their sentence and piece counts and a mark for
segments that have problems. Its small toolbar shares the Edit menu's actions."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHeaderView, QLabel, QToolBar, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ..core import scriptmodel as sm
from . import icons
from .theme import theme


def _levels(script) -> dict:
    level = {}
    for p in sm.validate(script):
        if p.segment is not None and level.get(p.segment) != "error":
            level[p.segment] = p.level
    return level


def _mark(it, lv):
    if lv:
        it.setIcon(1, icons.icon("x-circle" if lv == "error" else "alert", theme.status("error" if lv == "error" else "warn")))
        it.setToolTip(1, "Has errors (see Problems)" if lv == "error" else "Has warnings (see Problems)")
    else:
        it.setIcon(1, QIcon())
        it.setToolTip(1, "")


def _counts(seg):
    n = len(seg.get("say", [])) if isinstance(seg.get("say"), list) else 0
    k = len(seg.get("visual", [])) if isinstance(seg.get("visual"), list) else 0
    return n, k, (f"0-{n - 1}" if n > 1 else str(max(n - 1, 0)))


class SegmentsPane(QWidget):
    selected = Signal(int)

    def __init__(self, state, actions: list, parent=None):
        super().__init__(parent)
        self.state = state
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 0, 8)
        lay.setSpacing(4)
        head = QLabel("Segments")
        head.setProperty("pane", True)
        lay.addWidget(head)
        self.tree = QTreeWidget()
        self.tree.setAccessibleName("Segments")
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["#", "Segment", "Sentences", "Pieces"])
        self.tree.headerItem().setToolTip(2, "Sentences, numbered from 0: a piece's \"at\" names one")
        hdr = self.tree.header()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tree.setIconSize(icons.SIZE)
        self.tree.currentItemChanged.connect(self._current)
        head.setBuddy(self.tree)
        lay.addWidget(self.tree, 1)
        bar = QToolBar()
        bar.setIconSize(icons.SIZE)
        bar.setToolButtonStyle(Qt.ToolButtonIconOnly)
        for a in actions:
            if a is None:
                bar.addSeparator()
            else:
                bar.addAction(a)
        lay.addWidget(bar)
        self._building = False

    def rebuild(self, keep: int | None = None):
        segs = self.state.segments if self.state.project else []
        level = _levels(self.state.script) if self.state.project else {}
        row = self.current() if keep is None else keep
        self._building = True
        self.tree.clear()
        for i, seg in enumerate(segs):
            n, k, rng = _counts(seg)
            it = QTreeWidgetItem([f"{i + 1}", str(seg.get("id", "?")), rng, str(k)])
            it.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
            it.setTextAlignment(3, Qt.AlignRight | Qt.AlignVCenter)
            _mark(it, level.get(i))
            it.setStatusTip(1, f"{seg.get('id', '')}: {n} sentences, {k} pieces, {seg.get('layout', 'stack')} layout")
            self.tree.addTopLevelItem(it)
        self._building = False
        if segs:
            row = min(max(row, 0), len(segs) - 1)
            self.tree.setCurrentItem(self.tree.topLevelItem(row))
            self.selected.emit(row)

    def current(self) -> int:
        it = self.tree.currentItem()
        return self.tree.indexOfTopLevelItem(it) if it else -1

    def refresh_counts(self):
        """Update the labels in place (while typing), keeping the selection and focus."""
        segs = self.state.segments
        if self.tree.topLevelItemCount() != len(segs):
            self.rebuild()
            return
        level = _levels(self.state.script)
        for i, seg in enumerate(segs):
            it = self.tree.topLevelItem(i)
            n, k, rng = _counts(seg)
            it.setText(1, str(seg.get("id", "?")))
            it.setText(2, rng)
            it.setText(3, str(k))
            _mark(it, level.get(i))

    def _current(self, it, _prev):
        if not self._building and it is not None:
            self.selected.emit(self.tree.indexOfTopLevelItem(it))
