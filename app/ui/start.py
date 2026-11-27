"""The start screen, shown while no project is open: Start (new, open, check setup) beside Recent, a table of
the last projects (title, folder, modified), like the start pages of Visual Studio Code or Office."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication
from PySide6.QtWidgets import (QHBoxLayout, QHeaderView, QLabel, QMenu, QPushButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from ..core.project import SCRIPT, Project
from . import icons
from .theme import heading_font, theme

CONTENT_WIDTH = 1040


def link(text: str, icon_name: str, tip: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setProperty("link", True)
    icons.bind(b, icon_name)
    b.setIconSize(icons.SIZE)
    b.setCursor(Qt.PointingHandCursor)
    b.setStatusTip(tip)
    b.setToolTip(tip)
    return b


def project_title(folder: Path) -> str:
    """The script's title ("concept"), or the folder's name when the script cannot be read."""
    try:
        data = json.loads((folder / SCRIPT).read_text(encoding="utf-8"))
        title = str(data.get("concept") or data.get("header") or "").strip()
        return title or folder.name
    except (OSError, ValueError):
        return folder.name


class StartScreen(QWidget):
    newRequested = Signal()
    openRequested = Signal()
    openFolder = Signal(str)
    checkRequested = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        outer = QHBoxLayout(self)
        outer.setContentsMargins(32, 48, 32, 24)
        content = QWidget()
        content.setMaximumWidth(CONTENT_WIDTH)
        outer.addStretch(1)
        outer.addWidget(content, 100)
        outer.addStretch(1)
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)

        title_row = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(icons.app_mark(40))
        mark.setFixedSize(40, 40)
        title_row.addWidget(mark)
        title_row.addSpacing(12)
        title = QLabel("Animated Video Generator")
        title.setFont(heading_font(20, QFont.Normal))
        title_row.addWidget(title)
        title_row.addStretch(1)
        col.addLayout(title_row)
        col.addSpacing(32)

        row = QHBoxLayout()
        row.setSpacing(48)
        start = QVBoxLayout()
        start.setContentsMargins(0, 0, 0, 0)
        start.setSpacing(2)
        h = QLabel("Start")
        h.setFont(heading_font(13))
        start.addWidget(h)
        start.addSpacing(6)
        self.new_btn = link("New project...", "file-plus", "Start a video from the sample script (Ctrl+N)")
        self.open_btn = link("Open project...", "folder-open", "Open a folder that has a script.json (Ctrl+O)")
        self.check_btn = link("Check setup...", "pulse", "Check the engine Python, its packages, fonts and the voice model")
        self.new_btn.clicked.connect(self.newRequested)
        self.open_btn.clicked.connect(self.openRequested)
        self.check_btn.clicked.connect(self.checkRequested)
        for b in (self.new_btn, self.open_btn, self.check_btn):
            start.addWidget(b, 0, Qt.AlignLeft)
        start.addStretch(1)
        side = QWidget()
        side.setLayout(start)
        side.setFixedWidth(180)
        row.addWidget(side)

        recent_col = QVBoxLayout()
        recent_col.setSpacing(0)
        h = QLabel("Recent")
        h.setFont(heading_font(13))
        recent_col.addWidget(h)
        recent_col.addSpacing(6)
        self.recent = QTreeWidget()
        self.recent.setAccessibleName("Recent projects")
        self.recent.setRootIsDecorated(False)
        self.recent.setUniformRowHeights(True)
        self.recent.setColumnCount(3)
        self.recent.setHeaderLabels(["Name", "Folder", "Modified"])
        hdr = self.recent.header()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, QHeaderView.Interactive)
        hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hdr.resizeSection(0, 250)
        self.recent.setTextElideMode(Qt.ElideMiddle)
        self.recent.setIconSize(icons.SIZE)
        self.recent.setStyleSheet("QTreeWidget::item { min-height: 28px; }")
        self.recent.itemActivated.connect(lambda it, _c=0: self.openFolder.emit(it.data(0, Qt.UserRole)))
        self.recent.setContextMenuPolicy(Qt.CustomContextMenu)
        self.recent.customContextMenuRequested.connect(self._menu)
        self.recent.setToolTip("Double-click or Enter opens a project; right-click for more")
        recent_col.addWidget(self.recent, 1)
        self.empty = QLabel("No recent projects")
        self.empty.setProperty("muted", True)
        recent_col.addWidget(self.empty)
        recent_col.addStretch(1)
        row.addLayout(recent_col, 1)
        col.addLayout(row, 1)
        theme.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.recent.clear()
        muted = QColor(theme.status("muted"))
        for folder in self.settings.recent():
            p = Path(folder)
            if Project.is_project(p):
                mtime = (p / SCRIPT).stat().st_mtime
                it = QTreeWidgetItem([project_title(p), str(p), time.strftime("%d %b %Y, %H:%M", time.localtime(mtime))])
            else:
                it = QTreeWidgetItem([p.name, str(p), "missing"])
                it.setFlags(it.flags() & ~Qt.ItemIsEnabled)
            it.setIcon(0, icons.icon("folder"))
            it.setForeground(1, muted)
            it.setForeground(2, muted)
            it.setData(0, Qt.UserRole, folder)
            for c in range(3):
                it.setToolTip(c, folder)
            self.recent.addTopLevelItem(it)
        has = self.recent.topLevelItemCount() > 0
        # as tall as its rows (up to 12), so a short list does not leave an empty white box
        rows = min(self.recent.topLevelItemCount(), 12)
        row_h = max(self.recent.sizeHintForRow(0), 28) if has else 28
        self.recent.setFixedHeight(self.recent.header().sizeHint().height() + rows * row_h + 2 * self.recent.frameWidth() + 2)
        self.recent.setVisible(has)
        self.empty.setVisible(not has)

    def _menu(self, pos):
        it = self.recent.itemAt(pos)
        if it is None:
            return
        folder = it.data(0, Qt.UserRole)
        m = QMenu(self)
        o = m.addAction("&Open")
        o.setEnabled(Project.is_project(Path(folder)))
        o.triggered.connect(lambda: self.openFolder.emit(folder))
        show = m.addAction("Open in &Explorer")
        show.setEnabled(Path(folder).exists())
        show.triggered.connect(lambda: os.startfile(folder))  # noqa: S606
        m.addAction("&Copy Path").triggered.connect(lambda: QGuiApplication.clipboard().setText(folder))
        m.addSeparator()
        rm = m.addAction("&Remove from List")
        rm.triggered.connect(lambda: (self.settings.remove_recent(folder), self.refresh()))
        m.exec(self.recent.viewport().mapToGlobal(pos))
