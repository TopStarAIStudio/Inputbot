"""Shared application context: data, engine, scheduler, recorder, hotkeys."""
from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Signal

from .core import storage
from .core.engine import Engine
from .core.hotkeys import HotkeyManager
from .core.recorder import Recorder
from .core.scheduler import Scheduler, normalize_task


class AppContext(QObject):
    theme_changed = Signal()

    def __init__(self):
        super().__init__()
        self.data = storage.load()
        self.settings: dict = self.data["settings"]
        self.tasks: list[dict] = [normalize_task(t) for t in self.data["tasks"]]
        self.data["tasks"] = self.tasks
        self.engine = Engine(self.settings)
        self.scheduler = Scheduler(self.engine, self.tasks)
        self.recorder = Recorder()
        self.hotkeys = HotkeyManager()
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(400)
        self._save_timer.timeout.connect(self.save_now)
        self.scheduler.changed.connect(self.save)

    def page_state(self, name: str, defaults: dict) -> dict:
        st = self.data["pages"].setdefault(name, {})
        for k, v in defaults.items():
            st.setdefault(k, v)
        return st

    def save(self) -> None:
        self._save_timer.start()

    def save_now(self) -> None:
        try:
            storage.save(self.data)
        except OSError as e:
            self.engine.log.emit("error", f"Could not save settings: {e}")

    def apply_hotkeys(self) -> None:
        self.hotkeys.set_bindings(self.settings["hotkeys"])
