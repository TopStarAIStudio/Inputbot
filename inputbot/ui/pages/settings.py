from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QHBoxLayout, QPushButton, QWidget

from ...core import storage
from ...core.osinput import backend as w
from .. import theme
from ..widgets import Card, HotkeyEdit, Segmented, SliderRow, ToggleRow, button, form_row, label
from .base import Page

HOTKEYS = [("panic", "Emergency stop", "Stops every running job instantly"),
           ("clicker", "Auto clicker", "Start / stop the auto clicker"),
           ("typer", "Human typer", "Types the typer text into the active window now"),
           ("recorder", "Macro recorder", "Start / stop recording"),
           ("pick", "Capture point", "Logs cursor position, color & window, copies X,Y")]


class SettingsPage(Page):
    def __init__(self, app, on_theme, on_window_flags):
        super().__init__(app, "Settings", "Appearance, hotkeys, safety and system integration.")
        s = app.settings
        self.on_theme = on_theme

        look = Card("Appearance", None, "")
        self.theme_seg = Segmented([("dark", "Dark"), ("light", "Light")], s["theme"])
        self.theme_seg.changed.connect(lambda v: self._set("theme", v, True))
        look.add(form_row("Theme", self.theme_seg))
        sw = QWidget()
        sl = QHBoxLayout(sw)
        sl.setContentsMargins(0, 0, 0, 0)
        for name, (a1, a2) in theme.ACCENTS.items():
            b = QPushButton()
            b.setObjectName("Swatch")
            b.setToolTip(name.capitalize())
            b.setStyleSheet(f"background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {a1}, stop:1 {a2});"
                            "border: 2px solid rgba(255,255,255,0.15);")
            b.clicked.connect(lambda _=False, n=name: self._set("accent", n, True))
            sl.addWidget(b)
        sl.addStretch(1)
        look.add(form_row("Accent", sw))
        look.body.addStretch(1)

        hk = Card("Global hotkeys", "Click a field and press the new combination. Esc clears it.", "")
        self.hk_fields = {}
        for key, title, hint in HOTKEYS:
            f = HotkeyEdit(s["hotkeys"].get(key, ""))
            f.changed.connect(lambda v, k=key: self._hotkey(k, v))
            self.hk_fields[key] = f
            hk.add(form_row(title, f, hint))
        self.hk_status = label("", "Faint", wrap=True)
        hk.add(self.hk_status)
        app.hotkeys.failed.connect(lambda n, c: self.hk_status.setText(
            f"⚠ Could not register {c.upper()} for “{n}” — another app already uses it."))

        self.flow(look, hk, min_width=420)

        beh = Card("Input behaviour", None, "")
        self.human = ToggleRow("Human-like mouse movement", "Bezier curves, easing, micro-jitter and overshoot",
                               s["human_mouse"])
        self.human.toggled.connect(lambda v: self._set("human_mouse", v))
        beh.add(self.human)
        self.speed = SliderRow("Mouse movement speed", 0.3, 3.0, s["mouse_speed"], 0.1, "{:.1f}×")
        self.speed.changed.connect(lambda v: self._set("mouse_speed", round(v, 2)))
        beh.add(self.speed)
        self.auto_ed = ToggleRow("Auto code editor mode",
                                 "When typing into VS Code, Cursor, Visual Studio, JetBrains IDEs, Sublime, "
                                 "Notepad++ and similar editors, always check and fix auto-inserted brackets, "
                                 "quotes, indentation and swallowed line breaks", s["auto_editor_mode"])
        self.auto_ed.toggled.connect(lambda v: self._set("auto_editor_mode", v))
        beh.add(self.auto_ed)
        self.fail = ToggleRow("Corner failsafe", "Move the cursor into the top-left corner to abort all jobs",
                              s["failsafe"])
        self.fail.toggled.connect(lambda v: self._set("failsafe", v))
        beh.add(self.fail)
        beh.body.addStretch(1)

        sysc = Card("System", None, "")
        self.top = ToggleRow("Always on top", "Keep InputBot above other windows", s["always_on_top"])
        self.top.toggled.connect(lambda v: (self._set("always_on_top", v), on_window_flags()))
        sysc.add(self.top)
        self.tray = ToggleRow("Close to tray", "Keep schedules running in the background when closed", s["tray"])
        self.tray.toggled.connect(lambda v: self._set("tray", v))
        sysc.add(self.tray)
        adm = QHBoxLayout()
        if not w.SUPPORTS_ELEVATION:
            adm.addWidget(label(w.NAME, "Pill"))
        elif w.is_admin():
            adm.addWidget(label("Running as administrator", "PillOk"))
        else:
            adm.addWidget(label("Standard user", "PillWarn"))
            b = button("Restart as admin", None, "",
                       "Needed to send input to elevated windows (Task Manager, installers, admin apps)")
            b.clicked.connect(self._elevate)
            adm.addWidget(b)
        adm.addStretch(1)
        sysc.add(adm)
        folder = button("Open data folder", "Ghost", "")
        folder.clicked.connect(lambda: (storage.DATA_DIR.mkdir(parents=True, exist_ok=True),
                                        QDesktopServices.openUrl(QUrl.fromLocalFile(str(storage.DATA_DIR)))))
        sysc.add(folder)

        self.flow(beh, sysc, min_width=420)

        about = Card("How delivery modes work", None, "")
        about.add(label(
            "<b>Physical (SendInput)</b> — events enter Windows' input stream exactly where a real mouse or "
            "keyboard driver would put them: apps, browsers and hooks see ordinary trusted input "
            "(<code>event.isTrusted</code> is true in browsers). The only trace is the OS-level "
            "<i>injected</i> flag visible to low-level hooks and anti-cheat drivers.<br><br>"
            "<b>Stealth flash</b> — one atomic SendInput batch: move → click → move back. Windows processes "
            "it before the next frame, so your pointer appears never to move.<br><br>"
            "<b>Background (PostMessage)</b> — writes mouse / key / char messages straight into a window's "
            "queue. The cursor and focus are untouched and the window can be behind others, but apps that "
            "read raw input (games, some Chromium/Electron surfaces) may ignore it.<br><br>"
            "Input indistinguishable from hardware at every level requires a hardware HID device "
            "(e.g. a microcontroller acting as a USB keyboard/mouse) or a signed kernel filter driver.",
            "Muted", wrap=True))
        self.root.addWidget(about)
        self.root.addStretch(1)

    def _set(self, k, v, retheme=False):
        self.app.settings[k] = v
        self.app.save()
        if retheme:
            self.on_theme()

    def _hotkey(self, key, combo):
        self.app.settings["hotkeys"][key] = combo
        self.hk_status.setText("")
        self.app.save()
        self.app.apply_hotkeys()

    def _elevate(self):
        self.app.save_now()
        if w.relaunch_as_admin():
            QApplication.quit()
