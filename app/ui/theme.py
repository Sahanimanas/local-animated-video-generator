"""Design tokens and the Qt style sheet. Flat and light: white surfaces on a cool grey page, the brand
blue (#0A55EB) for actions and selection, the brand orange (#F26522) for the keyboard focus ring and
the active-page marker. Text colours keep at least 4.5:1 against their background."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

T = {
    "bg": "#F3F5F9",
    "surface": "#FFFFFF",
    "surface_alt": "#F8FAFD",
    "border": "#D6DDE8",
    "border_strong": "#AEB9CC",
    "text": "#0F172A",
    "text_muted": "#4A5568",     # 7.4:1 on white
    "text_faint": "#5F6B7D",     # 5.4:1 on white, for hints
    "primary": "#0A55EB",        # 5.9:1 with white text
    "primary_hover": "#0848C8",
    "primary_press": "#063BA3",
    "primary_soft": "#E7EFFE",
    "accent": "#F26522",
    "accent_soft": "#FEEFE6",
    "success": "#157F3D",
    "success_soft": "#E5F5EB",
    "warning": "#9A4A06",
    "warning_soft": "#FDF3E3",
    "danger": "#B42318",
    "danger_soft": "#FDECEA",
    "focus": "#F26522",
    "code_bg": "#0F172A",
    "code_text": "#E2E8F0",
}

RADIUS = 8
MONO = "Cascadia Mono"


def ui_font_family() -> str:
    """Inter when it is installed (or bundled in app/assets/fonts), Segoe UI otherwise."""
    fams = set(QFontDatabase.families())
    return "Inter" if "Inter" in fams else "Segoe UI"


def mono_family() -> str:
    fams = set(QFontDatabase.families())
    for f in (MONO, "Cascadia Code", "Consolas"):
        if f in fams:
            return f
    return "Courier New"


def load_bundled_fonts(folder) -> None:
    from pathlib import Path
    folder = Path(folder)
    if folder.is_dir():
        for f in list(folder.glob("*.ttf")) + list(folder.glob("*.otf")):
            QFontDatabase.addApplicationFont(str(f))


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
    family = ui_font_family()
    font = QFont(family, 10)
    font.setHintingPreference(QFont.PreferNoHinting)
    app.setFont(font)
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(T["bg"]))
    pal.setColor(QPalette.WindowText, QColor(T["text"]))
    pal.setColor(QPalette.Base, QColor(T["surface"]))
    pal.setColor(QPalette.AlternateBase, QColor(T["surface_alt"]))
    pal.setColor(QPalette.Text, QColor(T["text"]))
    pal.setColor(QPalette.Button, QColor(T["surface"]))
    pal.setColor(QPalette.ButtonText, QColor(T["text"]))
    pal.setColor(QPalette.Highlight, QColor(T["primary"]))
    pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ToolTipBase, QColor(T["text"]))
    pal.setColor(QPalette.ToolTipText, QColor("#FFFFFF"))
    pal.setColor(QPalette.PlaceholderText, QColor(T["text_faint"]))
    pal.setColor(QPalette.Link, QColor(T["primary"]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor("#8A94A6"))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet(family))


def stylesheet(family: str) -> str:
    t = dict(T, family=family, mono=mono_family(), r=RADIUS)
    return """
* {{ font-family: "{family}"; }}
QWidget {{ color: {text}; }}
QMainWindow, #Page {{ background: {bg}; }}
QToolTip {{ background: {text}; color: #FFFFFF; border: none; padding: 6px 8px; border-radius: 6px; }}

/* ---------------- sidebar */
#Sidebar {{ background: {surface}; border-right: 1px solid {border}; }}
#AppName {{ font-size: 11pt; font-weight: 700; color: {text}; }}
#AppTag {{ color: {text_muted}; font-size: 8.5pt; }}
#Nav {{ background: transparent; border: 2px solid transparent; border-radius: 10px; outline: none; padding: 2px 0; margin: 0 4px; }}
#Nav::item {{ height: 40px; padding-left: 12px; margin: 2px 10px; border-radius: 8px; border-left: 3px solid transparent; color: {text_muted}; }}
#Nav::item:hover {{ background: {surface_alt}; color: {text}; }}
#Nav::item:selected {{ background: {primary_soft}; color: {primary}; border-left: 3px solid {accent}; font-weight: 600; }}
#Nav[kb="true"] {{ border: 2px solid {focus}; }}
#SideFoot {{ color: {text_faint}; font-size: 8.5pt; }}

/* ---------------- page header */
#PageTitle {{ font-size: 17pt; font-weight: 700; color: {text}; }}
#PageSub {{ color: {text_muted}; font-size: 9.5pt; }}
#ProjectPill {{ background: {surface}; border: 1px solid {border}; border-radius: 14px; padding: 4px 12px; color: {text_muted}; }}
#DirtyDot {{ color: {accent}; font-weight: 700; }}

/* ---------------- cards */
#Card {{ background: {surface}; border: 1px solid {border}; border-radius: {r}px; }}
#CardTitle {{ font-size: 11pt; font-weight: 700; }}
#StepNo {{ background: {primary_soft}; color: {primary}; border-radius: 13px; font-weight: 700; min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px; qproperty-alignment: AlignCenter; }}
#Muted {{ color: {text_muted}; }}
#Hint {{ color: {text_faint}; font-size: 9pt; }}
#FieldLabel {{ color: {text_muted}; font-weight: 600; font-size: 9pt; }}
#Section {{ font-size: 10.5pt; font-weight: 700; color: {text}; padding-top: 4px; }}

/* ---------------- banners */
#Banner[kind="error"] {{ background: {danger_soft}; border: 1px solid #F3B8B2; border-radius: {r}px; }}
#Banner[kind="warning"] {{ background: {warning_soft}; border: 1px solid #F1D19B; border-radius: {r}px; }}
#Banner[kind="success"] {{ background: {success_soft}; border: 1px solid #A9DDBB; border-radius: {r}px; }}
#Banner[kind="info"] {{ background: {primary_soft}; border: 1px solid #B9CEFB; border-radius: {r}px; }}
#BannerTitle {{ font-weight: 700; }}
#Banner[kind="error"] #BannerTitle {{ color: {danger}; }}
#Banner[kind="warning"] #BannerTitle {{ color: {warning}; }}
#Banner[kind="success"] #BannerTitle {{ color: {success}; }}
#Banner[kind="info"] #BannerTitle {{ color: {primary}; }}

/* ---------------- buttons: 36px tall, a 2px border so focus never shifts the layout */
QPushButton, QToolButton {{
    background: {surface}; color: {text}; border: 2px solid {border}; border-radius: {r}px;
    padding: 5px 14px; min-height: 22px; }}
QPushButton:hover, QToolButton:hover {{ background: {surface_alt}; border-color: {border_strong}; }}
QPushButton:pressed, QToolButton:pressed {{ background: #EDF1F7; }}
QPushButton:focus, QToolButton:focus {{ border-color: {focus}; }}
QPushButton:disabled, QToolButton:disabled {{ color: #8A94A6; background: #F1F4F8; border-color: #E2E7EF; }}
QPushButton[variant="primary"] {{ background: {primary}; color: #FFFFFF; border-color: {primary}; font-weight: 600; }}
QPushButton[variant="primary"]:hover {{ background: {primary_hover}; border-color: {primary_hover}; }}
QPushButton[variant="primary"]:pressed {{ background: {primary_press}; }}
QPushButton[variant="primary"]:focus {{ border-color: {focus}; }}
QPushButton[variant="primary"]:disabled {{ background: #A9BFEF; border-color: #A9BFEF; color: #FFFFFF; }}
QPushButton[variant="danger"] {{ color: {danger}; }}
QPushButton[variant="danger"]:hover {{ background: {danger_soft}; border-color: #F3B8B2; }}
QPushButton[variant="ghost"], QToolButton[variant="ghost"] {{ background: transparent; border-color: transparent; }}
QPushButton[variant="ghost"]:hover, QToolButton[variant="ghost"]:hover {{ background: {primary_soft}; border-color: transparent; }}
QPushButton[variant="ghost"]:focus, QToolButton[variant="ghost"]:focus {{ border-color: {focus}; }}
QToolButton[iconOnly="true"] {{ padding: 5px; min-width: 22px; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

/* ---------------- inputs */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {surface}; border: 1px solid {border_strong}; border-radius: 6px; padding: 6px 8px;
    selection-background-color: {primary}; selection-color: #FFFFFF; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border: 2px solid {primary}; padding: 5px 7px; }}
QLineEdit:disabled, QComboBox:disabled {{ background: #F1F4F8; color: #6B7586; }}
QLineEdit[invalid="true"], QPlainTextEdit[invalid="true"] {{ border: 2px solid {danger}; padding: 5px 7px; }}
QPlainTextEdit[code="true"] {{ font-family: "{mono}"; font-size: 9.5pt; }}
QPlainTextEdit#Log {{ background: {code_bg}; color: {code_text}; border: 1px solid {code_bg}; font-family: "{mono}"; font-size: 9pt; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ border: 1px solid {border}; background: {surface}; selection-background-color: {primary_soft}; selection-color: {text}; outline: none; padding: 4px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {{ width: 18px; border: none; }}
QCheckBox {{ spacing: 8px; padding: 3px; border: 2px solid transparent; border-radius: 6px; }}
QCheckBox:focus {{ border-color: {focus}; }}

/* ---------------- lists and tabs */
QListWidget, QTreeWidget, QTableWidget {{ background: {surface}; border: 1px solid {border}; border-radius: {r}px; outline: none; padding: 4px; }}
QListWidget:focus, QTreeWidget:focus, QTableWidget:focus {{ border: 2px solid {focus}; padding: 3px; }}
QListWidget::item {{ padding: 8px 8px; border-radius: 6px; }}
QListWidget::item:hover {{ background: {surface_alt}; }}
QListWidget::item:selected {{ background: {primary_soft}; color: {text}; }}
QTreeWidget::item {{ padding: 6px 4px; }}
QTreeWidget::item:selected {{ background: {primary_soft}; color: {text}; }}
QHeaderView::section {{ background: {surface_alt}; border: none; border-bottom: 1px solid {border}; padding: 6px 8px; font-weight: 600; color: {text_muted}; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {border}; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {text_muted}; padding: 9px 16px; border: 2px solid transparent; border-bottom: 3px solid transparent; font-weight: 600; }}
QTabBar::tab:hover {{ color: {text}; }}
QTabBar::tab:selected {{ color: {primary}; border-bottom: 3px solid {primary}; }}
QTabBar::tab:focus {{ border: 2px solid {focus}; border-bottom: 3px solid {primary}; border-radius: 4px; }}

QProgressBar {{ background: #E4E9F2; border: none; border-radius: 5px; height: 10px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {primary}; border-radius: 5px; }}
QSlider::groove:horizontal {{ height: 6px; background: #DDE3EE; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {primary}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {surface}; border: 2px solid {primary}; width: 14px; height: 14px; margin: -6px 0; border-radius: 9px; }}
QSlider:focus::handle:horizontal {{ border-color: {focus}; }}
QSplitter::handle {{ background: transparent; }}
QSplitter::handle:horizontal {{ width: 10px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #C5CEDC; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #A7B3C6; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #C5CEDC; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QMenu {{ background: {surface}; border: 1px solid {border}; padding: 6px; }}
QMenu::item {{ padding: 7px 18px 7px 12px; border-radius: 5px; }}
QMenu::item:selected {{ background: {primary_soft}; color: {text}; }}
QMenu::item:disabled {{ color: {text_faint}; font-weight: 700; }}
QMenu::separator {{ height: 1px; background: {border}; margin: 5px 4px; }}
QStatusBar {{ background: {surface}; border-top: 1px solid {border}; color: {text_muted}; }}
#VideoFrame {{ background: #0B1220; border-radius: {r}px; }}
""".format(**t)
