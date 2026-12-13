from __future__ import annotations

import ctypes

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMenu,
                               QPushButton,
                               QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget)

from ..app import AppContext
from ..core.osinput import backend as w
from . import theme, widgets
from .pages.clicker import ClickerPage
from .pages.dashboard import DashboardPage
from .pages.log import LogPage
from .pages.recorder import RecorderPage
from .pages.settings import SettingsPage
from .pages.tasks import TasksPage
from .pages.typer import TyperPage
from .widgets import button, glyph, label

NAV = [("Home", ""), ("Type", ""), ("Click", ""),
       ("Tasks", ""), ("Record", ""), ("Log", ""), ("Settings", "")]


PAGE_TITLES = ["Dashboard", "Human typer", "Clicker & scroller", "Tasks & schedules", "Macro recorder",
               "Activity", "Settings"]


def make_logo(size: int, a1: str, a2: str) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, size, size)
    g.setColorAt(0, QColor(a1))
    g.setColorAt(1, QColor(a2))
    p.setBrush(g)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.28, size * 0.28)
    s = size / 100
    path = QPainterPath(QPointF(32 * s, 22 * s))
    for x, y in ((32, 76), (45, 63), (54, 82), (63, 78), (54, 59), (72, 59)):
        path.lineTo(QPointF(x * s, y * s))
    path.closeSubpath()
    p.setBrush(QColor("white"))
    p.drawPath(path)
    p.setBrush(QColor(255, 255, 255, 150))
    for i, x in enumerate((64, 74, 84)):
        p.drawEllipse(QPointF(x * s, 28 * s), 4.2 * s, 4.2 * s)
    p.end()
    return pm


class MainWindow(QMainWindow):
    def __init__(self, app: AppContext):
        super().__init__()
        self.app = app
        self._quitting = False
        self._tray_hint_shown = False
        self.setWindowTitle("InputBot")
        self.resize(410, 820)
        self.setMinimumSize(360, 560)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # ---------------- top app bar
        top = QFrame()
        top.setObjectName("TopBar")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 10, 12, 10)
        tl.setSpacing(10)
        self.logo = QLabel()
        tl.addWidget(self.logo)
        bcol = QVBoxLayout()
        bcol.setSpacing(0)
        self.page_lbl = label("", "Brand")
        bcol.addWidget(self.page_lbl)
        bcol.addWidget(label("InputBot", "Faint"))
        tl.addLayout(bcol, 1)
        self.jobs_pill = label("Idle", "Pill")
        tl.addWidget(self.jobs_pill, 0, Qt.AlignVCenter)
        panic = QPushButton("")
        panic.setObjectName("IconDanger")
        panic.setCursor(Qt.PointingHandCursor)
        panic.setToolTip(f"Stop everything ({app.settings['hotkeys'].get('panic', '').upper()})")
        panic.clicked.connect(self.panic)
        self.panic_btn = panic
        tl.addWidget(panic)
        v.addWidget(top)

        # ---------------- pages
        self.stack = QStackedWidget()
        self.dashboard = DashboardPage(app, self.navigate)
        self.typer = TyperPage(app)
        self.clicker = ClickerPage(app)
        self.tasks = TasksPage(app)
        self.recorder = RecorderPage(app, lambda: int(self.winId()))
        self.recorder.on_saved = lambda t: self.tasks._reload_list(t["id"])
        self.log = LogPage(app)
        self.settings = SettingsPage(app, self.apply_theme, self.apply_flags)
        for p in (self.dashboard, self.typer, self.clicker, self.tasks, self.recorder, self.log, self.settings):
            self.stack.addWidget(p)
        v.addWidget(self.stack, 1)

        # ---------------- live cursor strip
        bar = QFrame()
        bar.setObjectName("StatusBar")
        bar.setFixedHeight(28)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(14, 0, 14, 0)
        bl.setSpacing(8)
        self.pos_lbl = label("", "Faint")
        bl.addWidget(self.pos_lbl)
        self.swatch = QLabel()
        self.swatch.setFixedSize(12, 12)
        bl.addWidget(self.swatch)
        self.color_lbl = label("", "Faint")
        bl.addWidget(self.color_lbl)
        self.win_lbl = label("", "Faint")
        self.win_lbl.setMinimumWidth(10)
        bl.addWidget(self.win_lbl, 1)
        v.addWidget(bar)

        # ---------------- bottom tab bar
        tabs = QFrame()
        tabs.setObjectName("TabBar")
        tb = QHBoxLayout(tabs)
        tb.setContentsMargins(4, 2, 4, 4)
        tb.setSpacing(0)
        self.nav = QButtonGroup(self)
        self.nav.setExclusive(True)
        for i, (text, icon) in enumerate(NAV):
            b = widgets.TabButton(icon, text)
            b.clicked.connect(lambda _=False, i=i: self.navigate(i))
            self.nav.addButton(b, i)
            tb.addWidget(b)
        v.addWidget(tabs)

        # ---------------- wiring
        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(self._status)
        self.status_timer.start(120)
        app.engine.jobs_changed.connect(self._jobs)
        app.hotkeys.triggered.connect(self.on_hotkey)
        app.hotkeys.failed.connect(lambda n, c: app.engine.log.emit("warn", f"Hotkey {c.upper()} ({n}) is taken by another app"))
        app.engine.log.connect(self._toast)

        self.tray = QSystemTrayIcon(self)
        menu = QMenu()
        for text, fn in (("Show InputBot", self.show_normal), ("Stop everything", self.panic), (None, None),
                         ("Quit", self.quit)):
            if text is None:
                menu.addSeparator()
                continue
            a = QAction(text, menu)
            a.triggered.connect(fn)
            menu.addAction(a)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self.show_normal() if r == QSystemTrayIcon.Trigger else None)
        self.tray.setToolTip("InputBot")

        self.apply_theme()
        self.apply_flags()
        self.navigate(0)
        self.tray.show()
        self._jobs()
        app.engine.log.emit("info", f"InputBot ready on {w.NAME}" + (
            "" if w.is_admin() or not w.SUPPORTS_ELEVATION
            else " · not elevated: input to admin windows will be blocked by Windows (UIPI)"))
        if w.session_warning():
            app.engine.log.emit("warn", w.session_warning())

    # ------------------------------------------------------------------ chrome
    def navigate(self, i: int):
        self.stack.setCurrentIndex(i)
        self.page_lbl.setText(PAGE_TITLES[i])
        self.nav.button(i).setChecked(True)
        if i == 0:
            self.dashboard.refresh_hotkeys()

    def apply_theme(self):
        s = self.app.settings
        t = theme.tokens(s["theme"], s["accent"])
        widgets.CURRENT.clear()
        widgets.CURRENT.update(t)
        QApplication.instance().setStyleSheet(theme.stylesheet(t))
        pm = make_logo(256, t["accent"], t["accent2"])
        icon = QIcon(pm)
        self.setWindowIcon(icon)
        QApplication.instance().setWindowIcon(icon)
        self.tray.setIcon(icon)
        self.logo.setPixmap(make_logo(76, t["accent"], t["accent2"]).scaled(
            32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self._titlebar(t)
        for wdg in self.findChildren(widgets.Toggle):
            wdg.update()

    def _titlebar(self, t: dict):
        try:
            hwnd = int(self.winId())
            dwm = ctypes.WinDLL("dwmapi")
            dark = ctypes.c_int(1 if t["theme"] == "dark" else 0)
            dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), 4)
            c = QColor(t["sidebar"])
            ref = ctypes.c_int(c.red() | (c.green() << 8) | (c.blue() << 16))
            dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(ref), 4)
        except (OSError, AttributeError):
            pass

    def apply_flags(self):
        on = bool(self.app.settings.get("always_on_top"))
        if bool(self.windowFlags() & Qt.WindowStaysOnTopHint) != on:
            self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
            self.show()

    def _status(self):
        x, y = w.get_cursor_pos()
        self.pos_lbl.setText(f"X {x}   Y {y}")
        c = w.pixel(x, y)
        if c:
            hexc = "#{:02X}{:02X}{:02X}".format(*c)
            self.swatch.setStyleSheet(f"background: {hexc}; border-radius: 4px; border: 1px solid "
                                      f"{widgets.CURRENT.get('border')};")
            self.color_lbl.setText(hexc)
        title = w.window_title(w.root_window(w.window_at(x, y)))
        self.win_lbl.setText(self.win_lbl.fontMetrics().elidedText(title, Qt.ElideRight, self.win_lbl.width()))

    def _jobs(self):
        n = len(self.app.engine.running())
        self.jobs_pill.setText(f"● {n} running" if n else "Idle")
        self.jobs_pill.setObjectName("PillOk" if n else "Pill")
        self.jobs_pill.setStyle(self.jobs_pill.style())
        self.tray.setToolTip(f"InputBot · {n} running" if n else "InputBot · idle")

    def _toast(self, level: str, msg: str):
        if level == "error" and not self.isVisible():
            self.tray.showMessage("InputBot", msg, QSystemTrayIcon.Warning, 4000)

    # ------------------------------------------------------------------ actions
    def panic(self):
        self.app.engine.stop_all("Emergency stop")
        self.typer.stop()
        if self.app.recorder.active:
            self.app.recorder.stop()

    def on_hotkey(self, name: str):
        if name == "panic":
            self.panic()
        elif name == "clicker":
            self.clicker.click.toggle()
        elif name == "typer":
            self.typer.toggle_hotkey()
        elif name == "recorder":
            self.recorder.toggle()
        elif name == "pick":
            x, y = w.get_cursor_pos()
            c = w.pixel(x, y)
            hexc = "#{:02X}{:02X}{:02X}".format(*c) if c else "?"
            title = w.window_title(w.root_window(w.window_at(x, y)))
            QApplication.clipboard().setText(f"{x}, {y}")
            self.app.engine.log.emit("ok", f"📍 ({x}, {y})  color {hexc}  window “{title}”  — copied X,Y")

    def show_normal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit(self):
        self._quitting = True
        self.close()

    def closeEvent(self, e):
        if not self._quitting and self.app.settings.get("tray") and QSystemTrayIcon.isSystemTrayAvailable():
            e.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray.showMessage("InputBot is still running",
                                      "Schedules and hotkeys stay active. Right-click the tray icon to quit.",
                                      QSystemTrayIcon.Information, 3500)
            return
        self.app.engine.stop_all("Shutting down")
        self.app.recorder.stop()
        self.app.hotkeys.stop()
        self.app.save_now()
        self.tray.hide()
        e.accept()
        QApplication.quit()
