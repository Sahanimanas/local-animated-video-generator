"""Preview: play the project's finished videos in the app, and open the output folder."""
from __future__ import annotations

import os
import time
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QSlider, QSplitter,
                               QStackedLayout, QVBoxLayout, QWidget)

from .. import icons
from ..theme import T
from ..widgets import Card, PageHeader, button, icon_button, label, page


def mmss(ms: int) -> str:
    s = max(0, ms) // 1000
    return f"{s // 60}:{s % 60:02d}"


class PreviewPage(QWidget):
    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        w, lay = page()
        outer.addWidget(w)
        head = PageHeader("Preview", "The project's videos, newest first. Space plays and pauses; the arrow keys skip 5 seconds.")
        self.open_folder = button("Open output folder", "external")
        self.open_folder.clicked.connect(self.reveal)
        head.right.addWidget(self.open_folder)
        lay.addWidget(head)

        split = QSplitter(Qt.Horizontal)
        left = Card("Videos", margins=(14, 14, 14, 14))
        self.list = QListWidget()
        self.list.setAccessibleName("Rendered videos")
        self.list.setIconSize(icons.ICON_SIZE)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideMiddle)
        self.list.currentItemChanged.connect(lambda it, _=None: self.load(it.data(Qt.UserRole)) if it else None)
        left.body.addWidget(self.list, 1)
        self.empty = label("No videos yet. Render one on the Generate page.", "Hint", wrap=True)
        left.body.addWidget(self.empty)
        refresh = button("Refresh", "refresh", "ghost")
        refresh.clicked.connect(self.refresh)
        left.body.addWidget(refresh, 0, Qt.AlignLeft)
        left.setMinimumWidth(240)
        split.addWidget(left)

        right = Card("", margins=(14, 14, 14, 14))
        screen = QFrame()
        screen.setObjectName("VideoFrame")
        screen.setMinimumSize(480, 270)
        self.screen = QStackedLayout(screen)
        self.poster = QLabel()
        self.poster.setAlignment(Qt.AlignCenter)
        self.poster.setStyleSheet("color: #C9D3E3; font-size: 11pt;")
        self.poster.setTextFormat(Qt.RichText)
        self.video = QVideoWidget()
        self.video.setAccessibleName("Video")
        self.screen.addWidget(self.poster)
        self.screen.addWidget(self.video)
        right.body.addWidget(screen, 1)
        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.play = icon_button("play", "Play (Space)")
        self.play.clicked.connect(self.toggle)
        self.mute = icon_button("volume", "Mute")
        self.mute.clicked.connect(self.toggle_mute)
        self.pos = QSlider(Qt.Horizontal)
        self.pos.setAccessibleName("Position")
        self.pos.setSingleStep(1000)
        self.pos.setPageStep(5000)
        self.pos.sliderMoved.connect(lambda v: self.player.setPosition(v))
        self.pos.valueChanged.connect(self._slider_changed)
        self.time = label("0:00 / 0:00", "Muted")
        self.time.setMinimumWidth(90)
        bar.addWidget(self.play)
        bar.addWidget(self.pos, 1)
        bar.addWidget(self.time)
        bar.addWidget(self.mute)
        right.body.addLayout(bar)
        self.info = label("", "Hint", wrap=True)
        right.body.addWidget(self.info)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([280, 900])
        lay.addWidget(split, 1)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.durationChanged.connect(self._duration)
        self.player.positionChanged.connect(self._position)
        self.player.playbackStateChanged.connect(self._state)
        self.player.errorOccurred.connect(lambda e, msg: self.info.setText(f"<span style='color:{T['danger']}'>Cannot play: {msg}</span>"))
        QShortcut(QKeySequence(Qt.Key_Space), self, activated=self.toggle, context=Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key_Right), self.video, activated=lambda: self.player.setPosition(self.player.position() + 5000))
        QShortcut(QKeySequence(Qt.Key_Left), self.video, activated=lambda: self.player.setPosition(max(0, self.player.position() - 5000)))
        state.projectChanged.connect(self.refresh)
        self.refresh()

    def refresh(self, select: str | None = None):
        cur = select or (self.list.currentItem().data(Qt.UserRole) if self.list.currentItem() else None)
        self.list.blockSignals(True)
        self.list.clear()
        vids = self.state.project.videos() if self.state.project else []
        for v in vids:
            st = v.stat()
            it = QListWidgetItem(icons.icon("film", T["primary"]),
                                 f"{v.name}\n{st.st_size / 1e6:.1f} MB · {time.strftime('%d %b %H:%M', time.localtime(st.st_mtime))}")
            it.setData(Qt.UserRole, str(v))
            it.setToolTip(str(v))
            self.list.addItem(it)
        self.list.blockSignals(False)
        self.empty.setVisible(not vids)
        self.open_folder.setEnabled(self.state.project is not None)
        self.play.setEnabled(bool(vids))
        if vids:
            paths = [str(v) for v in vids]
            row = paths.index(cur) if cur in paths else 0
            self.list.setCurrentRow(row)
            self.load(paths[row])
        else:
            self.release()

    def load(self, path: str):
        if not path:
            return
        url = QUrl.fromLocalFile(str(Path(path)))
        if self.player.source() != url:
            self.player.setSource(url)
        self.info.setText(path)
        self.screen.setCurrentWidget(self.poster)
        self.poster.setText(f"<div style='text-align:center'><b>{Path(path).name}</b><br>"
                            "Press Play or Space to watch it</div>")

    def show_file(self, path: str):
        self.refresh(select=path)
        self.player.play()

    def release(self):
        """Let go of the file (Windows keeps it locked while it is open), e.g. before a render replaces it."""
        self.player.stop()
        self.player.setSource(QUrl())
        self.info.setText("")
        self.time.setText("0:00 / 0:00")
        self.screen.setCurrentWidget(self.poster)
        self.poster.setText("No video selected")

    def toggle(self):
        if self.player.source().isEmpty():
            return
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def toggle_mute(self):
        m = not self.audio.isMuted()
        self.audio.setMuted(m)
        self.mute.setIcon(icons.icon("volume-x" if m else "volume", T["text"]))
        self.mute.setToolTip("Unmute" if m else "Mute")
        self.mute.setAccessibleName(self.mute.toolTip())

    def reveal(self):
        if self.state.project:
            self.state.project.output_dir.mkdir(parents=True, exist_ok=True)
            os.startfile(str(self.state.project.output_dir))  # noqa: S606

    def _duration(self, d):
        self.pos.setRange(0, d)
        self._position(self.player.position())

    def _position(self, p):
        if not self.pos.isSliderDown():
            self.pos.blockSignals(True)
            self.pos.setValue(p)
            self.pos.blockSignals(False)
        self.time.setText(f"{mmss(p)} / {mmss(self.player.duration())}")

    def _slider_changed(self, v):
        if not self.pos.isSliderDown():  # keyboard on the slider
            self.player.setPosition(v)

    def _state(self, st):
        playing = st == QMediaPlayer.PlayingState
        if st != QMediaPlayer.StoppedState:
            self.screen.setCurrentWidget(self.video)
        self.play.setIcon(icons.icon("pause" if playing else "play", T["text"]))
        self.play.setToolTip("Pause (Space)" if playing else "Play (Space)")
        self.play.setAccessibleName(self.play.toolTip())

    def hideEvent(self, e):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        super().hideEvent(e)
