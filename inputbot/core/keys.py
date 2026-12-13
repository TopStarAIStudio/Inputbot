"""Platform-neutral key names, combo parsing and small helpers.

Keys are identified by Windows virtual-key codes on every platform: it is a compact, well known
numbering. Each backend (win32.py, linux.py) translates them to its native key codes.
"""
from __future__ import annotations

import math

VK: dict[str, int] = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "return": 0x0D, "shift": 0x10,
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "pause": 0x13, "capslock": 0x14,
    "esc": 0x1B, "escape": 0x1B, "space": 0x20, "pageup": 0x21, "pgup": 0x21,
    "pagedown": 0x22, "pgdn": 0x22, "end": 0x23, "home": 0x24, "left": 0x25,
    "up": 0x26, "right": 0x27, "down": 0x28, "printscreen": 0x2C, "insert": 0x2D,
    "ins": 0x2D, "delete": 0x2E, "del": 0x2E, "win": 0x5B, "apps": 0x5D, "menu": 0x5D,
    "multiply": 0x6A, "add": 0x6B, "subtract": 0x6D, "decimal": 0x6E, "divide": 0x6F,
    "numlock": 0x90, "scrolllock": 0x91, "lshift": 0xA0, "rshift": 0xA1,
    "lctrl": 0xA2, "rctrl": 0xA3, "lalt": 0xA4, "ralt": 0xA5,
    "volumemute": 0xAD, "volumedown": 0xAE, "volumeup": 0xAF, "medianext": 0xB0,
    "mediaprev": 0xB1, "mediastop": 0xB2, "mediaplay": 0xB3,
    ";": 0xBA, "=": 0xBB, "plus": 0xBB, ",": 0xBC, "-": 0xBD, "minus": 0xBD, ".": 0xBE,
    "/": 0xBF, "`": 0xC0, "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE,
}
VK.update({chr(c): c for c in range(0x41, 0x5B)})
VK.update({chr(c).lower(): c for c in range(0x41, 0x5B)})
VK.update({str(d): 0x30 + d for d in range(10)})
VK.update({f"f{n}": 0x6F + n for n in range(1, 25)})
VK.update({f"num{d}": 0x60 + d for d in range(10)})

_PREFERRED = {0x0D: "enter", 0x11: "ctrl", 0x12: "alt", 0x1B: "esc", 0x21: "pageup",
              0x22: "pagedown", 0x2D: "insert", 0x2E: "delete", 0x5D: "apps", 0xBB: "=",
              0xBD: "-"}
VK_NAME: dict[int, str] = {}
for _n, _v in VK.items():
    if len(_n) == 1 and _n.isupper():
        continue
    VK_NAME.setdefault(_v, _n)
VK_NAME.update(_PREFERRED)
MODIFIER_VKS = {0x10, 0x11, 0x12, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5}


def parse_combo(combo: str) -> list[int]:
    keys = []
    for part in combo.replace(" ", "").lower().split("+"):
        if not part:
            continue
        if part not in VK:
            raise ValueError(f"Unknown key '{part}'")
        keys.append(VK[part])
    if not keys:
        raise ValueError("Empty key combination")
    return keys


def parse_hotkey(combo: str) -> tuple[int, int]:
    mods, vk = 0, None
    for v in parse_combo(combo):
        if v in (0x12, 0xA4, 0xA5):
            mods |= 0x1
        elif v in (0x11, 0xA2, 0xA3):
            mods |= 0x2
        elif v in (0x10, 0xA0, 0xA1):
            mods |= 0x4
        elif v in (0x5B, 0x5C):
            mods |= 0x8
        else:
            vk = v
    if vk is None:
        raise ValueError("Hotkey needs a non-modifier key")
    return mods, vk


def vk_name(vk: int) -> str:
    return VK_NAME.get(vk, f"vk{vk:02x}")


def distance(a: tuple[int, int], b: tuple[int, int]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])
