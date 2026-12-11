"""InputBot - human-grade keyboard & mouse automation for Windows."""
import ctypes
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication


def _attach_log() -> None:
    """A windowed (frozen) build has no console: send output and Python errors to a log file.
    (faulthandler is deliberately not used: on Windows it also reports harmless, handled
    COM exceptions as "fatal".)"""
    if sys.stderr is not None and sys.stdout is not None:
        return
    import os
    from pathlib import Path
    folder = Path(os.environ.get("APPDATA", Path.home())) / "InputBot"
    folder.mkdir(parents=True, exist_ok=True)
    log = open(folder / "inputbot.log", "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log


def main() -> int:
    _attach_log()
    if sys.platform != "win32":
        print("InputBot uses the Win32 input APIs and only runs on Windows.")
        return 1
    from inputbot.app import AppContext
    from inputbot.core import win32
    from inputbot.ui.main_window import MainWindow

    win32.enable_precise_timers()
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("InputBot.Desktop")
    except (OSError, AttributeError):
        pass
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("InputBot")
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)

    ctx = AppContext()
    win = MainWindow(ctx)
    win.show()
    ctx.apply_hotkeys()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
