"""Projects: start a new video from the sample, open a project folder, or pick a recent one."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, Signal
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QVBoxLayout, QWidget)

from ...core.project import Project, slug
from .. import icons
from ..theme import T
from ..widgets import Banner, Card, Field, PageHeader, button, label, page


def default_location() -> Path:
    docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home())
    return Path(docs) / "Explainer videos"


class NewProjectDialog(QDialog):
    def __init__(self, parent=None, location: Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("New project")
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(14)
        lay.addWidget(label("New project", "CardTitle"))
        lay.addWidget(label("It starts from a sample script: the host says hello, a title, two narrated segments "
                            "and a summary. Change every word of it on the Script page.", "Muted", wrap=True))
        self.title = QLineEdit("The Pythagorean theorem")
        self.title.selectAll()
        lay.addWidget(Field("&Video title", self.title, "Shown on the title card and in the corner header."))
        row = QHBoxLayout()
        self.where = QLineEdit(str(location or default_location()))
        browse = button("Browse...", "folder-open")
        browse.clicked.connect(self.browse)
        row.addWidget(self.where, 1)
        row.addWidget(browse)
        holder = QWidget()
        holder.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        self.where_field = Field("Save &in", holder)
        self.where_field.label.setBuddy(self.where)
        self.where.setAccessibleName("Save in")
        lay.addWidget(self.where_field)
        self.final = label("", "Hint", wrap=True)
        lay.addWidget(self.final)
        self.error = label("", "", wrap=True)
        self.error.setStyleSheet(f"color: {T['danger']};")
        self.error.hide()
        lay.addWidget(self.error)
        bb = QDialogButtonBox()
        self.ok = bb.addButton("Create project", QDialogButtonBox.AcceptRole)
        self.ok.setProperty("variant", "primary")
        cancel = bb.addButton("Cancel", QDialogButtonBox.RejectRole)
        cancel.setCursor(Qt.PointingHandCursor)
        self.ok.setCursor(Qt.PointingHandCursor)
        bb.accepted.connect(self.try_accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.title.textChanged.connect(self.update_final)
        self.where.textChanged.connect(self.update_final)
        self.update_final()

    def folder(self) -> Path:
        return Path(self.where.text().strip()) / slug(self.title.text())

    def update_final(self):
        self.final.setText(f"Project folder: {self.folder()}")
        self.ok.setEnabled(bool(self.title.text().strip() and self.where.text().strip()))

    def browse(self):
        d = QFileDialog.getExistingDirectory(self, "Save projects in", self.where.text())
        if d:
            self.where.setText(d)

    def try_accept(self):
        f = self.folder()
        if Project.is_project(f):
            self.error.setText(f"{f} is already a project. Choose another title or folder, or open it instead.")
            self.error.show()
            return
        self.accept()


class ProjectsPage(QWidget):
    openRequested = Signal(str)
    createRequested = Signal(str, str)  # folder, title

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        w, lay = page()
        outer.addWidget(w)
        head = PageHeader("Projects", "A project is a folder: its script, narration, and the videos made from it.")
        lay.addWidget(head)
        self.banner = Banner()
        lay.addWidget(self.banner)

        actions = QHBoxLayout()
        actions.setSpacing(14)
        new_card = Card("Start a new video")
        new_card.body.addWidget(label("From a sample script with the host, a title, narrated segments and a summary.", "Muted", wrap=True))
        self.new_btn = button("New project", "folder-plus", "primary")
        self.new_btn.setShortcut("Ctrl+N")
        self.new_btn.setToolTip("New project (Ctrl+N)")
        self.new_btn.clicked.connect(self.new_project)
        new_card.body.addWidget(self.new_btn, 0, Qt.AlignLeft)
        open_card = Card("Open a project")
        open_card.body.addWidget(label("Any folder with a script.json in it.", "Muted", wrap=True))
        self.open_btn = button("Open folder...", "folder-open")
        self.open_btn.setShortcut("Ctrl+O")
        self.open_btn.setToolTip("Open a project folder (Ctrl+O)")
        self.open_btn.clicked.connect(self.open_folder)
        open_card.body.addWidget(self.open_btn, 0, Qt.AlignLeft)
        actions.addWidget(new_card, 1)
        actions.addWidget(open_card, 1)
        lay.addLayout(actions)

        recent = Card("Recent projects")
        self.recent = QListWidget()
        self.recent.setAccessibleName("Recent projects")
        self.recent.setIconSize(icons.ICON_SIZE)
        self.recent.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.recent.setTextElideMode(Qt.ElideMiddle)
        self.recent.itemActivated.connect(lambda it: self.openRequested.emit(it.data(Qt.UserRole)))
        self.recent.currentItemChanged.connect(lambda *_: self._update_buttons())
        recent.body.addWidget(self.recent, 1)
        row = QHBoxLayout()
        self.open_recent = button("Open", "folder-open", "primary")
        self.open_recent.clicked.connect(self._open_current)
        self.forget = button("Remove from list", "x")
        self.forget.clicked.connect(self._forget_current)
        row.addWidget(self.open_recent)
        row.addWidget(self.forget)
        row.addStretch(1)
        self.empty = label("No recent projects yet. Start a new one above.", "Hint")
        recent.body.addWidget(self.empty)
        recent.body.addLayout(row)
        lay.addWidget(recent, 1)
        self.refresh()

    def refresh(self):
        self.recent.clear()
        cur = str(self.state.project.folder) if self.state.project else ""
        for folder in self.state.settings.recent():
            exists = Project.is_project(Path(folder))
            name = Path(folder).name
            it = QListWidgetItem(icons.icon("folder", T["primary"] if exists else T["text_faint"]),
                                 f"{name}{'   (open now)' if folder == cur else ''}\n{folder}" if exists
                                 else f"{name}   (missing)\n{folder}")
            it.setData(Qt.UserRole, folder)
            it.setToolTip(folder)
            if not exists:
                it.setForeground(Qt.gray)
            self.recent.addItem(it)
        self.empty.setVisible(self.recent.count() == 0)
        self.recent.setVisible(self.recent.count() > 0)
        if self.recent.count():
            self.recent.setCurrentRow(0)
        self._update_buttons()

    def _update_buttons(self):
        has = self.recent.currentItem() is not None
        self.open_recent.setEnabled(has)
        self.forget.setEnabled(has)

    def _open_current(self):
        it = self.recent.currentItem()
        if it:
            self.openRequested.emit(it.data(Qt.UserRole))

    def _forget_current(self):
        it = self.recent.currentItem()
        if it:
            self.state.settings.remove_recent(it.data(Qt.UserRole))
            self.refresh()

    def new_project(self):
        loc = self.state.settings.value("projects/location", "")
        dlg = NewProjectDialog(self, Path(loc) if loc else None)
        if dlg.exec() == QDialog.Accepted:
            self.state.settings.set_value("projects/location", dlg.where.text().strip())
            self.createRequested.emit(str(dlg.folder()), dlg.title.text().strip())

    def open_folder(self):
        start = self.state.settings.value("projects/location", "") or str(default_location())
        d = QFileDialog.getExistingDirectory(self, "Open a project folder", start)
        if not d:
            return
        if not Project.is_project(Path(d)):
            QMessageBox.warning(self, "Not a project", f"{d} has no script.json.\n\nChoose the project folder itself, "
                                "or start a new project.")
            return
        self.openRequested.emit(d)
