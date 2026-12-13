"""Reusable styled widgets."""
from __future__ import annotations

from PySide6.QtCore import (Property, QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QColorDialog, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QSizePolicy, QSlider, QSpinBox, QVBoxLayout, QWidget)

from . import theme

CURRENT: dict = {}  # live design tokens (set by the app when the theme changes)


def glyph(code: str, size: int = 16, color: str | None = None) -> QLabel:
    lbl = QLabel(code)
    css = glyph_css(size)
    if color == "accent":
        lbl.setObjectName("AccentGlyph")
    elif color:
        css += f" color: {color};"
    lbl.setStyleSheet(css)
    lbl.setFixedWidth(size + 6)
    lbl.setAlignment(Qt.AlignCenter)
    return lbl


def glyph_css(size: int) -> str:
    # the app stylesheet sets font-size on *, so icon fonts must be sized via stylesheet too
    return f'font-family: "{theme.icon_font()}"; font-size: {size}px;'


def label(text: str, obj: str | None = None, wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    if obj:
        lbl.setObjectName(obj)
    lbl.setWordWrap(wrap)
    return lbl


def button(text: str, obj: str | None = None, icon: str | None = None, tip: str | None = None) -> QPushButton:
    text = text.replace("&", "&&")
    b = QPushButton(text)
    if obj:
        b.setObjectName(obj)
    if icon:
        b.setText(f"{icon}  {text}" if text else icon)
        f = b.font()
        f.setFamilies(theme.ui_families())
        b.setFont(f)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


class Card(QFrame):
    def __init__(self, title: str | None = None, subtitle: str | None = None, icon: str | None = None,
                 parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(14, 12, 14, 14)
        self.body.setSpacing(10)
        self.header = None
        if title:
            self.header = QHBoxLayout()
            self.header.setSpacing(10)
            if icon:
                self.header.addWidget(glyph(icon, 16, "accent"), 0, Qt.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(1)
            col.addWidget(label(title, "H2"))
            if subtitle:
                col.addWidget(label(subtitle, "Faint", wrap=True))
            self.header.addLayout(col, 1)
            self.body.addLayout(self.header)

    def add(self, w, stretch: int = 0):
        if isinstance(w, QWidget):
            self.body.addWidget(w, stretch)
        else:
            self.body.addLayout(w, stretch)
        return w


class Toggle(QAbstractButton):
    """iOS / Fluent style switch."""

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(42, 24)
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def _animate(self, on: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def get_pos(self) -> float:
        return self._pos

    def set_pos(self, v: float) -> None:
        self._pos = v
        self.update()

    knob = Property(float, get_pos, set_pos)

    def sizeHint(self) -> QSize:
        return QSize(42, 24)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        off = QColor(CURRENT.get("surface2", "#1B2030"))
        on = QColor(CURRENT.get("accent", "#7C5CFF"))
        track = QColor(
            int(off.red() + (on.red() - off.red()) * self._pos),
            int(off.green() + (on.green() - off.green()) * self._pos),
            int(off.blue() + (on.blue() - off.blue()) * self._pos))
        p.setPen(QColor(CURRENT.get("border", "#242A3B")) if self._pos < 0.5 else Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0.5, 0.5, 41, 23), 11.5, 11.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("white"))
        x = 3 + self._pos * 18
        p.drawEllipse(QRectF(x, 3, 18, 18))


class ToggleRow(QWidget):
    toggled = Signal(bool)

    def __init__(self, title: str, subtitle: str = "", checked: bool = False):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label(title))
        if subtitle:
            col.addWidget(label(subtitle, "Faint", wrap=True))
        lay.addLayout(col, 1)
        self.toggle = Toggle(checked)
        self.toggle.toggled.connect(self.toggled)
        lay.addWidget(self.toggle, 0, Qt.AlignVCenter)

    def isChecked(self) -> bool:
        return self.toggle.isChecked()

    def setChecked(self, v: bool) -> None:
        self.toggle.setChecked(v)


class SliderRow(QWidget):
    """Label + live value + slider, with float scaling."""
    changed = Signal(float)

    def __init__(self, title: str, lo: float, hi: float, value: float, step: float = 1.0,
                 fmt: str = "{:.0f}", hint: str = ""):
        super().__init__()
        self.step, self.fmt = step, fmt
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        top = QHBoxLayout()
        t = label(title)
        if hint:
            t.setToolTip(hint)
        top.addWidget(t)
        top.addStretch(1)
        self.val = label("", "Pill")
        top.addWidget(self.val)
        lay.addLayout(top)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(int(round(lo / step)), int(round(hi / step)))
        self.slider.valueChanged.connect(self._on)
        lay.addWidget(self.slider)
        self.setValue(value)

    def _on(self, v: int) -> None:
        self.val.setText(self.fmt.format(v * self.step))
        self.changed.emit(v * self.step)

    def value(self) -> float:
        return self.slider.value() * self.step

    def setValue(self, v: float) -> None:
        self.slider.setValue(int(round(v / self.step)))
        self.val.setText(self.fmt.format(self.value()))


class Segmented(QWidget):
    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], value: str | None = None):
        super().__init__()
        wrap = QFrame(self)
        wrap.setObjectName("SegWrap")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(wrap)
        lay = QHBoxLayout(wrap)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.group = QButtonGroup(self)
        self.buttons: dict[str, QPushButton] = {}
        for key, text in options:
            b = QPushButton(text)
            b.setObjectName("Seg")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            bold = QFont(b.font())
            bold.setBold(True)
            b.setMinimumWidth(QFontMetrics(bold).horizontalAdvance(text) + 30)
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
        self.setValue(value or options[0][0])

    def value(self) -> str:
        for k, b in self.buttons.items():
            if b.isChecked():
                return k
        return next(iter(self.buttons))

    def setValue(self, key: str) -> None:
        if key in self.buttons:
            self.buttons[key].setChecked(True)


def spin(lo: int, hi: int, value: int, suffix: str = "") -> QSpinBox:
    s = QSpinBox()
    s.setRange(lo, hi)
    s.setValue(int(value))
    if suffix:
        s.setSuffix(suffix)
    s.setMinimumWidth(80)
    return s


class PointEdit(QWidget):
    """X / Y spin boxes plus a "pick on screen" button."""
    changed = Signal(int, int)
    picked = Signal(dict)

    def __init__(self, x: int = 0, y: int = 0):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.x = spin(-32000, 32000, x)
        self.y = spin(-32000, 32000, y)
        self.x.setPrefix("X  ")
        self.y.setPrefix("Y  ")
        for s in (self.x, self.y):
            s.valueChanged.connect(lambda _=0: self.changed.emit(self.x.value(), self.y.value()))
            lay.addWidget(s, 1)
        self.btn = button("Pick", None, "", "Hide InputBot and click anywhere on screen to capture a point")
        self.btn.clicked.connect(self._pick)
        lay.addWidget(self.btn)

    def _pick(self) -> None:
        from .picker import pick_point
        pick_point(self.window(), self._picked)

    def _picked(self, info: dict) -> None:
        self.setPoint(info["x"], info["y"])
        self.picked.emit(info)

    def point(self) -> tuple[int, int]:
        return self.x.value(), self.y.value()

    def setPoint(self, x: int, y: int) -> None:
        self.x.setValue(int(x))
        self.y.setValue(int(y))


class ColorEdit(QWidget):
    changed = Signal(str)

    def __init__(self, value: str = "#FFFFFF"):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.sw = QPushButton()
        self.sw.setObjectName("Swatch")
        self.sw.setCursor(Qt.PointingHandCursor)
        self.sw.clicked.connect(self._choose)
        self.lbl = label("", "Kbd")
        lay.addWidget(self.sw)
        lay.addWidget(self.lbl)
        lay.addStretch(1)
        self.setValue(value)

    def _choose(self) -> None:
        c = QColorDialog.getColor(QColor(self._v), self, "Pick color")
        if c.isValid():
            self.setValue(c.name().upper())

    def value(self) -> str:
        return self._v

    def setValue(self, v: str) -> None:
        self._v = v.upper()
        self.sw.setStyleSheet(f"background: {self._v}; border: 2px solid {CURRENT.get('border', '#333')};")
        self.lbl.setText(self._v)
        self.changed.emit(self._v)


class StatTile(QFrame):
    def __init__(self, title: str, icon: str, tint: str):
        super().__init__()
        self.setObjectName("Card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(10)
        badge = glyph(icon, 16, tint)
        badge.setFixedSize(34, 34)
        c = QColor(tint)
        badge.setStyleSheet(glyph_css(16) + f"color: {tint}; background: rgba({c.red()},{c.green()},{c.blue()},0.14);"
                            "border-radius: 12px;")
        lay.addWidget(badge)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.value = label("0", "StatValue")
        col.addWidget(self.value)
        col.addWidget(label(title, "Muted"))
        lay.addLayout(col, 1)

    def set(self, v) -> None:
        self.value.setText(f"{v:,}" if isinstance(v, int) else str(v))


class HotkeyEdit(QPushButton):
    """Click, then press a key combination to record it."""
    changed = Signal(str)

    def __init__(self, value: str = ""):
        super().__init__()
        self._v = value
        self._listening = False
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(self._listen)
        self._render()

    def _render(self) -> None:
        self.setText("Press keys…  (Esc clears)" if self._listening else (self._v.upper() or "— none —"))

    def _listen(self) -> None:
        self._listening = True
        self._render()
        self.grabKeyboard()

    def keyPressEvent(self, e):
        if not self._listening:
            return super().keyPressEvent(e)
        from ..core.osinput import backend as w
        vk = e.nativeVirtualKey()
        if vk in w.MODIFIER_VKS:
            return
        if vk == 0x1B:
            combo = ""
        else:
            mods = []
            m = e.modifiers()
            if m & Qt.ControlModifier:
                mods.append("ctrl")
            if m & Qt.AltModifier:
                mods.append("alt")
            if m & Qt.ShiftModifier:
                mods.append("shift")
            if m & Qt.MetaModifier:
                mods.append("win")
            combo = "+".join(mods + [w.vk_name(vk)])
        self.releaseKeyboard()
        self._listening = False
        self._v = combo
        self._render()
        self.changed.emit(combo)

    def focusOutEvent(self, e):
        if self._listening:
            self.releaseKeyboard()
            self._listening = False
            self._render()
        super().focusOutEvent(e)

    def value(self) -> str:
        return self._v

    def setValue(self, v: str) -> None:
        self._v = v
        self._render()


def hline() -> QFrame:
    f = QFrame()
    f.setFixedHeight(1)
    f.setStyleSheet(f"background: {CURRENT.get('border', '#242A3B')};")
    return f


def form_row(title: str, widget: QWidget, hint: str = "") -> QWidget:
    """Phone-style field: label (+ hint) stacked above a full-width control."""
    row = QWidget()
    lay = QVBoxLayout(row)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    head = QHBoxLayout()
    head.setSpacing(6)
    head.addWidget(label(title, "FieldLabel"))
    if hint:
        h = label(hint, "Faint")
        h.setWordWrap(True)
        head.addWidget(h, 1)
    else:
        head.addStretch(1)
    lay.addLayout(head)
    widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    lay.addWidget(widget)
    return row


class TabButton(QAbstractButton):
    """Bottom navigation tab: icon inside an indicator pill + small caption."""

    def __init__(self, icon: str, text: str):
        super().__init__()
        self.icon_char = icon
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(text)
        self.setFixedHeight(58)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_Hover)

    def sizeHint(self) -> QSize:
        return QSize(48, 58)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        accent = QColor(CURRENT.get("accent", "#7C5CFF"))
        muted = QColor(CURRENT.get("muted", "#8A90A6"))
        text = QColor(CURRENT.get("text", "#E8EAF2"))
        on = self.isChecked()
        w = self.width()
        pill = QRectF(w / 2 - 22, 6, 44, 26)
        if on or self.underMouse():
            c = QColor(accent if on else text)
            c.setAlpha(50 if on else 18)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(pill, 13, 13)
        f = QFont(theme.icon_font())
        f.setPixelSize(17)
        p.setFont(f)
        p.setPen(accent if on else muted)
        p.drawText(pill, Qt.AlignCenter, self.icon_char)
        f2 = QFont()
        f2.setFamilies(theme.TEXT_FONTS)
        f2.setPixelSize(10)
        f2.setBold(on)
        p.setFont(f2)
        p.setPen(text if on else muted)
        p.drawText(QRectF(0, 34, w, 18), Qt.AlignCenter, self.text())
