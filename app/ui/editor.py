"""The centre pane: the selected segment (Segment tab), the whole script as JSON (Raw JSON), and what the
validator found (Problems)."""
from __future__ import annotations

import json
import re

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMenu, QMessageBox, QPushButton, QSplitter, QTabWidget, QToolButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ..core import pieces as P
from ..core import scriptmodel as sm
from . import icons
from .jsonedit import JsonEdit, SentenceEdit, dump_pieces
from .theme import theme

CUE_KEY = re.compile(r'"t"\s*:\s*"([a-z_]+)"')


def muted(text: str = "") -> QLabel:
    lb = QLabel(text)
    lb.setProperty("muted", True)
    lb.setWordWrap(True)
    return lb


class SegmentForm(QWidget):
    """The selected segment's fields. Emits edited(segment) after every change."""
    edited = Signal(object)  # object, not dict: a dict would pass through QVariantMap and lose its key order
    status = Signal(str)     # a hint for the status bar

    def __init__(self, parent=None):
        super().__init__(parent)
        self.seg: dict = {}
        self._loading = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)

        row = QHBoxLayout()
        row.setSpacing(16)
        form1 = QFormLayout()
        form1.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.sid = QLineEdit()
        self.sid.setToolTip("Letters, digits, _ and -; it also names the segment's narration file")
        form1.addRow("&Id:", self.sid)
        row.addLayout(form1, 3)
        form2 = QFormLayout()
        self.layout_box = QComboBox()
        for k, tip in (("stack", "Pieces one under another"), ("split", "The first piece on the left, the rest on the right"),
                       ("row", "Illustrations side by side")):
            self.layout_box.addItem(k, k)
            self.layout_box.setItemData(self.layout_box.count() - 1, tip, Qt.ToolTipRole)
        self.layout_box.setToolTip("stack: one under another; split: first piece left, the rest right; row: side by side")
        form2.addRow("&Layout:", self.layout_box)
        row.addLayout(form2, 2)
        form3 = QFormLayout()
        self.tail = QDoubleSpinBox()
        self.tail.setRange(0, 10)
        self.tail.setSingleStep(0.05)
        self.tail.setDecimals(2)
        self.tail.setSuffix(" s")
        self.tail.setToolTip("Pause after the narration ends")
        form3.addRow("&Tail:", self.tail)
        row.addLayout(form3, 1)
        self.keep = QCheckBox("&Keep pieces")
        self.keep.setToolTip("Keep this segment's pieces on screen into the next segment")
        row.addWidget(self.keep)
        lay.addLayout(row)

        split = QSplitter(Qt.Vertical)
        split.setChildrenCollapsible(False)
        top = QWidget()
        tl = QFormLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        tl.setRowWrapPolicy(QFormLayout.WrapAllRows)
        self.say = SentenceEdit()
        self.say.setPlaceholderText("One sentence per line. Write numbers as words, \"twenty five\".")
        self.say.setToolTip("One sentence per line. The number beside each is the sentence a piece's \"at\" refers to.")
        self.say.setMinimumHeight(84)
        tl.addRow("&Narration (one sentence per line):", self.say)
        self.show_edit = QLineEdit()
        self.show_edit.setPlaceholderText("The caption shown at the bottom")
        self.show_edit.setToolTip("Formulas can use real symbols: x², −, ±, √, ⇒")
        tl.addRow("&Caption:", self.show_edit)
        split.addWidget(top)

        bottom = QWidget()
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(0, 4, 0, 0)
        bl.setSpacing(4)
        vh = QHBoxLayout()
        self.vis_label = QLabel("&Pieces:")
        vh.addWidget(self.vis_label)
        vh.addStretch(1)
        self.insert = QToolButton()
        self.insert.setText("Insert Piece")
        icons.bind(self.insert, "plus")
        self.insert.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.insert.setPopupMode(QToolButton.InstantPopup)
        self.insert.setToolTip("Add a template of any piece the engine draws (Ctrl+I)")
        self.insert.setAccessibleName("Insert piece")
        self.insert.setMenu(self._piece_menu())
        self.fmt = QToolButton()
        self.fmt.setText("Format")
        icons.bind(self.fmt, "braces")
        self.fmt.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.fmt.setToolTip("Tidy the JSON: one piece per line")
        self.fmt.clicked.connect(self.format_visual)
        vh.addWidget(self.insert)
        vh.addWidget(self.fmt)
        bl.addLayout(vh)
        self.visual = JsonEdit()
        self.visual.setAccessibleName("Pieces as JSON")
        self.vis_label.setBuddy(self.visual)
        bl.addWidget(self.visual, 1)
        self.vis_status = muted()
        self.vis_status.setTextFormat(Qt.RichText)
        bl.addWidget(self.vis_status)
        split.addWidget(bottom)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([190, 400])
        lay.addWidget(split, 1)

        self.sid.textEdited.connect(self._changed)
        self.layout_box.currentIndexChanged.connect(self._changed)
        self.tail.valueChanged.connect(self._changed)
        self.keep.toggled.connect(self._changed)
        self.say.textChanged.connect(self._changed)
        self.show_edit.textEdited.connect(self._changed)
        self._vis_timer = QTimer(self, singleShot=True, interval=350, timeout=self._changed)
        self._vis_text = ""
        self.visual.textChanged.connect(self._visual_typed)
        self.visual.cursorPositionChanged.connect(self._piece_under_cursor)

    def _visual_typed(self):
        # textChanged also fires when the highlighter recolours (a theme change): only real edits count
        text = self.visual.toPlainText()
        if not self._loading and text != self._vis_text:
            self._vis_text = text
            self._vis_timer.start()

    def _piece_menu(self) -> QMenu:
        menu = QMenu(self)
        for group in P.GROUPS:
            sub = menu.addMenu(group)
            for p in P.PIECES:
                if p.group == group:
                    act = sub.addAction(f"{p.kind}\t{p.summary}")
                    act.setStatusTip(p.notes or p.summary)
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
        self.show_edit.setText(str(seg.get("show", "")))
        vis = seg.get("visual", [])
        self.visual.setPlainText(dump_pieces(vis) if isinstance(vis, list) else json.dumps(vis))
        self._vis_text = self.visual.toPlainText()
        self.visual.set_invalid(False)
        self._loading = False
        self._check_visual()

    def _sentences(self) -> list[str]:
        return [ln.strip() for ln in self.say.toPlainText().splitlines() if ln.strip()]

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
            self.vis_status.setText(f"<span style='color:{theme.status('error')}'>{err}</span> "
                                    "(the last valid pieces are kept)")
            return None
        self.visual.set_invalid(False)
        probs = []
        for pi, piece in enumerate(v):
            probs += sm.validate_piece(piece, len(self._sentences()) or 1, None, pi)
        if probs:
            self.vis_status.setText("<br>".join(
                f"<span style='color:{theme.status('error' if p.level == 'error' else 'warn')}'>Piece {p.piece + 1}: {p.message}</span>"
                for p in probs[:5]))
        else:
            self.vis_status.setText(f"{len(v)} piece{'s' if len(v) != 1 else ''}, no problems")
        return v

    def _changed(self, *_):
        if self._loading:
            return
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
        seg["show"] = self.show_edit.text().strip()
        v = self._check_visual()
        if v is not None:
            seg["visual"] = v
        self.seg = seg
        self.edited.emit(sm.clone(seg))

    # ------------------------------------------------------------------ pieces
    def insert_piece(self, kind: str):
        v, err = self._parse_visual()
        if v is None:
            QMessageBox.information(self, "Insert Piece", f"Fix the pieces' JSON first.\n\n{err}")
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
        v, _ = self._parse_visual()
        if v is not None:
            self.visual.setPlainText(dump_pieces(v))

    def _piece_under_cursor(self):
        m = CUE_KEY.search(self.visual.textCursor().block().text())
        spec = P.BY_KIND.get(m.group(1)) if m else None
        if spec:
            extra = f" {spec.notes}" if spec.notes else ""
            if spec.labels:
                extra += f' Words on screen: "labels": {{{", ".join(spec.labels)}}}.'
            self.status.emit(f"{spec.kind}: {spec.summary}.{extra}")


class EditorTabs(QTabWidget):
    """Segment, Raw JSON and Problems."""
    problemActivated = Signal(int)
    status = Signal(str)

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        self.current = -1
        self._raw_dirty = False
        self.setDocumentMode(True)

        self.form = SegmentForm()
        self.form.edited.connect(self._segment_edited)
        self.form.status.connect(self.status)
        self.addTab(self.form, "Segment")

        raw = QWidget()
        rl = QVBoxLayout(raw)
        rl.setContentsMargins(8, 8, 8, 8)
        rl.setSpacing(8)
        self.raw = JsonEdit()
        self.raw.setAccessibleName("The whole script as JSON")
        self.raw.textChanged.connect(self._raw_edited)
        rl.addWidget(self.raw, 1)
        rrow = QHBoxLayout()
        self.raw_status = muted()
        self.raw_status.setTextFormat(Qt.RichText)
        rrow.addWidget(self.raw_status, 1)
        self.raw_revert = QPushButton("Revert")
        self.raw_apply = QPushButton("Apply")
        self.raw_apply.setProperty("primary", True)
        self.raw_revert.clicked.connect(self.refresh_raw)
        self.raw_apply.clicked.connect(self.apply_raw)
        rrow.addWidget(self.raw_revert)
        rrow.addWidget(self.raw_apply)
        rl.addLayout(rrow)
        self.addTab(raw, "Raw JSON")

        self.problems = QTreeWidget()
        self.problems.setAccessibleName("Problems")
        self.problems.setRootIsDecorated(False)
        self.problems.setHeaderLabels(["", "Where", "Problem"])
        self.problems.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.problems.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.problems.setIconSize(icons.SIZE)
        self.problems.itemActivated.connect(self._goto_problem)
        self.addTab(self.problems, "Problems")
        self.currentChanged.connect(lambda i: self.refresh_raw() if i == 1 and not self._raw_dirty else None)

    # ------------------------------------------------------------------ segment
    def show_segment(self, i: int):
        self.current = i
        if 0 <= i < len(self.state.segments):
            self.form.setEnabled(True)
            self.form.load(self.state.segments[i])
        else:
            self.form.setEnabled(False)

    def _segment_edited(self, seg):
        if 0 <= self.current < len(self.state.segments):
            self.state.update_segment(self.current, seg, self)

    def reload_segment(self):
        if 0 <= self.current < len(self.state.segments):
            self.form.load(self.state.segments[self.current])

    # ------------------------------------------------------------------ problems
    def refresh_problems(self):
        problems = sm.validate(self.state.script) if self.state.project else []
        self.problems.clear()
        for p in problems:
            err = p.level == "error"
            it = QTreeWidgetItem(["Error" if err else "Warning", p.where(self.state.script), p.message])
            it.setIcon(0, icons.icon("x-circle" if err else "alert", theme.status("error" if err else "warn")))
            it.setData(0, Qt.UserRole, p.segment)
            self.problems.addTopLevelItem(it)
        if not problems and self.state.project:
            it = QTreeWidgetItem(["", "", "No problems"])
            it.setIcon(0, icons.icon("check-circle", theme.status("ok")))
            self.problems.addTopLevelItem(it)
        self.setTabText(2, f"Problems ({len(problems)})" if problems else "Problems")

    def _goto_problem(self, it):
        seg = it.data(0, Qt.UserRole)
        if seg is not None:
            self.setCurrentIndex(0)
            self.problemActivated.emit(seg)

    # ------------------------------------------------------------------ raw JSON
    def refresh_raw(self):
        self.raw.blockSignals(True)
        self.raw.setPlainText(sm.dumps(self.state.script) if self.state.project else "")
        self.raw.blockSignals(False)
        self._raw_text = self.raw.toPlainText()
        self._raw_dirty = False
        self.raw.set_invalid(False)
        self.raw_status.setText("")
        self.raw_apply.setEnabled(False)
        self.raw_revert.setEnabled(False)

    def _raw_edited(self):
        if self.raw.toPlainText() == getattr(self, "_raw_text", None):
            return  # recoloured, not edited
        self._raw_dirty = True
        self.raw_apply.setEnabled(True)
        self.raw_revert.setEnabled(True)
        try:
            sm.loads(self.raw.toPlainText())
            self.raw.set_invalid(False)
            self.raw_status.setText("Edited: Apply to use it")
        except ValueError as e:
            self.raw.set_invalid(True)
            self.raw_status.setText(f"<span style='color:{theme.status('error')}'>{e}</span>")

    def apply_raw(self):
        try:
            data = sm.loads(self.raw.toPlainText())
        except ValueError as e:
            QMessageBox.warning(self, "Raw JSON", str(e))
            return
        errs = sm.errors(sm.validate(data))
        if errs and QMessageBox.question(
                self, "Raw JSON", f"The script has {len(errs)} error(s), for example:\n{errs[0].where(data)}: "
                f"{errs[0].message}\n\nApply it anyway? Rendering waits until they are fixed.") != QMessageBox.Yes:
            return
        self._raw_dirty = False
        self.state.replace_script(data, self)
        self.refresh_raw()

    def script_changed(self, source):
        self.refresh_problems()
        if not self._raw_dirty and self.currentIndex() == 1 and source is not self:
            self.refresh_raw()
