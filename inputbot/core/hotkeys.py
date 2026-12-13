"""System-wide hotkeys on a dedicated thread.

Windows: RegisterHotKey + a message loop. Linux (X11): XGrabKey on the root window.
"""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal

from .osinput import IS_WINDOWS, backend as w

MOD_NOREPEAT = 0x4000


class HotkeyManager(QObject):
    triggered = Signal(str)
    failed = Signal(str, str)  # name, combo

    def __init__(self):
        super().__init__()
        self._thread: threading.Thread | None = None
        self._tid = 0
        self._loop = None  # Linux HotkeyLoop

    def set_bindings(self, mapping: dict[str, str]) -> None:
        self.stop()
        ready = threading.Event()
        target = self._run_windows if IS_WINDOWS else self._run_x11
        self._thread = threading.Thread(target=target, args=(dict(mapping), ready), daemon=True,
                                        name="hotkeys")
        self._thread.start()
        ready.wait(1.0)

    def _run_x11(self, mapping: dict[str, str], ready: threading.Event) -> None:
        self._loop = w.HotkeyLoop(mapping, self.triggered.emit, self.failed.emit)
        self._loop.run(ready)

    def _run_windows(self, mapping: dict[str, str], ready: threading.Event) -> None:
        import ctypes
        self._tid = w.kernel32.GetCurrentThreadId()
        ids: dict[int, str] = {}
        for i, (name, combo) in enumerate(mapping.items(), start=1):
            if not combo:
                continue
            try:
                mods, vk = w.parse_hotkey(combo)
            except ValueError:
                self.failed.emit(name, combo)
                continue
            if w.user32.RegisterHotKey(None, i, mods | MOD_NOREPEAT, vk):
                ids[i] = name
            else:
                self.failed.emit(name, combo)
        ready.set()
        msg = w.MSG()
        while w.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == w.WM_HOTKEY and msg.wParam in ids:
                self.triggered.emit(ids[msg.wParam])
        for i in ids:
            w.user32.UnregisterHotKey(None, i)

    def stop(self) -> None:
        if self._thread and self._thread.is_alive():
            if IS_WINDOWS:
                w.user32.PostThreadMessageW(self._tid, w.WM_QUIT, 0, 0)
            elif self._loop:
                self._loop.stop()
            self._thread.join(1.0)
        self._thread = None
        self._loop = None
