"""Design tokens + generated Qt stylesheet."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QFontDatabase

CHEVRON = (Path(__file__).parent / "assets" / "chevron.svg").as_posix()

ACCENTS = {
    "violet": ("#7C5CFF", "#22D3EE"),
    "ocean": ("#3B82F6", "#06B6D4"),
    "emerald": ("#10B981", "#A3E635"),
    "sunset": ("#F97316", "#EC4899"),
    "rose": ("#F43F5E", "#A855F7"),
}

PALETTES = {
    "dark": {
        "bg": "#0B0D14", "sidebar": "#0F121B", "surface": "#141824", "surface2": "#1B2030",
        "input": "#10131D", "border": "#242A3B", "text": "#E8EAF2", "muted": "#8A90A6",
        "faint": "#5B6177", "danger": "#FF5C7A", "success": "#2EE59D", "warning": "#FFB547",
    },
    "light": {
        "bg": "#F4F5FA", "sidebar": "#FFFFFF", "surface": "#FFFFFF", "surface2": "#EEF0F6",
        "input": "#F8F9FC", "border": "#E1E4ED", "text": "#141726", "muted": "#626a82",
        "faint": "#9AA0B4", "danger": "#E11D48", "success": "#059669", "warning": "#D97706",
    },
}

_icon_family = None
ICON_FONT_FILE = Path(__file__).parent / "assets" / "inputbot-icons.ttf"

# Font fallback lists: the first family that exists is used, later ones fill in missing glyphs.
# Windows has Segoe; Ubuntu has "Ubuntu"; most other Linux desktops have Noto Sans / DejaVu.
TEXT_FONTS = ["Segoe UI Variable Text", "Segoe UI", "Ubuntu", "Noto Sans", "DejaVu Sans"]
DISPLAY_FONTS = ["Segoe UI Variable Display", "Segoe UI", "Ubuntu", "Noto Sans", "DejaVu Sans"]
MONO_FONTS = ["Cascadia Mono", "Consolas", "Ubuntu Mono", "DejaVu Sans Mono", "monospace"]


def ui_families() -> list[str]:
    """Text fonts first (so metrics come from a real text font), icon font as glyph fallback."""
    return TEXT_FONTS[:1] + TEXT_FONTS[2:4] + [icon_font()] + TEXT_FONTS[1:2] + TEXT_FONTS[4:]


def css_fonts(families: list[str]) -> str:
    return ", ".join(f'"{f}"' if f != "monospace" else f for f in families)


def icon_font() -> str:
    """Segoe Fluent Icons on Windows; elsewhere a bundled Tabler-based font that maps the
    same code points (built by tools/make_icon_font.py)."""
    global _icon_family
    if _icon_family is None:
        fams = set(QFontDatabase.families())
        if "Segoe Fluent Icons" in fams:
            _icon_family = "Segoe Fluent Icons"
        elif "Segoe MDL2 Assets" in fams:
            _icon_family = "Segoe MDL2 Assets"
        else:
            fid = QFontDatabase.addApplicationFont(str(ICON_FONT_FILE))
            loaded = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
            _icon_family = loaded[0] if loaded else "InputBot Icons"
    return _icon_family


def tokens(theme: str, accent: str) -> dict:
    t = dict(PALETTES.get(theme, PALETTES["dark"]))
    a1, a2 = ACCENTS.get(accent, ACCENTS["violet"])
    c = QColor(a1)
    t.update(accent=a1, accent2=a2, theme=theme,
             accent_soft=f"rgba({c.red()},{c.green()},{c.blue()},{0.16 if theme == 'dark' else 0.12})",
             accent_mid=f"rgba({c.red()},{c.green()},{c.blue()},0.35)")
    return t


def stylesheet(t: dict) -> str:
    grad = f"qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['accent']}, stop:1 {t['accent2']})"
    return f"""
* {{ font-family: {css_fonts(ui_families())}; font-size: 13px; color: {t['text']}; outline: 0; }}
QMainWindow, QDialog, #Root {{ background: {t['bg']}; }}
QWidget#Page, QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
#Sidebar {{ background: {t['sidebar']}; border-right: 1px solid {t['border']}; }}
#Card {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 14px; }}
#Hero {{ border-radius: 16px; background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['accent']}, stop:1 {t['accent2']}); }}
#Hero QLabel {{ color: white; background: transparent; }}
#StatusBar {{ background: {t['sidebar']}; border-top: 1px solid {t['border']}; }}
QLabel {{ background: transparent; }}
QLabel#AccentGlyph {{ color: {t['accent']}; }}
QLabel#FieldLabel {{ font-weight: 500; }}
#TopBar {{ background: {t['sidebar']}; border-bottom: 1px solid {t['border']}; }}
#TabBar {{ background: {t['sidebar']}; border-top: 1px solid {t['border']}; }}
QPushButton#IconDanger {{ background: rgba(255,92,122,0.14); border: 1px solid rgba(255,92,122,0.45); color: {t['danger']}; border-radius: 17px; min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px; padding: 0; font-size: 15px; }}
QPushButton#IconDanger:hover {{ background: rgba(255,92,122,0.28); }}
QLabel#H1 {{ font-size: 21px; font-weight: 700; font-family: {css_fonts(DISPLAY_FONTS)}; }}
QLabel#H2 {{ font-size: 15px; font-weight: 600; }}
QLabel#Muted {{ color: {t['muted']}; }}
QLabel#Faint {{ color: {t['faint']}; font-size: 12px; }}
QLabel#Brand {{ font-size: 15px; font-weight: 700; font-family: {css_fonts(DISPLAY_FONTS)}; }}
QLabel#StatValue {{ font-size: 20px; font-weight: 700; font-family: {css_fonts(DISPLAY_FONTS)}; }}
QLabel#Pill {{ background: {t['accent_soft']}; color: {t['accent']}; border-radius: 9px; padding: 2px 9px; font-size: 11px; font-weight: 600; }}
QLabel#PillOk {{ background: rgba(46,229,157,0.14); color: {t['success']}; border-radius: 9px; padding: 2px 9px; font-size: 11px; font-weight: 600; }}
QLabel#PillWarn {{ background: rgba(255,181,71,0.15); color: {t['warning']}; border-radius: 9px; padding: 2px 9px; font-size: 11px; font-weight: 600; }}
QLabel#Kbd {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-bottom-width: 2px; border-radius: 6px; padding: 1px 7px; font-family: {css_fonts(MONO_FONTS)}; font-size: 12px; }}

QPushButton {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 7px 12px; font-weight: 500; }}
QPushButton:hover {{ border-color: {t['accent']}; }}
QPushButton:pressed {{ background: {t['accent_soft']}; }}
QPushButton:disabled {{ color: {t['faint']}; }}
QPushButton#Primary {{ background: {grad}; border: none; color: white; font-weight: 600; }}
QPushButton#Primary:hover {{ background: {t['accent']}; }}
QPushButton#Primary:disabled {{ background: {t['surface2']}; color: {t['faint']}; }}
QPushButton#Danger {{ background: rgba(255,92,122,0.12); border: 1px solid rgba(255,92,122,0.45); color: {t['danger']}; font-weight: 600; }}
QPushButton#Danger:hover {{ background: rgba(255,92,122,0.22); }}
QPushButton#Ghost {{ background: transparent; border: none; color: {t['muted']}; padding: 6px 8px; }}
QPushButton#Ghost:hover {{ color: {t['text']}; background: {t['surface2']}; }}
QPushButton#HeroBtn {{ background: rgba(255,255,255,0.18); border: 1px solid rgba(255,255,255,0.35); color: white; font-weight: 600; }}
QPushButton#HeroBtn:hover {{ background: rgba(255,255,255,0.28); }}
QPushButton#Nav {{ text-align: left; border: none; background: transparent; padding: 10px 12px; border-radius: 10px; color: {t['muted']}; font-weight: 500; }}
QPushButton#Nav:hover {{ background: {t['surface2']}; color: {t['text']}; }}
QPushButton#Nav:checked {{ background: {t['accent_soft']}; color: {t['text']}; font-weight: 600; }}
QPushButton#Seg {{ border: none; background: transparent; border-radius: 8px; padding: 6px 12px; color: {t['muted']}; }}
QPushButton#Seg:checked {{ background: {t['surface']}; color: {t['text']}; font-weight: 600; border: 1px solid {t['border']}; }}
#SegWrap {{ background: {t['surface2']}; border-radius: 10px; }}
QPushButton#Swatch {{ border-radius: 14px; min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px; padding: 0; }}

QLineEdit, QAbstractSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background: {t['input']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 6px 10px;
    selection-background-color: {t['accent']}; selection-color: white; }}
QPlainTextEdit, QTextEdit {{ padding: 8px; }}
QLineEdit:focus, QAbstractSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {t['accent']}; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0; border: none; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url({CHEVRON}); width: 12px; height: 12px; margin-right: 8px; }}
QComboBox QAbstractItemView {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 4px; selection-background-color: {t['accent_soft']}; selection-color: {t['text']}; }}

QSlider::groove:horizontal {{ height: 6px; background: {t['surface2']}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {grad}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: white; border: 3px solid {t['accent']}; width: 12px; height: 12px; margin: -6px 0; border-radius: 9px; }}

QProgressBar {{ background: {t['surface2']}; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {grad}; border-radius: 4px; }}

QListWidget, QTableWidget, QTreeWidget {{ background: transparent; border: none; }}
QListWidget::item {{ padding: 9px 10px; border-radius: 10px; margin: 1px 0; }}
QListWidget::item:hover {{ background: {t['surface2']}; }}
QListWidget::item:selected {{ background: {t['accent_soft']}; color: {t['text']}; }}
QTableWidget {{ gridline-color: transparent; selection-background-color: {t['accent_soft']}; selection-color: {t['text']}; }}
QTableWidget::item {{ padding: 4px 6px; border-bottom: 1px solid {t['border']}; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{ background: transparent; color: {t['muted']}; border: none; border-bottom: 1px solid {t['border']}; padding: 6px; font-weight: 600; }}
QTableCornerButton::section {{ background: transparent; border: none; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t['faint']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ width: 0; height: 0; background: none; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {t['border']}; background: {t['input']}; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; }}

QMenu {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 18px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t['accent_soft']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 4px 6px; }}
QToolTip {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 6px; padding: 5px 8px; }}
QTimeEdit, QDateTimeEdit {{ min-width: 90px; }}
"""
