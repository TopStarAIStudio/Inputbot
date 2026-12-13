"""One Qt application object shared by all tests.

The first test to need Qt decides the type for the whole process, so always create a full
QApplication when a display is available: the X11 tests build real widgets, and Qt aborts if a
bare QCoreApplication already exists.
"""
import os
import sys


def app():
    from PySide6.QtCore import QCoreApplication
    existing = QCoreApplication.instance()
    if existing is not None:
        return existing
    if sys.platform == "win32" or os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        from PySide6.QtWidgets import QApplication
        return QApplication([])
    return QCoreApplication([])
