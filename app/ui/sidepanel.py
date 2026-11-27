"""The right pane: the last render in a player, then the video's settings and the narrator's voice.
Also the grouped voice picker the toolbar uses."""
from __future__ import annotations

import os
import time
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt, QUrl, Signal
from PySide6.QtGui import QFont, QImage, QKeySequence, QPixmap, QShortcut, QStandardItem, QStandardItemModel
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSlider, QStackedLayout,
                               QToolButton, QVBoxLayout, QWidget)

from ..core.voices import DEFAULT_SPEED, FONTS, LANGUAGES, SCRIPT_LANGUAGES, VOICES, describe, language_of
from . import icons
from .theme import theme


def mmss(ms: int) -> str:
    s = max(0, ms) // 1000
    return f"{s // 60}:{s % 60:02d}"


def tool(icon_name: str, tip: str) -> QToolButton:
    b = QToolButton()
    icons.bind(b, icon_name)
    b.setIconSize(icons.SIZE)
    b.setToolTip(tip)
    b.setAccessibleName(tip.split(" (")[0])
    b.setAutoRaise(True)
    return b


class VoiceCombo(QComboBox):
    """Kokoro voices under a heading per language; currentData() is the voice id."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("Voice")
        self.setToolTip("Kokoro voice. The first letter is the language: a American English, b British English, h Hindi")
        self.setMaxVisibleItems(20)
        self.setMinimumContentsLength(16)
        model = QStandardItemModel(self)
        bold = QFont()
        bold.setBold(True)
        for code, names in VOICES.items():
            head = QStandardItem(LANGUAGES[code])
            head.setFlags(Qt.NoItemFlags)
            head.setFont(bold)
            model.appendRow(head)
            for v in names:
                it = QStandardItem(f"{v}  ({describe(v)})")
                it.setData(v, Qt.UserRole)
                it.setToolTip(f"{language_of(v)}, {describe(v)}")
                model.appendRow(it)
        self.setModel(model)

    def set_voice(self, v: str):
        self.blockSignals(True)
        i = self.findData(v, Qt.UserRole)
        if i < 0:
            self.addItem(f"{v}  (custom)", v)
            i = self.count() - 1
        self.setCurrentIndex(i)
        self.blockSignals(False)

    def voice(self) -> str:
        return self.currentData(Qt.UserRole) or ""


class Player(QWidget):
    """The project's videos, newest first, in a 16:9 player with play, seek, time and mute."""

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        top = QHBoxLayout()
        self.pick = QComboBox()
        self.pick.setAccessibleName("Rendered video")
        self.pick.setToolTip("Rendered videos, newest first")
        self.pick.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.pick.currentIndexChanged.connect(lambda _i: self.load(self.pick.currentData()))
        self.folder = tool("external", "Open the output folder")
        self.folder.clicked.connect(self.reveal)
        top.addWidget(self.pick, 1)
        top.addWidget(self.folder)
        lay.addLayout(top)

        self.screen_frame = QFrame()
        self.screen_frame.setFrameShape(QFrame.StyledPanel)
        self.screen_frame.setStyleSheet("QFrame { background: #000000; border-radius: 4px; }")
        self.screen = QStackedLayout(self.screen_frame)
        self.poster = QLabel("No render yet")
        self.poster.setAlignment(Qt.AlignCenter)
        self.poster.setStyleSheet("color: #C8C8C8; background: transparent;")
        self.video = QVideoWidget()
        self.video.setAccessibleName("Video")
        self.screen.addWidget(self.poster)
        self.screen.addWidget(self.video)
        lay.addWidget(self.screen_frame)

        bar = QHBoxLayout()
        bar.setSpacing(4)
        self.play = tool("play", "Play (Space)")
        self.play.clicked.connect(self.toggle)
        self.pos = QSlider(Qt.Horizontal)
        self.pos.setAccessibleName("Position")
        self.pos.setSingleStep(1000)
        self.pos.setPageStep(5000)
        self.pos.sliderMoved.connect(lambda v: self.player.setPosition(v))
        self.pos.valueChanged.connect(lambda v: None if self.pos.isSliderDown() else self.player.setPosition(v))
        self.time = QLabel("0:00 / 0:00")
        self.mute = tool("volume", "Mute")
        self.mute.clicked.connect(self.toggle_mute)
        bar.addWidget(self.play)
        bar.addWidget(self.pos, 1)
        bar.addWidget(self.time)
        bar.addWidget(self.mute)
        lay.addLayout(bar)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.durationChanged.connect(self._duration)
        self.player.positionChanged.connect(self._position)
        self.player.playbackStateChanged.connect(self._state)
        self.player.errorOccurred.connect(lambda e, msg: self.poster.setText(f"Cannot play: {msg}"))
        QShortcut(QKeySequence(Qt.Key_Space), self, activated=self.toggle, context=Qt.WidgetWithChildrenShortcut)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.screen_frame.setFixedHeight(int(self.width() * 9 / 16))

    def refresh(self, select: str | None = None):
        cur = select or self.pick.currentData()
        vids = self.state.project.videos() if self.state.project else []
        self.pick.blockSignals(True)
        self.pick.clear()
        for v in vids:
            self.pick.addItem(f"{v.name}  ·  {time.strftime('%d %b %H:%M', time.localtime(v.stat().st_mtime))}", str(v))
        self.pick.blockSignals(False)
        self.pick.setEnabled(bool(vids))
        self.play.setEnabled(bool(vids))
        self.folder.setEnabled(self.state.project is not None)
        if vids:
            paths = [str(v) for v in vids]
            i = paths.index(cur) if cur in paths else 0
            self.pick.setCurrentIndex(i)
            self.load(paths[i])
        else:
            self.release()

    def load(self, path):
        if not path:
            return
        url = QUrl.fromLocalFile(str(Path(path)))
        if self.player.source() != url:
            self.player.setSource(url)
        self.screen.setCurrentWidget(self.poster)
        self.poster.setText(Path(path).name)

    def show_file(self, path: str):
        self.refresh(select=path)
        self.player.play()

    def release(self, note: str = "No render yet"):
        """Let go of the file (Windows locks a file while it is open), e.g. before a render replaces it."""
        self.player.stop()
        self.player.setSource(QUrl())
        self.time.setText("0:00 / 0:00")
        self.screen.setCurrentWidget(self.poster)
        self.poster.setText(note)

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
        icons.bind(self.mute, "volume-x" if m else "volume")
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

    def _state(self, st):
        playing = st == QMediaPlayer.PlayingState
        if st != QMediaPlayer.StoppedState:
            self.screen.setCurrentWidget(self.video)
        icons.bind(self.play, "pause" if playing else "play")
        self.play.setToolTip("Pause (Space)" if playing else "Play (Space)")
        self.play.setAccessibleName("Pause" if playing else "Play")


class SidePane(QScrollArea):
    """Player, then Video (title, header, corner text, logo, language, caption font), then Voice (speed and a
    sample sentence)."""
    previewVoice = Signal(str, float)   # sentence, speed

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        self.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 8, 8, 8)
        lay.setSpacing(8)
        head = QLabel("Preview")
        head.setProperty("pane", True)
        lay.addWidget(head)
        self.player = Player(state)
        lay.addWidget(self.player)

        lay.addSpacing(8)
        vh = QLabel("Video")
        vh.setProperty("pane", True)
        lay.addWidget(vh)
        f = QFormLayout()
        f.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        f.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.concept = QLineEdit()
        self.concept.setToolTip("The video's title or concept")
        self.header = QLineEdit()
        self.header.setToolTip("Small text in the top-left corner of every frame")
        self.brand = QLineEdit()
        self.brand.setPlaceholderText("None")
        self.brand.setToolTip("Words in the top-right corner, beside the logo")
        logo_row = QHBoxLayout()
        logo_row.setSpacing(4)
        self.logo_thumb = QLabel()
        self.logo_thumb.setFixedSize(24, 24)
        self.logo_thumb.setAlignment(Qt.AlignCenter)
        self.logo_btn = QPushButton("Choose...")
        self.logo_btn.setToolTip("An image for the top-right corner of the video")
        self.logo_btn.clicked.connect(self.choose_logo)
        self.logo_rm = tool("trash", "Remove the logo")
        self.logo_rm.clicked.connect(self.remove_logo)
        logo_row.addWidget(self.logo_thumb)
        logo_row.addWidget(self.logo_btn)
        logo_row.addWidget(self.logo_rm)
        logo_row.addStretch(1)
        self.language = QComboBox()
        self.language.setEditable(True)
        self.language.addItems(SCRIPT_LANGUAGES)
        self.font_box = QComboBox()
        self.font_box.setEditable(True)
        self.font_box.addItems(FONTS)
        self.font_box.setToolTip("Font for words on screen: Segoe UI for Latin script, Nirmala UI for Devanagari")
        f.addRow("&Title:", self.concept)
        f.addRow("&Header:", self.header)
        f.addRow("Co&rner text:", self.brand)
        logo_label = QLabel("Lo&go:")
        logo_label.setBuddy(self.logo_btn)
        f.addRow(logo_label, logo_row)
        f.addRow("Lan&guage:", self.language)
        f.addRow("Caption &font:", self.font_box)
        lay.addLayout(f)

        lay.addSpacing(8)
        oh = QLabel("Voice")
        oh.setProperty("pane", True)
        lay.addWidget(oh)
        g = QFormLayout()
        g.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        self.voice_info = QLabel()
        self.voice_info.setProperty("muted", True)
        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.5, 1.5)
        self.speed.setSingleStep(0.05)
        self.speed.setDecimals(2)
        self.speed.setSuffix(" x")
        self.speed.setToolTip(f"Narration speed; {DEFAULT_SPEED} is the engine's default")
        self.sample = QLineEdit()
        self.sample.setPlaceholderText("A sentence to try the voice on")
        sample_row = QHBoxLayout()
        sample_row.setSpacing(4)
        sample_row.addWidget(self.sample, 1)
        self.play_sample = QPushButton("Play")
        icons.bind(self.play_sample, "play")
        self.play_sample.setToolTip("Say the sentence with this voice and speed")
        self.play_sample.clicked.connect(self._preview)
        sample_row.addWidget(self.play_sample)
        g.addRow("Voice:", self.voice_info)
        g.addRow("&Speed:", self.speed)
        sl = QLabel("Sa&mple:")
        sl.setBuddy(self.sample)
        g.addRow(sl, sample_row)
        self.narration = QLabel()
        self.narration.setWordWrap(True)
        self.narration.setTextFormat(Qt.RichText)
        g.addRow("Narration:", self.narration)
        lay.addLayout(g)
        lay.addStretch(1)

        self.concept.textEdited.connect(lambda t: self.state.set_field("concept", t, self))
        self.header.textEdited.connect(lambda t: self.state.set_field("header", t, self))
        self.brand.textEdited.connect(lambda t: self.state.set_field("brand", t, self))
        self.language.currentTextChanged.connect(self._language)
        self.font_box.currentTextChanged.connect(lambda t: self.state.set_field("font", t.strip(), self) if t.strip() and self.state.project else None)
        self.speed.valueChanged.connect(lambda v: self.state.set_field("speed", round(v, 2), self) if self.state.project else None)

        self.audio_player = QMediaPlayer(self)
        self.audio_out = QAudioOutput(self)
        self.audio_player.setAudioOutput(self.audio_out)
        theme.changed.connect(self.refresh_logo)

    # ------------------------------------------------------------------ state
    def load(self):
        s = self.state.script
        for w, key in ((self.concept, "concept"), (self.header, "header"), (self.brand, "brand")):
            if w.text() != str(s.get(key, "")):
                w.setText(str(s.get(key, "")))
        for box, key, default in ((self.language, "language", "english"), (self.font_box, "font", "Segoe UI")):
            box.blockSignals(True)
            box.setCurrentText(str(s.get(key, default)))
            box.blockSignals(False)
        self.speed.blockSignals(True)
        self.speed.setValue(float(s.get("speed", DEFAULT_SPEED)))
        self.speed.blockSignals(False)
        v = s.get("voice", "af_heart")
        self.voice_info.setText(f"{v}, {language_of(v)}")
        if not self.sample.text():
            segs = s.get("segments", [])
            if segs and segs[0].get("say"):
                self.sample.setText(segs[0]["say"][0])
        self.refresh_logo()

    def show_narration(self, ok: int, total: int, stale: int):
        if total and ok == total:
            self.narration.setText(f"<span style='color:{theme.status('ok')}'>All {total} segments narrated</span>")
        else:
            more = f", {stale} out of date" if stale else ""
            self.narration.setText(f"{ok} of {total} segments{more}")

    def _language(self, lang: str):
        if self.state.project is None or lang == self.state.script.get("language"):
            return
        self.state.set_field("language", lang, self)
        font = self.state.script.get("font", "Segoe UI")
        if lang == "hindi" and font == "Segoe UI":
            self.font_box.setCurrentText("Nirmala UI")  # Devanagari needs it; still editable
        elif lang in ("english", "hinglish") and font == "Nirmala UI":
            self.font_box.setCurrentText("Segoe UI")

    def refresh_logo(self):
        p = self.state.project
        if p and p.logo_path.exists():
            self.logo_thumb.setPixmap(QPixmap(str(p.logo_path)).scaled(22, 22, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.logo_thumb.setToolTip(str(p.logo_path))
            self.logo_btn.setText("Replace...")
            self.logo_rm.setEnabled(True)
        else:
            self.logo_thumb.setPixmap(icons.pixmap("image", theme.status("muted"), 16))
            self.logo_thumb.setToolTip("No logo")
            self.logo_btn.setText("Choose...")
            self.logo_rm.setEnabled(False)

    def choose_logo(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose Logo", "", "Images (*.png *.jpg *.jpeg *.bmp *.webp *.gif)")
        if not f:
            return
        img = QImage(f)
        if img.isNull():
            QMessageBox.warning(self, "Choose Logo", f"{f} could not be read as an image.")
            return
        if img.height() > 512:
            img = img.scaledToHeight(512, Qt.SmoothTransformation)
        data = QByteArray()
        buf = QBuffer(data)
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "PNG")
        self.state.project.set_logo(bytes(data))
        self.refresh_logo()

    def remove_logo(self):
        if self.state.project:
            self.state.project.set_logo(None)
            self.refresh_logo()

    # ------------------------------------------------------------------ voice sample
    def _preview(self):
        text = self.sample.text().strip()
        if not text:
            self.sample.setFocus()
            return
        self.audio_player.stop()
        self.audio_player.setSource(QUrl())
        self.previewVoice.emit(text, float(self.speed.value()))

    def play_wav(self, path: Path):
        self.audio_player.setSource(QUrl.fromLocalFile(str(path)))
        self.audio_player.play()
