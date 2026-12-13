"""Build InputBot into a standalone app with PyInstaller (Windows or Linux).

Windows:
    python build.py            -> dist/InputBot/InputBot.exe   (folder, fast start)
    python build.py --onefile  -> dist/InputBot.exe            (single file, slower start)
Linux:
    python build.py            -> dist/InputBot/InputBot       (folder)
    python build.py --onefile  -> dist/InputBot                (single file)
    plus dist/InputBot.png and dist/inputbot.desktop (see packaging/linux/install.sh)
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
DIST = ROOT / "dist"
WINDOWS = sys.platform == "win32"
ICON = BUILD / ("InputBot.ico" if WINDOWS else "InputBot.png")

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
    """Render the in-app logo (default accent): .ico on Windows, 256 px .png on Linux."""
    from PySide6.QtGui import QGuiApplication
    sys.path.insert(0, str(ROOT))
    if not WINDOWS and not os.environ.get("DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # headless build machines
    app = QGuiApplication.instance() or QGuiApplication([])
    from inputbot.ui import theme
    from inputbot.ui.main_window import make_logo
    from inputbot.core.storage import DEFAULT_SETTINGS
    t = theme.tokens(DEFAULT_SETTINGS["theme"], DEFAULT_SETTINGS["accent"])
    BUILD.mkdir(exist_ok=True)
    if not make_logo(256, t["accent"], t["accent2"]).save(str(ICON), "ICO" if WINDOWS else "PNG"):
        raise SystemExit("could not write icon")
    del app


def main() -> None:
    onefile = "--onefile" in sys.argv
    make_icon()
    args = [
        sys.executable, "-m", "PyInstaller", str(ROOT / "main.py"),
        "--name", "InputBot", "--windowed", "--noconfirm", "--clean",
        "--onefile" if onefile else "--onedir",
        "--add-data", f"{ROOT / 'inputbot' / 'ui' / 'assets'}{os.pathsep}inputbot/ui/assets",
        "--distpath", str(DIST), "--workpath", str(BUILD / "work"), "--specpath", str(BUILD),
    ]
    if WINDOWS:
        args += ["--icon", str(ICON)]
    else:
        args += ["--collect-submodules", "Xlib"]  # python-xlib loads its extensions dynamically
        # Qt's xcb plugin needs libxcb-cursor, which Ubuntu 20.04 doesn't package: ship it.
        cursor = shutil.which("ldconfig") and subprocess.run(
            ["ldconfig", "-p"], capture_output=True, text=True).stdout
        for line in (cursor or "").splitlines():
            if "libxcb-cursor.so.0 " in line and "x86-64" in line:
                args += ["--add-binary", f"{line.split('=>')[-1].strip()}{os.pathsep}."]
                break
    for m in EXCLUDES:
        args += ["--exclude-module", m]
    subprocess.check_call(args, cwd=ROOT)

    if WINDOWS:
        out = DIST / ("InputBot.exe" if onefile else "InputBot/InputBot.exe")
    else:
        out = DIST / ("InputBot" if onefile else "InputBot/InputBot")
        shutil.copy2(ICON, DIST / "InputBot.png")
        shutil.copy2(ROOT / "packaging" / "linux" / "inputbot.desktop", DIST / "inputbot.desktop")
        shutil.copy2(ROOT / "packaging" / "linux" / "install.sh", DIST / "install.sh")
    print(f"\nBuilt: {out}")


if __name__ == "__main__":
    main()
