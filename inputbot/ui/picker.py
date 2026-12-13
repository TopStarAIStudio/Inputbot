"""Full-screen freeze-frame point picker with a magnifier loupe."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

from ..core.osinput import backend as w
from . import theme
from . import widgets

_active: "_PickSession | None" = None


class _Overlay(QWidget):
    def __init__(self, session: "_PickSession", screen, shot):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.session = session
        self.shot = shot
        self.img = shot.toImage()
        self.dpr = shot.devicePixelRatio() or 1.0
        self.setGeometry(screen.geometry())
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.setFocusPolicy(Qt.StrongFocus)

    def mouseMoveEvent(self, _):
        for o in self.session.overlays:
            o.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.session.finish(self._color_at(e.position().toPoint()))
        else:
            self.session.cancel()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.session.cancel()
        elif e.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            dx = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(e.key(), 0)
            dy = {Qt.Key_Up: -1, Qt.Key_Down: 1}.get(e.key(), 0)
            x, y = w.get_cursor_pos()
            w.set_cursor_pos(x + dx, y + dy)
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.session.finish(self._color_at(self.mapFromGlobal(QCursor.pos())))

    def _color_at(self, local: QPoint) -> QColor:
        px, py = int(local.x() * self.dpr), int(local.y() * self.dpr)
        if 0 <= px < self.img.width() and 0 <= py < self.img.height():
            return self.img.pixelColor(px, py)
        return QColor("black")

    def paintEvent(self, _):
        p = QPainter(self)
        p.drawPixmap(self.rect(), self.shot)
        p.fillRect(self.rect(), QColor(0, 0, 0, 70))
        local = self.mapFromGlobal(QCursor.pos())
        if not self.rect().contains(local):
            self._hint(p)
            return
        accent = QColor(widgets.CURRENT.get("accent", "#7C5CFF"))
        # crosshair
        p.setPen(QPen(accent, 1, Qt.DashLine))
        p.drawLine(0, local.y(), self.width(), local.y())
        p.drawLine(local.x(), 0, local.x(), self.height())
        # loupe
        zoom, n = 9, 15
        size = zoom * n
        lx = local.x() + 24 if local.x() + 24 + size + 10 < self.width() else local.x() - 24 - size
        ly = local.y() + 24 if local.y() + 24 + size + 70 < self.height() else local.y() - 24 - size - 60
        cx, cy = int(local.x() * self.dpr), int(local.y() * self.dpr)
        src = QRect(cx - n // 2, cy - n // 2, n, n)
        p.setRenderHint(QPainter.Antialiasing, False)
        p.drawImage(QRect(lx, ly, size, size), self.img, src)
        p.setPen(QPen(QColor("white"), 1))
        p.setBrush(Qt.NoBrush)
        mid = n // 2
        p.drawRect(lx + mid * zoom, ly + mid * zoom, zoom, zoom)
        p.setPen(QPen(accent, 2))
        p.drawRect(lx, ly, size, size)
        # info panel
        color = self._color_at(local)
        x, y = w.get_cursor_pos()
        p.setRenderHint(QPainter.Antialiasing, True)
        panel = QRect(lx, ly + size + 6, size, 54)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 18, 27, 235))
        p.drawRoundedRect(panel, 8, 8)
        p.setBrush(color)
        p.drawRoundedRect(QRect(panel.x() + 8, panel.y() + 8, 18, 18), 4, 4)
        f = QFont()
        f.setFamilies(theme.MONO_FONTS)
        f.setStyleHint(QFont.Monospace)
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QColor("white"))
        p.drawText(panel.x() + 32, panel.y() + 21, color.name().upper())
        p.drawText(panel.x() + 8, panel.y() + 44, f"X {x}  Y {y}")
        self._hint(p)

    def _hint(self, p: QPainter) -> None:
        text = "Click to pick  ·  Arrows nudge 1px  ·  Enter confirms  ·  Esc cancels"
        f = QFont()
        f.setFamilies(theme.TEXT_FONTS)
        f.setPixelSize(13)
        p.setFont(f)
        fm = p.fontMetrics()
        r = QRect(0, 0, fm.horizontalAdvance(text) + 32, 34)
        r.moveCenter(QPoint(self.width() // 2, 36))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 18, 27, 225))
        p.drawRoundedRect(r, 17, 17)
        p.setPen(QColor("white"))
        p.drawText(r, Qt.AlignCenter, text)


class _PickSession:
    def __init__(self, owner: QWidget, cb: Callable[[dict], None]):
        self.cb = cb
        self.overlays: list[_Overlay] = []
        self.saved = []
        for top in QApplication.topLevelWidgets():
            if top.isVisible() and not isinstance(top, _Overlay) and top.isWindow():
                maxed = top.isMaximized()
                if maxed:
                    top.showNormal()
                self.saved.append((top, top.pos(), maxed))
                top.move(-32000, -32000)
        QTimer.singleShot(220, self._show)

    def _show(self):
        for screen in QGuiApplication.screens():
            shot = screen.grabWindow(0)
            o = _Overlay(self, screen, shot)
            self.overlays.append(o)
            o.show()
        for o in self.overlays:
            if o.geometry().contains(QCursor.pos()):
                o.activateWindow()
                o.setFocus()
                break

    def _close(self):
        global _active
        for o in self.overlays:
            o.close()
            o.deleteLater()
        self.overlays.clear()
        _active = None

    def _restore(self):
        for top, pos, maxed in self.saved:
            top.move(pos)
            if maxed:
                top.showMaximized()
            top.raise_()
            top.activateWindow()

    def finish(self, color: QColor):
        x, y = w.get_cursor_pos()
        self._close()

        def done():
            hwnd = w.window_at(x, y)
            root = w.root_window(hwnd)
            info = {"x": x, "y": y, "color": color.name().upper(), "hwnd": hwnd,
                    "title": w.window_title(root), "class": w.window_class(hwnd) if hwnd else ""}
            self._restore()
            self.cb(info)

        QTimer.singleShot(60, done)

    def cancel(self):
        self._close()
        self._restore()


def pick_point(owner: QWidget, cb: Callable[[dict], None]) -> None:
    global _active
    if _active is None:
        _active = _PickSession(owner, cb)
