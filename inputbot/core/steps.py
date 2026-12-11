"""Automation step catalogue.  Each step is a plain JSON-friendly dict."""
from __future__ import annotations

import copy

MODES = [("physical", "Physical (SendInput)"), ("flash", "Stealth flash - cursor returns"),
         ("background", "Background (PostMessage)")]
MODES_NO_FLASH = [MODES[0], MODES[2]]
BUTTONS = [("left", "Left"), ("right", "Right"), ("middle", "Middle"), ("x1", "Back (X1)"), ("x2", "Forward (X2)")]
FAIL = [("continue", "Continue"), ("stop", "Stop task")]

# field: (key, kind, label, default, extra)
#   kinds: point, int, float, choice, text, multiline, bool, color, keys
SCHEMAS: dict[str, dict] = {
    "click": {
        "label": "Mouse click", "glyph": "", "fields": [
            ("point", "point", "Target point", (500, 500), None),
            ("use_cursor", "bool", "Click wherever the cursor is", False, None),
            ("button", "choice", "Button", "left", BUTTONS),
            ("clicks", "int", "Clicks (2 = double click)", 1, (1, 10)),
            ("mode", "choice", "Delivery", "physical", MODES),
            ("offset", "int", "Random offset radius (px)", 3, (0, 200)),
            ("human", "bool", "Human-like mouse movement", True, None),
        ]},
    "drag": {
        "label": "Drag & drop", "glyph": "", "fields": [
            ("point", "point", "From", (400, 400), None),
            ("point2", "point", "To", (700, 400), None),
            ("button", "choice", "Button", "left", BUTTONS[:3]),
        ]},
    "scroll": {
        "label": "Scroll", "glyph": "", "fields": [
            ("point", "point", "Target point", (500, 500), None),
            ("use_cursor", "bool", "Scroll wherever the cursor is", False, None),
            ("direction", "choice", "Direction", "down",
             [("down", "Down"), ("up", "Up"), ("left", "Left"), ("right", "Right")]),
            ("amount", "int", "Notches", 3, (1, 200)),
            ("smooth", "bool", "Smooth, human-paced scrolling", True, None),
            ("mode", "choice", "Delivery", "physical", MODES_NO_FLASH),
        ]},
    "type": {
        "label": "Type text", "glyph": "", "fields": [
            ("text", "multiline", "Text  ({a|b} spintax, {date}, {time}, {rand:1-9})", "Hello world", None),
            ("wpm", "int", "Speed (WPM, 0 = profile default)", 0, (0, 250)),
            ("typos", "float", "Typo rate % (-1 = profile default)", -1.0, (-1, 30)),
            ("editor", "bool", "Code editor mode (check & fix auto-inserted brackets/indent)", False, None),
            ("mode", "choice", "Delivery", "physical", MODES_NO_FLASH),
            ("point", "point", "Background target control", (500, 500), None),
        ]},
    "key": {
        "label": "Key / shortcut", "glyph": "", "fields": [
            ("keys", "keys", "Keys (e.g. ctrl+s, enter, alt+tab)", "enter", None),
            ("repeat", "int", "Repeat", 1, (1, 1000)),
            ("interval", "int", "Interval between repeats (ms)", 120, (0, 600000)),
            ("hold", "int", "Hold duration (ms)", 60, (0, 10000)),
            ("mode", "choice", "Delivery", "physical", MODES_NO_FLASH),
            ("point", "point", "Background target control", (500, 500), None),
        ]},
    "move": {
        "label": "Move mouse", "glyph": "", "fields": [
            ("point", "point", "Target point", (600, 400), None),
            ("human", "bool", "Human-like movement", True, None),
        ]},
    "wait": {
        "label": "Wait", "glyph": "", "fields": [
            ("min", "int", "Minimum (ms)", 500, (0, 86_400_000)),
            ("max", "int", "Maximum (ms)", 1200, (0, 86_400_000)),
        ]},
    "wait_pixel": {
        "label": "Wait for pixel color", "glyph": "", "fields": [
            ("point", "point", "Pixel", (500, 500), None),
            ("color", "color", "Color", "#FFFFFF", None),
            ("tolerance", "int", "Tolerance (0-255)", 12, (0, 255)),
            ("until", "choice", "Wait until pixel", "match", [("match", "matches"), ("differs", "differs")]),
            ("timeout", "float", "Timeout (s)", 30.0, (0.1, 86400)),
            ("on_fail", "choice", "On timeout", "stop", FAIL),
        ]},
    "focus": {
        "label": "Focus window", "glyph": "", "fields": [
            ("title", "text", "Window title contains", "Notepad", None),
            ("timeout", "float", "Wait up to (s)", 5.0, (0, 3600)),
            ("on_fail", "choice", "If not found", "stop", FAIL),
        ]},
}


def new_step(kind: str) -> dict:
    s = {"type": kind}
    for key, fkind, _label, default, _extra in SCHEMAS[kind]["fields"]:
        if fkind == "point":
            s[key] = list(default)
        else:
            s[key] = copy.deepcopy(default)
    return s


def normalize(step: dict) -> dict:
    base = new_step(step.get("type", "wait"))
    base.update(step)
    return base


def _pt(p) -> str:
    return f"({p[0]}, {p[1]})"


def summary(s: dict) -> str:
    t = s.get("type")
    mode = {"physical": "", "flash": " · stealth", "background": " · background"}.get(s.get("mode", ""), "")
    if t == "click":
        where = "at cursor" if s.get("use_cursor") else _pt(s["point"])
        n = {1: "", 2: " double"}.get(s["clicks"], f" ×{s['clicks']}")
        return f"{s['button'].capitalize()}{n} click {where}{mode}"
    if t == "drag":
        return f"Drag {_pt(s['point'])} → {_pt(s['point2'])}"
    if t == "scroll":
        where = "at cursor" if s.get("use_cursor") else _pt(s["point"])
        return f"Scroll {s['direction']} {s['amount']} notches {where}{mode}"
    if t == "type":
        txt = s["text"].replace("\n", "⏎")
        return f"Type “{txt[:40]}{'…' if len(txt) > 40 else ''}”{mode}"
    if t == "key":
        rep = f" ×{s['repeat']}" if s["repeat"] > 1 else ""
        return f"Press {s['keys']}{rep}{mode}"
    if t == "move":
        return f"Move to {_pt(s['point'])}"
    if t == "wait":
        return f"Wait {s['min']}–{s['max']} ms" if s["max"] > s["min"] else f"Wait {s['min']} ms"
    if t == "wait_pixel":
        return f"Wait until {_pt(s['point'])} {s['until']} {s['color']}"
    if t == "focus":
        return f"Focus window “{s['title']}”"
    return t or "?"
