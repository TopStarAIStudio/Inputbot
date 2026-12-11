"""JSON persistence in %APPDATA%\\InputBot."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .human import TypingProfile

DATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / "InputBot"
DATA_FILE = DATA_DIR / "data.json"

DEFAULT_SETTINGS = {
    "theme": "dark",
    "accent": "violet",
    "hotkeys": {"panic": "f8", "clicker": "f6", "typer": "f7", "recorder": "f9", "pick": "ctrl+alt+p"},
    "failsafe": True,
    "human_mouse": True,
    "auto_editor_mode": True,
    "mouse_speed": 1.0,
    "always_on_top": False,
    "tray": True,
    "typing_profile": TypingProfile().to_dict(),
}


def _merge(defaults: dict, data: dict) -> dict:
    out = dict(defaults)
    for k, v in (data or {}).items():
        if isinstance(v, dict) and isinstance(defaults.get(k), dict):
            out[k] = _merge(defaults[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    data: dict = {}
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    return {
        "settings": _merge(DEFAULT_SETTINGS, data.get("settings", {})),
        "tasks": data.get("tasks", []),
        "pages": data.get("pages", {}),
    }


def save(data: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = DATA_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(DATA_FILE)
