"""Macro recorder plus event -> step conversion.

Windows: low-level mouse/keyboard hooks. Linux (X11): the RECORD extension.
"""
from __future__ import annotations

import ctypes
import math
import threading
import time

from PySide6.QtCore import QObject, Signal

from .osinput import IS_WINDOWS, backend as w
from .steps import new_step

WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
_MOUSE_MSGS = {0x201: ("mdown", "left"), 0x202: ("mup", "left"), 0x204: ("mdown", "right"),
               0x205: ("mup", "right"), 0x207: ("mdown", "middle"), 0x208: ("mup", "middle"),
               0x20B: ("mdown", "x"), 0x20C: ("mup", "x")}
_SHIFT, _CTRL, _ALT, _WIN = {0x10, 0xA0, 0xA1}, {0x11, 0xA2, 0xA3}, {0x12, 0xA4, 0xA5}, {0x5B, 0x5C}


class Recorder(QObject):
    recorded = Signal(dict)
    state_changed = Signal(bool)

    def __init__(self):
        super().__init__()
        self.events: list[dict] = []
        self._thread: threading.Thread | None = None
        self._tid = 0
        self.opts = {"mouse": True, "wheel": True, "keyboard": True}
        self.ignore_hwnd = 0
        self._mods: set[int] = set()
        self._hkl = None
        self._session = None  # Linux RecordSession

    @property
    def active(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self, opts: dict | None = None, ignore_hwnd: int = 0) -> None:
        if self.active:
            return
        self.opts.update(opts or {})
        self.ignore_hwnd = ignore_hwnd
        self.events = []
        self._mods = set()
        self._hkl = w.foreground_layout()
        ready = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(ready,), daemon=True, name="recorder")
        self._thread.start()
        ready.wait(1.0)
        self.state_changed.emit(True)

    def stop(self) -> None:
        if self.active:
            if IS_WINDOWS:
                w.user32.PostThreadMessageW(self._tid, w.WM_QUIT, 0, 0)
            elif self._session:
                self._session.stop()
            self._thread.join(1.0)
        self._thread = None
        self._session = None
        self.state_changed.emit(False)

    # ------------------------------------------------------------------ X11 (Linux)
    def _run(self, ready: threading.Event) -> None:
        if IS_WINDOWS:
            self._run_windows(ready)
        else:
            self._session = w.RecordSession(self._on_x11)
            self._session.run(ready)

    def _on_x11(self, ev: dict) -> None:
        if w.recently_injected():
            return  # our own playback, not the user
        k = ev["k"]
        if k in ("mdown", "mup"):
            if self.opts.get("mouse") and not self._own_window(ev["x"], ev["y"]):
                self._push(ev)
        elif k == "wheel":
            if self.opts.get("wheel") and not self._own_window(ev["x"], ev["y"]):
                self._push(ev)
        elif self.opts.get("keyboard"):
            vk, up = ev["vk"], k == "kup"
            if vk in w.MODIFIER_VKS:
                (self._mods.discard if up else self._mods.add)(vk)
            ch = ev.get("ch")
            if up or self._mods & (_CTRL | _ALT | _WIN) or (ch and not ch.isprintable() and ch != "\n"):
                ch = None
            self._push({"k": k, "vk": vk, "ch": ch, "mods": self._mod_names()})

    # ------------------------------------------------------------------ Windows hook thread
    def _run_windows(self, ready: threading.Event) -> None:
        self._tid = w.kernel32.GetCurrentThreadId()
        mproc = w.HOOKPROC(self._on_mouse)
        kproc = w.HOOKPROC(self._on_key)
        hmod = w.kernel32.GetModuleHandleW(None)
        mh = w.user32.SetWindowsHookExW(WH_MOUSE_LL, mproc, hmod, 0)
        kh = w.user32.SetWindowsHookExW(WH_KEYBOARD_LL, kproc, hmod, 0)
        ready.set()
        msg = w.MSG()
        while w.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        if mh:
            w.user32.UnhookWindowsHookEx(mh)
        if kh:
            w.user32.UnhookWindowsHookEx(kh)

    def _push(self, ev: dict) -> None:
        ev["t"] = time.perf_counter()
        self.events.append(ev)
        self.recorded.emit(ev)

    def _own_window(self, x: int, y: int) -> bool:
        return bool(self.ignore_hwnd) and w.root_window(w.window_at(x, y)) == self.ignore_hwnd

    def _on_mouse(self, code, wparam, lparam):
        try:
            if code == 0:
                info = ctypes.cast(lparam, ctypes.POINTER(w.MSLLHOOKSTRUCT)).contents
                injected = (info.flags & 1) or info.dwExtraInfo == w.EXTRA_TAG
                x, y = info.pt.x, info.pt.y
                if not injected and not self._own_window(x, y):
                    if wparam in _MOUSE_MSGS and self.opts.get("mouse"):
                        kind, btn = _MOUSE_MSGS[wparam]
                        if btn == "x":
                            btn = "x1" if (info.mouseData >> 16) == 1 else "x2"
                        self._push({"k": kind, "b": btn, "x": x, "y": y})
                    elif wparam in (w.WM_MOUSEWHEEL, w.WM_MOUSEHWHEEL) and self.opts.get("wheel"):
                        d = ctypes.c_short(info.mouseData >> 16).value
                        self._push({"k": "wheel", "x": x, "y": y, "d": d, "h": wparam == w.WM_MOUSEHWHEEL})
        except Exception:
            pass
        return w.user32.CallNextHookEx(None, code, wparam, lparam)

    def _on_key(self, code, wparam, lparam):
        try:
            if code == 0 and self.opts.get("keyboard"):
                info = ctypes.cast(lparam, ctypes.POINTER(w.KBDLLHOOKSTRUCT)).contents
                injected = (info.flags & 0x10) or info.dwExtraInfo == w.EXTRA_TAG
                if not injected:
                    vk = info.vkCode
                    up = wparam in (0x101, 0x105)
                    if vk in w.MODIFIER_VKS:
                        (self._mods.discard if up else self._mods.add)(vk)
                    ch = None if up else self._to_char(vk, info.scanCode)
                    self._push({"k": "kup" if up else "kdown", "vk": vk, "ch": ch,
                                "mods": self._mod_names()})
        except Exception:
            pass
        return w.user32.CallNextHookEx(None, code, wparam, lparam)

    def _mod_names(self) -> list[str]:
        out = []
        if self._mods & _CTRL:
            out.append("ctrl")
        if self._mods & _ALT:
            out.append("alt")
        if self._mods & _SHIFT:
            out.append("shift")
        if self._mods & _WIN:
            out.append("win")
        return out

    def _to_char(self, vk: int, scan: int) -> str | None:
        if self._mods & (_CTRL | _ALT | _WIN):
            return None
        if vk == 0x0D:
            return "\n"
        state = (ctypes.c_ubyte * 256)()
        if self._mods & _SHIFT:
            state[0x10] = 0x80
        if w.caps_lock_on():
            state[0x14] = 0x01
        buf = ctypes.create_unicode_buffer(8)
        n = w.user32.ToUnicodeEx(vk, scan, state, buf, 8, 0x4, self._hkl)
        if n == 1 and buf.value and buf.value.isprintable():
            return buf.value
        return None


# ---------------------------------------------------------------------------- conversion
def describe(ev: dict) -> str:
    k = ev["k"]
    if k in ("mdown", "mup"):
        return f"{ev['b']} {'down' if k == 'mdown' else 'up'} @ ({ev['x']}, {ev['y']})"
    if k == "wheel":
        return f"wheel {'h' if ev['h'] else 'v'} {ev['d']:+d} @ ({ev['x']}, {ev['y']})"
    name = w.vk_name(ev["vk"])
    ch = ev.get("ch")
    tag = f"  “{ch}”" if ch and ch != "\n" else ""
    return f"key {name} {'down' if k == 'kdown' else 'up'}{tag}"


def events_to_steps(events: list[dict], keep_timing: bool = True, speed: float = 1.0,
                    min_wait_ms: int = 60) -> list[dict]:
    steps: list[dict] = []
    if not events:
        return steps
    last_t = events[0]["t"]
    text, text_t0, text_t1 = "", 0.0, 0.0
    downs: dict[str, dict] = {}
    last_click: dict | None = None  # {"step", "t"}

    def add_wait(t: float) -> None:
        gap = (t - last_t) * 1000 / max(speed, 0.01)
        if keep_timing and gap >= min_wait_ms:
            s = new_step("wait")
            s["min"] = int(gap * 0.9)
            s["max"] = int(gap * 1.1)
            steps.append(s)

    def flush_text() -> None:
        nonlocal text
        if text:
            s = new_step("type")
            s["text"] = text
            dur = max(text_t1 - text_t0, 0.05)
            s["wpm"] = int(max(15, min(200, len(text) / dur * 12))) if len(text) > 3 else 0
            steps.append(s)
            text = ""

    for ev in events:
        k, t = ev["k"], ev["t"]
        if k == "kdown":
            vk, ch = ev["vk"], ev.get("ch")
            if vk in w.MODIFIER_VKS:
                continue
            if ch:
                if not text:
                    add_wait(t)
                    text_t0 = t
                text += ch
                text_t1 = t
                last_t = t
                continue
            if vk == 0x08 and text:
                text = text[:-1]
                last_t = t
                continue
            flush_text()
            add_wait(t)
            s = new_step("key")
            s["keys"] = "+".join([*ev.get("mods", []), w.vk_name(vk)])
            steps.append(s)
            last_t = t
        elif k == "kup":
            continue
        elif k == "mdown":
            flush_text()
            downs[ev["b"]] = ev
        elif k == "mup":
            d = downs.pop(ev["b"], None)
            if d is None:
                continue
            if math.hypot(ev["x"] - d["x"], ev["y"] - d["y"]) > 6:
                add_wait(d["t"])
                s = new_step("drag")
                s["point"], s["point2"], s["button"] = [d["x"], d["y"]], [ev["x"], ev["y"]], ev["b"]
                steps.append(s)
                last_click = None
            elif (last_click and last_click["step"]["button"] == ev["b"] and d["t"] - last_click["t"] < 0.45
                  and math.hypot(last_click["step"]["point"][0] - d["x"], last_click["step"]["point"][1] - d["y"]) < 6
                  and steps and steps[-1] is last_click["step"]):
                last_click["step"]["clicks"] += 1
                last_click["t"] = ev["t"]
            else:
                add_wait(d["t"])
                s = new_step("click")
                s["point"], s["button"], s["offset"] = [d["x"], d["y"]], ev["b"], 0
                steps.append(s)
                last_click = {"step": s, "t": ev["t"]}
            last_t = ev["t"]
        elif k == "wheel":
            flush_text()
            direction = ("right" if ev["d"] > 0 else "left") if ev["h"] else ("up" if ev["d"] > 0 else "down")
            notches = max(1, round(abs(ev["d"]) / 120))
            prev = steps[-1] if steps else None
            if (prev and prev["type"] == "scroll" and prev["direction"] == direction
                    and math.hypot(prev["point"][0] - ev["x"], prev["point"][1] - ev["y"]) < 40
                    and t - last_t < 0.6):
                prev["amount"] += notches
            else:
                add_wait(t)
                s = new_step("scroll")
                s["point"], s["direction"], s["amount"] = [ev["x"], ev["y"]], direction, notches
                steps.append(s)
            last_t = t
    flush_text()
    return steps
