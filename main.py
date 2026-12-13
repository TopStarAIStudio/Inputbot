"""InputBot - human-grade keyboard & mouse automation for Windows and Linux (X11)."""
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
    from inputbot.core.storage import DATA_DIR as folder
    folder.mkdir(parents=True, exist_ok=True)
    log = open(folder / "inputbot.log", "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log


def main() -> int:
    _attach_log()
    if sys.platform != "win32" and not sys.platform.startswith("linux"):
        print("InputBot runs on Windows and on Linux (X11).")
        return 1
    from inputbot.app import AppContext
    from inputbot.core.osinput import backend
    from inputbot.ui.main_window import MainWindow

    backend.enable_precise_timers()
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("InputBot.Desktop")
    except (OSError, AttributeError):
        pass
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("InputBot")
    app.setDesktopFileName("inputbot")  # matches inputbot.desktop on Linux (taskbar icon)
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)

    ctx = AppContext()
    win = MainWindow(ctx)
    win.show()
    ctx.apply_hotkeys()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
