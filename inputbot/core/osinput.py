"""Picks the input backend for the running OS.

    from .osinput import backend as w

`backend` is inputbot.core.win32 on Windows and inputbot.core.linux elsewhere. Both expose the
same functions (move_to, key, char_to_key, window_at, get_clipboard_text, ...).
"""
from __future__ import annotations

import sys

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    from . import win32 as backend
else:
    from . import linux as backend

__all__ = ["backend", "IS_WINDOWS"]
