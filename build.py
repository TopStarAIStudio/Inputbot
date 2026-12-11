"""Build InputBot into a standalone Windows app with PyInstaller.

    python build.py            -> dist/InputBot/InputBot.exe   (folder, fast start)
    python build.py --onefile  -> dist/InputBot.exe            (single file, slower start)
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
ICON = BUILD / "InputBot.ico"

# Qt modules the app never imports; excluding them keeps the bundle small.
EXCLUDES = [
    "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebChannel",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.Qt3DCore", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtBluetooth",
    "PySide6.QtPositioning", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtSensors",
    "PySide6.QtSerialPort", "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtSpatialAudio",
    "PySide6.QtTextToSpeech", "PySide6.QtHttpServer", "PySide6.QtWebSockets",
    "tkinter",
    # Note: do not exclude stdlib packages such as email/http/unittest. PyInstaller's
    # runtime hooks import them, and the frozen app dies before main() without them.
]


def make_icon() -> None:
    """Render the in-app logo (default accent) to a multi-size .ico."""
    from PySide6.QtGui import QGuiApplication
    sys.path.insert(0, str(ROOT))
    app = QGuiApplication.instance() or QGuiApplication([])
    from inputbot.ui import theme
    from inputbot.ui.main_window import make_logo
    from inputbot.core.storage import DEFAULT_SETTINGS
    t = theme.tokens(DEFAULT_SETTINGS["theme"], DEFAULT_SETTINGS["accent"])
    BUILD.mkdir(exist_ok=True)
    # Qt writes a single-image ico; 256 px is scaled down by Windows for small sizes.
    if not make_logo(256, t["accent"], t["accent2"]).save(str(ICON), "ICO"):
        raise SystemExit("could not write icon")
    del app


def main() -> None:
    onefile = "--onefile" in sys.argv
    make_icon()
    args = [
        sys.executable, "-m", "PyInstaller", str(ROOT / "main.py"),
        "--name", "InputBot", "--windowed", "--noconfirm", "--clean",
        "--onefile" if onefile else "--onedir",
        "--icon", str(ICON),
        "--add-data", f"{ROOT / 'inputbot' / 'ui' / 'assets'};inputbot/ui/assets",
        "--distpath", str(ROOT / "dist"), "--workpath", str(BUILD / "work"), "--specpath", str(BUILD),
    ]
    for m in EXCLUDES:
        args += ["--exclude-module", m]
    subprocess.check_call(args, cwd=ROOT)
    out = ROOT / "dist" / ("InputBot.exe" if onefile else "InputBot/InputBot.exe")
    print(f"\nBuilt: {out}")


if __name__ == "__main__":
    main()
