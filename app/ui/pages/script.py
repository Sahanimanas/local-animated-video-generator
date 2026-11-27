"""Script: the video's settings, its segments (narration, caption, layout, pieces), the raw JSON, and
the problems the validator finds before the engine would."""
from __future__ import annotations

import json
import re

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut, QTextCursor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit,
                               QScrollArea, QSplitter, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from ...core import pieces as P
from ...core import scriptmodel as sm
from ...core.voices import FONTS, SCRIPT_LANGUAGES, language_of, suggested_font
from .. import icons
from ..jsonedit import JsonEdit, dump_pieces
from ..theme import T
from ..widgets import Card, Field, PageHeader, button, icon_button, label, page

CUE_KEY = re.compile(r'"t"\s*:\s*"([a-z_]+)"')


class SegmentEditor(QWidget):
    """The selected segment's fields. Emits edited(dict) with the whole segment after every change."""
    edited = Signal(object)  # object, not dict: a dict would go through QVariantMap and lose its key order

    def __init__(self, parent=None):
        super().__init__(parent)
        self.seg: dict = {}
        self._loading = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 0, 8, 8)
        lay.setSpacing(14)

        top = QGridLayout()
        top.setHorizontalSpacing(14)
        top.setVerticalSpacing(10)
        self.sid = QLineEdit()
        self.layout_box = QComboBox()
        for k, text in (("stack", "Stack: pieces one under another"), ("split", "Split: first piece left, the rest right"),
                        ("row", "Row: illustrations side by side")):
            self.layout_box.addItem(text, k)
        self.tail = QDoubleSpinBox()
        self.tail.setRange(0, 10)
        self.tail.setSingleStep(0.05)
        self.tail.setDecimals(2)
        self.tail.setSuffix(" s")
        self.keep = QCheckBox("Keep this segment's pieces on screen into the next one")
        top.addWidget(Field("Segment &id", self.sid, "Letters, digits, _ and -. It names the narration file."), 0, 0, Qt.AlignTop)
        top.addWidget(Field("&Layout", self.layout_box, "Split puts the first piece on the left."), 0, 1, Qt.AlignTop)
        top.addWidget(Field("&Tail", self.tail, "Pause after the narration."), 0, 2, Qt.AlignTop)
        top.setColumnStretch(0, 3)
        top.setColumnStretch(1, 3)
        top.setColumnStretch(2, 1)
        lay.addLayout(top)
        lay.addWidget(self.keep)

        narr = QHBoxLayout()
        narr.setSpacing(14)
        self.say = QPlainTextEdit()
        self.say.setTabChangesFocus(True)
        self.say.setPlaceholderText("One sentence per line")
        self.say.setMinimumHeight(120)
        narr.addWidget(Field("&Narration: one sentence per line", self.say,
                             "Write numbers as words (\"twenty five\") so the narrator reads them right."), 3)
        self.sentences = QLabel()
        self.sentences.setWordWrap(True)
        self.sentences.setTextFormat(Qt.RichText)
        self.sentences.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.sentences.setObjectName("Muted")
        sbox = Card("", margins=(12, 10, 12, 10), spacing=4)
        sbox.body.addWidget(label("Sentence numbers", "FieldLabel"))
        sbox.body.addWidget(label("Pieces appear at a sentence: \"at\": 0 is the first.", "Hint", wrap=True))
        sbox.body.addWidget(self.sentences, 1)
        sbox.setMinimumWidth(240)
        narr.addWidget(sbox, 2)
        lay.addLayout(narr)

        self.show_edit = QPlainTextEdit()
        self.show_edit.setTabChangesFocus(True)
        self.show_edit.setFixedHeight(64)
        lay.addWidget(Field("&Caption shown at the bottom", self.show_edit, "Formulas in captions can use real symbols: x², −, ±, √, ⇒."))

        vis_head = QHBoxLayout()
        vis_head.addWidget(label("Visual pieces (JSON)", "Section"))
        vis_head.addStretch(1)
        self.insert = QToolButton()
        self.insert.setText("Insert piece")
        self.insert.setIcon(icons.icon("plus", T["text"]))
        self.insert.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.insert.setPopupMode(QToolButton.InstantPopup)
        self.insert.setAccessibleName("Insert piece")
        self.insert.setToolTip("Add a template for any piece the engine draws (Ctrl+I)")
        self.insert.setCursor(Qt.PointingHandCursor)
        self.insert.setMenu(self._piece_menu())
        QShortcut(QKeySequence("Ctrl+I"), self, activated=self.insert.showMenu)
        self.fmt = button("Format", "braces", tip="Tidy the JSON: one piece per line")
        self.fmt.clicked.connect(self.format_visual)
        vis_head.addWidget(self.insert)
        vis_head.addWidget(self.fmt)
        lay.addLayout(vis_head)
        self.visual = JsonEdit()
        self.visual.setMinimumHeight(220)
        self.visual.setAccessibleName("Visual pieces as JSON")
        lay.addWidget(self.visual)
        self.vis_status = label("", "Hint", wrap=True)
        lay.addWidget(self.vis_status)
        self.piece_help = label("", "Hint", wrap=True)
        lay.addWidget(self.piece_help)
        lay.addStretch(1)

        self.sid.textEdited.connect(self._changed)
        self.layout_box.currentIndexChanged.connect(self._changed)
        self.tail.valueChanged.connect(self._changed)
        self.keep.toggled.connect(self._changed)
        self.say.textChanged.connect(self._changed)
        self.show_edit.textChanged.connect(self._changed)
        self._vis_timer = QTimer(self, singleShot=True, interval=350, timeout=self._changed)
        self.visual.textChanged.connect(lambda: None if self._loading else self._vis_timer.start())
        self.visual.cursorPositionChanged.connect(self._piece_under_cursor)

    def _piece_menu(self) -> QMenu:
        menu = QMenu(self)
        for group in P.GROUPS:
            sub = menu.addMenu(group)
            for p in P.PIECES:
                if p.group == group:
                    act = sub.addAction(f"{p.kind}  ·  {p.summary}")
                    act.setToolTip(p.notes or p.summary)
                    act.triggered.connect(lambda _=False, k=p.kind: self.insert_piece(k))
        return menu

    # ------------------------------------------------------------------ load and read back
    def load(self, seg: dict):
        self._loading = True
        self.seg = sm.clone(seg)
        self.sid.setText(str(seg.get("id", "")))
        i = self.layout_box.findData(seg.get("layout", "stack"))
        self.layout_box.setCurrentIndex(i if i >= 0 else 0)
        tail = seg.get("tail", 0.35)
        self.tail.setValue(float(tail) if isinstance(tail, (int, float)) else 0.35)
        self.keep.setChecked(bool(seg.get("keep")))
        say = seg.get("say", [])
        self.say.setPlainText("\n".join(say) if isinstance(say, list) else str(say))
        self.show_edit.setPlainText(str(seg.get("show", "")))
        self.visual.setPlainText(dump_pieces(seg.get("visual", [])) if isinstance(seg.get("visual"), list) else json.dumps(seg.get("visual")))
        self.visual.set_invalid(False)
        self._loading = False
        self._update_sentences()
        self._check_visual()

    def _sentences(self) -> list[str]:
        return [ln.strip() for ln in self.say.toPlainText().splitlines() if ln.strip()]

    def _update_sentences(self):
        rows = []
        for i, s in enumerate(self._sentences()):
            esc = s.replace("&", "&amp;").replace("<", "&lt;")
            rows.append(f"<tr><td style='padding:2px 8px 2px 0; color:{T['primary']}; font-weight:700'>{i}</td>"
                        f"<td style='padding:2px 0'>{esc}</td></tr>")
        self.sentences.setText("<table>" + "".join(rows) + "</table>" if rows else "<i>No sentences yet</i>")

    def _parse_visual(self):
        text = self.visual.toPlainText().strip() or "[]"
        try:
            v = json.loads(text)
        except json.JSONDecodeError as e:
            return None, f"JSON error at line {e.lineno}, column {e.colno}: {e.msg}"
        if not isinstance(v, list):
            return None, "The pieces must be a JSON list: [ {...}, {...} ]"
        return v, ""

    def _check_visual(self):
        v, err = self._parse_visual()
        if v is None:
            self.visual.set_invalid(True)
            self.vis_status.setText(f"<span style='color:{T['danger']}; font-weight:600'>{err}</span>"
                                    " The video keeps the last valid pieces until this is fixed.")
            return None
        self.visual.set_invalid(False)
        probs = []
        for pi, piece in enumerate(v):
            probs += sm.validate_piece(piece, len(self._sentences()) or 1, None, pi)
        if probs:
            items = "<br>".join(f"<span style='color:{T['danger'] if p.level == 'error' else T['warning']}'>"
                                f"Piece {p.piece + 1}: {p.message}</span>" for p in probs[:6])
            self.vis_status.setText(items)
        else:
            self.vis_status.setText(f"<span style='color:{T['success']}'>{len(v)} piece{'s' if len(v) != 1 else ''}, no problems.</span>")
        return v

    def _changed(self, *_):
        if self._loading:
            return
        self._update_sentences()
        seg = sm.clone(self.seg)
        seg["id"] = self.sid.text().strip()
        layout = self.layout_box.currentData()
        if layout == "stack" and "layout" not in self.seg:
            seg.pop("layout", None)
        else:
            seg["layout"] = layout
        tail = round(self.tail.value(), 2)
        if abs(tail - 0.35) < 1e-9 and "tail" not in self.seg:
            seg.pop("tail", None)
        else:
            seg["tail"] = tail
        if self.keep.isChecked():
            seg["keep"] = True
        else:
            seg.pop("keep", None)
        seg["say"] = self._sentences()
        seg["show"] = self.show_edit.toPlainText().strip()
        v = self._check_visual()
        if v is not None:
            seg["visual"] = v
        self.seg = seg
        self.edited.emit(sm.clone(seg))

    # ------------------------------------------------------------------ pieces
    def insert_piece(self, kind: str):
        v, err = self._parse_visual()
        if v is None:
            QMessageBox.information(self, "Fix the JSON first", f"The pieces are not valid JSON yet, so a new piece "
                                    f"cannot be added safely.\n\n{err}")
            return
        v.append(P.snippet(kind))
        self.visual.setPlainText(dump_pieces(v))
        self.visual.setFocus()
        cur = self.visual.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.movePosition(QTextCursor.MoveOperation.Up)
        cur.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        self.visual.setTextCursor(cur)
        self._changed()

    def format_visual(self):
        v, err = self._parse_visual()
        if v is not None:
            self.visual.setPlainText(dump_pieces(v))

    def _piece_under_cursor(self):
        m = CUE_KEY.search(self.visual.textCursor().block().text())
        spec = P.BY_KIND.get(m.group(1)) if m else None
        if not spec:
            self.piece_help.setText("")
            return
        extra = f" {spec.notes}" if spec.notes else ""
        if spec.labels:
            extra += f' Its on-screen words can be changed with "labels": {{{", ".join(spec.labels)}}}.'
        self.piece_help.setText(f"<b>{spec.kind}</b>: {spec.summary}.{extra}")


class ScriptPage(QWidget):
    goToVoice = Signal()

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        self.current = -1
        self._raw_dirty = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        w, lay = page()
        outer.addWidget(w)
        lay.setSpacing(12)
        self.head = PageHeader("Script", "What the narrator says, the caption, and what appears on screen, segment by segment.")
        lay.addWidget(self.head)

        # ---------------------------------------------------------------- video settings
        sc = Card("Video settings", margins=(18, 12, 18, 14))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.concept = QLineEdit()
        self.header = QLineEdit()
        self.language = QComboBox()
        self.language.setEditable(True)
        self.language.addItems(SCRIPT_LANGUAGES)
        self.font_box = QComboBox()
        self.font_box.setEditable(True)
        self.font_box.addItems(FONTS)
        self.brand = QLineEdit()
        self.brand.setPlaceholderText("e.g. your school or channel name")
        grid.addWidget(Field("Title / &concept", self.concept), 0, 0, 1, 2, Qt.AlignTop)
        grid.addWidget(Field("&Header text (top left)", self.header), 0, 2, 1, 2, Qt.AlignTop)
        grid.addWidget(Field("Lan&guage", self.language), 1, 0, Qt.AlignTop)
        grid.addWidget(Field("Caption &font", self.font_box, ""), 1, 1, Qt.AlignTop)
        grid.addWidget(Field("Corner te&xt (top right)", self.brand), 1, 2, Qt.AlignTop)
        logo_row = QHBoxLayout()
        self.logo_thumb = QLabel()
        self.logo_thumb.setFixedSize(36, 36)
        self.logo_thumb.setAlignment(Qt.AlignCenter)
        self.logo_thumb.setStyleSheet(f"background: {T['code_bg']}; border-radius: 6px;")
        self.logo_btn = button("Choose...", "image", tip="Pick an image for the top-right corner")
        self.logo_btn.clicked.connect(self.choose_logo)
        self.logo_rm = icon_button("trash", "Remove the logo")
        self.logo_rm.clicked.connect(self.remove_logo)
        logo_row.addWidget(self.logo_thumb)
        logo_row.addWidget(self.logo_btn)
        logo_row.addWidget(self.logo_rm)
        logo_row.addStretch(1)
        holder = QWidget()
        holder.setLayout(logo_row)
        logo_row.setContentsMargins(0, 0, 0, 0)
        self.logo_field = Field("Logo (top right)", holder)
        self.logo_field.label.setBuddy(self.logo_btn)
        grid.addWidget(self.logo_field, 1, 3, Qt.AlignTop)
        for c in range(4):
            grid.setColumnStretch(c, 1)
        sc.body.addLayout(grid)
        vrow = QHBoxLayout()
        self.voice_label = label("", "Muted")
        vrow.addWidget(self.voice_label)
        to_voice = button("Change voice", "mic", "ghost")
        to_voice.clicked.connect(self.goToVoice)
        vrow.addWidget(to_voice)
        vrow.addStretch(1)
        self.font_hint = label("", "Hint")
        vrow.addWidget(self.font_hint)
        sc.body.addLayout(vrow)
        lay.addWidget(sc)

        self.concept.textEdited.connect(lambda t: self.state.set_field("concept", t, self))
        self.header.textEdited.connect(lambda t: self.state.set_field("header", t, self))
        self.brand.textEdited.connect(lambda t: self.state.set_field("brand", t, self))
        self.language.currentTextChanged.connect(self._language_changed)
        self.font_box.currentTextChanged.connect(lambda t: self._set_font(t))

        # ---------------------------------------------------------------- tabs
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        lay.addWidget(self.tabs, 1)

        seg_tab = QWidget()
        st = QHBoxLayout(seg_tab)
        st.setContentsMargins(0, 12, 0, 0)
        split = QSplitter(Qt.Horizontal)
        st.addWidget(split)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(8)
        ll.addWidget(label("Segments", "Section"))
        self.list = QListWidget()
        self.list.setAccessibleName("Segments")
        self.list.setIconSize(icons.ICON_SIZE)
        self.list.currentRowChanged.connect(self.select)
        ll.addWidget(self.list, 1)
        tools = QHBoxLayout()
        tools.setSpacing(6)
        self.b_add = icon_button("plus", "Add a segment after this one (Ctrl+Shift+A)")
        self.b_dup = icon_button("copy", "Duplicate this segment (Ctrl+D)")
        self.b_del = icon_button("trash", "Delete this segment")
        self.b_up = icon_button("up", "Move up (Alt+Up)")
        self.b_down = icon_button("down", "Move down (Alt+Down)")
        for b in (self.b_add, self.b_dup, self.b_up, self.b_down):
            tools.addWidget(b)
        tools.addStretch(1)
        tools.addWidget(self.b_del)
        ll.addLayout(tools)
        self.b_add.clicked.connect(self.add)
        self.b_dup.clicked.connect(self.duplicate)
        self.b_del.clicked.connect(self.delete)
        self.b_up.clicked.connect(lambda: self.move(-1))
        self.b_down.clicked.connect(lambda: self.move(1))
        QShortcut(QKeySequence("Ctrl+Shift+A"), self, activated=self.add)
        QShortcut(QKeySequence("Ctrl+D"), self, activated=self.duplicate)
        QShortcut(QKeySequence("Alt+Up"), self.list, activated=lambda: self.move(-1))
        QShortcut(QKeySequence("Alt+Down"), self.list, activated=lambda: self.move(1))
        left.setMinimumWidth(250)
        split.addWidget(left)

        self.editor = SegmentEditor()
        self.editor.edited.connect(self._segment_edited)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.editor)
        split.addWidget(scroll)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([290, 900])
        self.tabs.addTab(seg_tab, icons.icon("list", T["text_muted"]), "Segments")

        raw_tab = QWidget()
        rl = QVBoxLayout(raw_tab)
        rl.setContentsMargins(0, 12, 0, 0)
        rl.setSpacing(8)
        rl.addWidget(label("The whole script as the engine reads it. Apply checks it and replaces the script.", "Muted", wrap=True))
        self.raw = JsonEdit()
        self.raw.setAccessibleName("The whole script as JSON")
        self.raw.textChanged.connect(self._raw_edited)
        rl.addWidget(self.raw, 1)
        rrow = QHBoxLayout()
        self.raw_status = label("", "Hint", wrap=True)
        rrow.addWidget(self.raw_status, 1)
        self.raw_revert = button("Revert", "refresh")
        self.raw_apply = button("Apply", "check", "primary")
        self.raw_revert.clicked.connect(self.refresh_raw)
        self.raw_apply.clicked.connect(self.apply_raw)
        rrow.addWidget(self.raw_revert)
        rrow.addWidget(self.raw_apply)
        rl.addLayout(rrow)
        self.tabs.addTab(raw_tab, icons.icon("code", T["text_muted"]), "Raw JSON")

        prob_tab = QWidget()
        pl = QVBoxLayout(prob_tab)
        pl.setContentsMargins(0, 12, 0, 0)
        pl.addWidget(label("Errors stop a render; warnings render, but probably not as you meant. Press Enter on one to go to it.", "Muted", wrap=True))
        self.problems = QListWidget()
        self.problems.setAccessibleName("Problems")
        self.problems.setIconSize(icons.ICON_SIZE)
        self.problems.itemActivated.connect(self._goto_problem)
        pl.addWidget(self.problems, 1)
        self.tabs.addTab(prob_tab, icons.icon("alert", T["text_muted"]), "Problems")
        self.tabs.currentChanged.connect(self._tab_changed)

        state.projectChanged.connect(self.load_project)
        state.scriptChanged.connect(self._script_changed)
        state.structureChanged.connect(self.rebuild_list)
        self.setEnabled(False)

    # ------------------------------------------------------------------ loading
    def load_project(self):
        self.setEnabled(self.state.project is not None)
        self.current = -1
        self.refresh_settings()
        self.refresh_logo()
        self.rebuild_list()
        self.refresh_raw()

    def refresh_settings(self):
        s = self.state.script
        for w, key in ((self.concept, "concept"), (self.header, "header"), (self.brand, "brand")):
            if w.text() != str(s.get(key, "")):
                w.setText(str(s.get(key, "")))
        for box, key, default in ((self.language, "language", "english"), (self.font_box, "font", "Segoe UI")):
            box.blockSignals(True)
            box.setCurrentText(str(s.get(key, default)))
            box.blockSignals(False)
        voice = s.get("voice", "af_heart")
        self.voice_label.setText(f"Voice: {voice} · {language_of(voice)} · speed {s.get('speed', 0.95)}")
        want = suggested_font(s.get("language", ""), voice)
        self.font_hint.setText("" if want == s.get("font", "Segoe UI") else f"{want} suits this language better.")

    def refresh_logo(self):
        p = self.state.project
        if p and p.logo_path.exists():
            pm = QPixmap(str(p.logo_path)).scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.logo_thumb.setPixmap(pm)
            self.logo_thumb.setToolTip(str(p.logo_path))
            self.logo_rm.setEnabled(True)
            self.logo_btn.setText("Replace...")
        else:
            self.logo_thumb.setPixmap(icons.pixmap("image", "#8B97AE", 18))
            self.logo_thumb.setToolTip("No logo")
            self.logo_rm.setEnabled(False)
            self.logo_btn.setText("Choose...")

    def rebuild_list(self):
        segs = self.state.segments if self.state.project else []
        keep = self.current
        self.list.blockSignals(True)
        self.list.clear()
        for i, seg in enumerate(segs):
            it = QListWidgetItem()
            self.list.addItem(it)
        self.list.blockSignals(False)
        self.refresh_items()
        if segs:
            row = min(max(keep, 0), len(segs) - 1)
            self.current = -1
            self.list.setCurrentRow(row)
            self.select(row)
        self._update_tools()

    def refresh_items(self):
        problems = sm.validate(self.state.script) if self.state.project else []
        bad = {}
        for p in problems:
            if p.segment is not None:
                bad[p.segment] = "error" if p.level == "error" or bad.get(p.segment) == "error" else "warning"
        for i, seg in enumerate(self.state.segments if self.state.project else []):
            it = self.list.item(i)
            if it is None:
                continue
            n = len(seg.get("say", [])) if isinstance(seg.get("say"), list) else 0
            k = len(seg.get("visual", [])) if isinstance(seg.get("visual"), list) else 0
            it.setText(f"{i + 1:02d}  {seg.get('id', '?')}\n      {n} sentence{'s' if n != 1 else ''} (0-{max(n - 1, 0)}) · "
                       f"{k} piece{'s' if k != 1 else ''} · {seg.get('layout', 'stack')}")
            lvl = bad.get(i)
            if lvl:
                it.setIcon(icons.icon("x-circle" if lvl == "error" else "alert", T["danger"] if lvl == "error" else T["warning"]))
                it.setToolTip("Has errors: see Problems" if lvl == "error" else "Has warnings: see Problems")
            else:
                it.setIcon(icons.icon("check-circle", T["success"]))
                it.setToolTip("No problems")
        self.problems.clear()
        for p in problems:
            it = QListWidgetItem(icons.icon("x-circle" if p.level == "error" else "alert",
                                            T["danger"] if p.level == "error" else T["warning"]),
                                 f"{p.where(self.state.script)}: {p.message}")
            it.setData(Qt.UserRole, p.segment)
            self.problems.addItem(it)
        if not problems and self.state.project:
            self.problems.addItem(QListWidgetItem(icons.icon("check-circle", T["success"]), "No problems: the script is ready to render."))
        n_err = len(sm.errors(problems))
        self.tabs.setTabText(2, f"Problems ({len(problems)})" if problems else "Problems")
        self.tabs.setTabIcon(2, icons.icon("alert", T["danger"] if n_err else (T["warning"] if problems else T["text_muted"])))

    def select(self, row: int):
        if row == self.current and row >= 0:
            return
        self.current = row
        if 0 <= row < len(self.state.segments):
            self.editor.setEnabled(True)
            self.editor.load(self.state.segments[row])
        else:
            self.editor.setEnabled(False)
        self._update_tools()

    def _update_tools(self):
        n, i = self.list.count(), self.list.currentRow()
        self.b_dup.setEnabled(i >= 0)
        self.b_del.setEnabled(i >= 0 and n > 1)
        self.b_up.setEnabled(i > 0)
        self.b_down.setEnabled(0 <= i < n - 1)

    # ------------------------------------------------------------------ edits
    def _segment_edited(self, seg: dict):
        if 0 <= self.current < len(self.state.segments):
            self.state.update_segment(self.current, seg, self)

    def _script_changed(self, source):
        if source is not self:
            self.refresh_settings()
            if source is not None and 0 <= self.current < len(self.state.segments):
                self.editor.load(self.state.segments[self.current])
        else:
            self.refresh_settings()
        self.refresh_items()
        if not self._raw_dirty and self.tabs.currentIndex() == 1:
            self.refresh_raw()

    def _language_changed(self, lang: str):
        if self.state.project is None or lang == self.state.script.get("language"):
            return
        self.state.set_field("language", lang, self)
        want = suggested_font(lang, self.state.script.get("voice", ""))
        if want != self.state.script.get("font", "Segoe UI") and self.state.script.get("font", "Segoe UI") in FONTS:
            self.font_box.setCurrentText(want)  # Hindi in Devanagari needs Nirmala UI; switch it, still editable

    def _set_font(self, font: str):
        if self.state.project is not None and font.strip():
            self.state.set_field("font", font.strip(), self)

    def add(self):
        if self.state.project:
            self.current = self.state.add_segment(max(self.current, -1))
            self.rebuild_list()
            self.editor.say.setFocus()

    def duplicate(self):
        if self.state.project and self.current >= 0:
            self.current = self.state.duplicate_segment(self.current)
            self.rebuild_list()

    def delete(self):
        if not self.state.project or self.current < 0 or len(self.state.segments) < 2:
            return
        sid = self.state.segments[self.current].get("id", "")
        if QMessageBox.question(self, "Delete segment", f"Delete segment {self.current + 1} ({sid})?\n\n"
                                "Its narration file stays in the project until you narrate again.") == QMessageBox.Yes:
            self.current = self.state.delete_segment(self.current)
            self.rebuild_list()

    def move(self, d: int):
        if self.state.project and self.current >= 0:
            self.current = self.state.move_segment(self.current, self.current + d)
            self.rebuild_list()
            self.list.setFocus()

    # ------------------------------------------------------------------ logo
    def choose_logo(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose a logo", "", "Images (*.png *.jpg *.jpeg *.bmp *.webp *.gif)")
        if not f:
            return
        img = QImage(f)
        if img.isNull():
            QMessageBox.warning(self, "Not an image", f"{f} could not be read as an image.")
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

    # ------------------------------------------------------------------ raw JSON and problems
    def _tab_changed(self, i: int):
        if i == 1 and not self._raw_dirty:
            self.refresh_raw()

    def refresh_raw(self):
        self.raw.blockSignals(True)
        self.raw.setPlainText(sm.dumps(self.state.script) if self.state.project else "")
        self.raw.blockSignals(False)
        self._raw_dirty = False
        self.raw.set_invalid(False)
        self.raw_status.setText("In step with the editor.")
        self.raw_apply.setEnabled(False)
        self.raw_revert.setEnabled(False)

    def _raw_edited(self):
        self._raw_dirty = True
        self.raw_apply.setEnabled(True)
        self.raw_revert.setEnabled(True)
        try:
            sm.loads(self.raw.toPlainText())
            self.raw.set_invalid(False)
            self.raw_status.setText("Edited here: Apply to use it, Revert to discard.")
        except ValueError as e:
            self.raw.set_invalid(True)
            self.raw_status.setText(f"<span style='color:{T['danger']}; font-weight:600'>{e}</span>")

    def apply_raw(self):
        try:
            data = sm.loads(self.raw.toPlainText())
        except ValueError as e:
            QMessageBox.warning(self, "Not valid JSON", str(e))
            return
        errs = sm.errors(sm.validate(data))
        if errs and QMessageBox.question(
                self, "The script has errors",
                f"{len(errs)} error(s), e.g.\n{errs[0].where(data)}: {errs[0].message}\n\nApply anyway? "
                "(You can fix them in the editor; rendering waits until they are fixed.)") != QMessageBox.Yes:
            return
        self._raw_dirty = False
        self.state.replace_script(data, self)
        self.refresh_raw()

    def _goto_problem(self, it):
        seg = it.data(Qt.UserRole)
        if seg is not None and 0 <= seg < self.list.count():
            self.tabs.setCurrentIndex(0)
            self.list.setCurrentRow(seg)
            self.editor.visual.setFocus()
