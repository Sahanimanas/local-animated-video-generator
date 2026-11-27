"""Voice: pick a Kokoro voice and speed, and hear one sentence before narrating the whole video."""
from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QFont, QStandardItem, QStandardItemModel
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QHBoxLayout, QLineEdit, QProgressBar, QSlider, QVBoxLayout,
                               QWidget)

from ...core import narration
from ...core.voices import DEFAULT_SPEED, LANGUAGES, VOICES, describe, language_of, suggested_font
from ..theme import T
from ..widgets import Banner, Card, Field, PageHeader, button, label, page


class VoicePage(QWidget):
    def __init__(self, state, generator, parent=None):
        super().__init__(parent)
        self.state, self.gen = state, generator
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        w, lay = page()
        outer.addWidget(w)
        lay.addWidget(PageHeader("Voice", "Kokoro speaks the narration on this PC, offline once a voice is downloaded."))
        self.banner = Banner()
        self.banner.action.connect(self._banner_action)
        lay.addWidget(self.banner)

        card = Card("Narrator")
        row = QHBoxLayout()
        row.setSpacing(16)
        self.voice = QComboBox()
        self.voice.setMinimumWidth(300)
        self.voice.setMaxVisibleItems(18)
        model = QStandardItemModel(self.voice)
        bold = QFont()
        bold.setBold(True)
        for code, names in VOICES.items():
            head = QStandardItem(LANGUAGES[code])
            head.setFlags(Qt.NoItemFlags)
            head.setFont(bold)
            model.appendRow(head)
            for v in names:
                it = QStandardItem(f"    {v}   ({describe(v)})")
                it.setData(v, Qt.UserRole)
                model.appendRow(it)
        self.voice.setModel(model)
        row.addWidget(Field("&Voice", self.voice, "The first letter is the language: a American English, "
                                                  "b British English, h Hindi."), 2)
        speed_box = QWidget()
        sl = QHBoxLayout(speed_box)
        sl.setContentsMargins(0, 0, 0, 0)
        self.speed_slider = QSlider(Qt.Horizontal)
        self.speed_slider.setRange(50, 150)
        self.speed_slider.setSingleStep(5)
        self.speed_slider.setPageStep(10)
        self.speed_slider.setAccessibleName("Speed slider")
        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.5, 1.5)
        self.speed.setSingleStep(0.05)
        self.speed.setDecimals(2)
        self.speed.setSuffix(" x")
        sl.addWidget(self.speed_slider, 1)
        sl.addWidget(self.speed)
        f = Field("&Speed", speed_box, f"{DEFAULT_SPEED} is the engine's default: a teacher, not a newsreader.")
        f.label.setBuddy(self.speed)
        row.addWidget(f, 2)
        card.body.addLayout(row)
        self.about = label("", "Muted", wrap=True)
        card.body.addWidget(self.about)
        self.status = label("", "", wrap=True)
        card.body.addWidget(self.status)
        lay.addWidget(card)

        pc = Card("Try it")
        self.sentence = QLineEdit()
        pc.body.addWidget(Field("Sentence to &preview", self.sentence, "Starts as the script's first sentence. "
                                "The first preview with a voice loads the model, which takes a few seconds."))
        prow = QHBoxLayout()
        self.play = button("Preview voice", "play", "primary")
        self.play.clicked.connect(self.preview)
        self.stop = button("Stop", "stop")
        self.stop.clicked.connect(self.stop_all)
        self.stop.setEnabled(False)
        prow.addWidget(self.play)
        prow.addWidget(self.stop)
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setFixedWidth(160)
        self.busy.setAccessibleName("Making the preview")
        self.busy.hide()
        prow.addWidget(self.busy)
        self.pstatus = label("", "Hint")
        prow.addWidget(self.pstatus, 1)
        pc.body.addLayout(prow)
        lay.addWidget(pc)
        lay.addStretch(1)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.playbackStateChanged.connect(self._playback)

        self.voice.currentIndexChanged.connect(self._voice_changed)
        self.speed.valueChanged.connect(self._speed_changed)
        self.speed_slider.valueChanged.connect(lambda v: self.speed.setValue(v / 100))
        state.projectChanged.connect(self.load)
        state.scriptChanged.connect(lambda src: None if src is self else self.load())
        generator.done.connect(self._job_done)
        generator.started.connect(lambda *_: self._sync_buttons())
        self.setEnabled(False)

    def load(self):
        self.setEnabled(self.state.project is not None)
        if not self.state.project:
            return
        s = self.state.script
        v = s.get("voice", "af_heart")
        for w in (self.voice, self.speed, self.speed_slider):
            w.blockSignals(True)
        i = self.voice.findData(v, Qt.UserRole)
        if i < 0:  # a voice the list does not know: keep it selectable
            self.voice.addItem(f"    {v}   (custom)", v)
            i = self.voice.count() - 1
        self.voice.setCurrentIndex(i)
        sp = float(s.get("speed", DEFAULT_SPEED))
        self.speed.setValue(sp)
        self.speed_slider.setValue(int(round(sp * 100)))
        for w in (self.voice, self.speed, self.speed_slider):
            w.blockSignals(False)
        if not self.sentence.text():
            segs = s.get("segments", [])
            if segs and segs[0].get("say"):
                self.sentence.setText(segs[0]["say"][0])
        self._describe()

    def _describe(self):
        v = self.state.script.get("voice", "af_heart")
        self.about.setText(f"{v}: {language_of(v)}, {describe(v)}.")
        st = narration.status(self.state.script, self.state.project.audio_dir)
        ok = sum(1 for x in st.values() if x == "ok")
        if not st:
            self.status.setText("")
        elif ok == len(st):
            self.status.setText(f"<span style='color:{T['success']}'>All {ok} segments are narrated with this voice and speed.</span>")
        else:
            self.status.setText(f"<span style='color:{T['warning']}'>{ok} of {len(st)} segments are narrated with this "
                                "voice and speed. Narrate on the Generate page to do the rest.</span>")
        font = self.state.script.get("font", "Segoe UI")
        want = suggested_font(self.state.script.get("language", ""), v)
        if v[:1] == "h" and font != "Nirmala UI":
            self.banner.show_message("info", "A Hindi voice", f"If the captions are in Devanagari, set the caption font "
                                     f"to Nirmala UI (now {font}). Hinglish in Roman letters is fine with Segoe UI.",
                                     [("nirmala", "Use Nirmala UI")])
        elif v[:1] in ("a", "b") and font == "Nirmala UI" and want == "Segoe UI":
            self.banner.show_message("info", "An English voice with the Hindi font",
                                     "Nirmala UI also covers Latin letters, but Segoe UI is the engine's font for English.",
                                     [("segoe", "Use Segoe UI")])
        else:
            self.banner.hide()

    def _banner_action(self, key):
        self.state.set_field("font", "Nirmala UI" if key == "nirmala" else "Segoe UI", None)
        if key == "nirmala":
            self.state.set_field("language", "hindi", None)
        self._describe()

    def _voice_changed(self):
        v = self.voice.currentData(Qt.UserRole)
        if v:
            self.state.set_field("voice", v, self)
            self._describe()

    def _speed_changed(self, val: float):
        self.speed_slider.blockSignals(True)
        self.speed_slider.setValue(int(round(val * 100)))
        self.speed_slider.blockSignals(False)
        self.state.set_field("speed", round(val, 2), self)
        self._describe()

    # ------------------------------------------------------------------ preview
    def preview(self):
        if self.gen.busy:
            self.pstatus.setText("Another job is running; wait for it or cancel it on the Generate page.")
            return
        text = self.sentence.text().strip()
        if not text:
            self.pstatus.setText("Type a sentence first.")
            self.sentence.setFocus()
            return
        self.player.stop()
        self.player.setSource(QUrl())
        out = self.state.project.build_dir / "voice-preview.wav"
        v = self.state.script.get("voice", "af_heart")
        if self.gen.preview_voice(v, float(self.speed.value()), text, out):
            self.busy.show()
            self.pstatus.setText(f"Making the preview with {v}...")
            self.play.setEnabled(False)
            self.stop.setEnabled(True)

    def _job_done(self, kind, ok, failure, result):
        if kind != "preview":
            self._sync_buttons()
            return
        self.busy.hide()
        self._sync_buttons()
        if ok:
            self.pstatus.setText("Playing.")
            self.player.setSource(QUrl.fromLocalFile(str(result)))
            self.player.play()
        else:
            self.pstatus.setText("")
            self.banner.show_message("error", failure.title, failure.hint)

    def _playback(self, st):
        playing = st == QMediaPlayer.PlayingState
        self.stop.setEnabled(playing or self.gen.busy)
        if not playing and self.pstatus.text() == "Playing.":
            self.pstatus.setText("")

    def stop_all(self):
        if self.gen.busy and self.gen.kind == "preview":
            self.gen.cancel()
        self.player.stop()

    def _sync_buttons(self):
        self.play.setEnabled(not self.gen.busy)
        self.stop.setEnabled(self.gen.busy and self.gen.kind == "preview" or self.player.playbackState() == QMediaPlayer.PlayingState)
