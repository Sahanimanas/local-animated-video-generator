"""The start screen, shown while no project is open: Start (new, open) and Recent, like the start pages of
Visual Studio Code or Office."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from ..core.project import Project
from . import icons
from .theme import heading_font, theme


def link(text: str, icon_name: str, tip: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setProperty("link", True)
    icons.bind(b, icon_name)
    b.setIconSize(icons.SIZE)
    b.setCursor(Qt.PointingHandCursor)
    b.setStatusTip(tip)
    b.setToolTip(tip)
    return b


class StartScreen(QWidget):
    newRequested = Signal()
    openRequested = Signal()
    openFolder = Signal(str)
    checkRequested = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        outer = QHBoxLayout(self)
        outer.setContentsMargins(48, 40, 48, 32)
        outer.addStretch(1)
        col = QVBoxLayout()
        col.setSpacing(0)
        outer.addLayout(col, 6)
        outer.addStretch(1)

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

        grid = QGridLayout()
        grid.setHorizontalSpacing(48)
        grid.setVerticalSpacing(8)
        start = QLabel("Start")
        start.setFont(heading_font(13))
        grid.addWidget(start, 0, 0, Qt.AlignTop)
        recent = QLabel("Recent")
        recent.setFont(heading_font(13))
        grid.addWidget(recent, 0, 1, Qt.AlignTop)

        links = QVBoxLayout()
        links.setSpacing(2)
        self.new_btn = link("New project...", "file-plus", "Start a video from the sample script (Ctrl+N)")
        self.open_btn = link("Open project...", "folder-open", "Open a folder that has a script.json (Ctrl+O)")
        self.check_btn = link("Check setup...", "pulse", "Check the engine Python, its packages, fonts and the voice model")
        self.new_btn.clicked.connect(self.newRequested)
        self.open_btn.clicked.connect(self.openRequested)
        self.check_btn.clicked.connect(self.checkRequested)
        for b in (self.new_btn, self.open_btn, self.check_btn):
            links.addWidget(b, 0, Qt.AlignLeft)
        links.addStretch(1)
        grid.addLayout(links, 1, 0)

        self.recent = QTreeWidget()
        self.recent.setAccessibleName("Recent projects")
        self.recent.setFrameShape(QTreeWidget.NoFrame)
        self.recent.setHeaderHidden(True)
        self.recent.setRootIsDecorated(False)
        self.recent.setColumnCount(2)
        self.recent.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.recent.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.recent.setTextElideMode(Qt.ElideMiddle)
        self.recent.setIconSize(icons.SIZE)
        self.recent.setCursor(Qt.PointingHandCursor)
        self.recent.setStyleSheet("QTreeWidget { background: transparent; } QTreeWidget::item { min-height: 28px; }")
        self.recent.itemActivated.connect(lambda it, _c=0: self.openFolder.emit(it.data(0, Qt.UserRole)))
        self.recent.setMinimumWidth(380)
        grid.addWidget(self.recent, 1, 1)
        self.empty = QLabel("No recent projects")
        self.empty.setProperty("muted", True)
        grid.addWidget(self.empty, 1, 1, Qt.AlignTop)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(1, 1)
        col.addLayout(grid, 1)
        theme.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.recent.clear()
        muted = QColor(theme.status("muted"))
        for folder in self.settings.recent():
            p = Path(folder)
            exists = Project.is_project(p)
            it = QTreeWidgetItem([p.name, str(p.parent) if exists else "missing"])
            it.setIcon(0, icons.icon("folder"))
            it.setForeground(1, muted)
            it.setData(0, Qt.UserRole, folder)
            it.setToolTip(0, folder)
            it.setToolTip(1, folder)
            if not exists:
                it.setFlags(it.flags() & ~Qt.ItemIsEnabled)
            self.recent.addTopLevelItem(it)
        has = self.recent.topLevelItemCount() > 0
        self.recent.setVisible(has)
        self.empty.setVisible(not has)
