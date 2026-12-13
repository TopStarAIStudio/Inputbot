"""X11 backend (Ubuntu and other Linux desktops) with the same functions as win32.py.

* Input is injected with the XTEST extension, which is what X itself uses for synthetic input,
  so applications receive ordinary key and button events.
* Characters with no key on the current layout are typed by briefly mapping a spare keycode to
  the character's keysym (the technique xdotool uses).
* Windows are found through EWMH properties (_NET_CLIENT_LIST, _NET_ACTIVE_WINDOW, ...).
* Global hotkeys use XGrabKey, and the macro recorder uses the RECORD extension.
* The clipboard goes through Qt's QClipboard on the GUI thread.

Wayland: XTEST only reaches X11/XWayland windows. On a Wayland session (Ubuntu's default) choose
"Ubuntu on Xorg" on the login screen for full support; `session_warning()` says so in the log.

Requires `python-xlib` (pip install python-xlib).
"""
from __future__ import annotations

import os
import threading
import time
from typing import Callable

from .keys import (MODIFIER_VKS, VK, VK_NAME, distance, parse_combo,  # noqa: F401  (re-exported)
                   parse_hotkey, vk_name)

try:
    from Xlib import X, XK, display as xdisplay, error as xerror
    from Xlib.ext import record, xtest
    from Xlib.protocol import event as xevent, rq
except ImportError:  # pragma: no cover - reported when input is first used
    X = None

NAME = "Linux (X11)"
SUPPORTS_BACKGROUND = False  # no equivalent of PostMessage that toolkits accept
SUPPORTS_ELEVATION = False
CLIPBOARD_SENTINEL = True    # no clipboard sequence number: write a marker before each copy
EXTRA_TAG = 0
WHEEL_DELTA = 120
RAW_KEYCODE = 0x10000        # "virtual keys" >= this are raw X keycodes (from char_to_key)

BUTTONS = {"left": 1, "middle": 2, "right": 3, "x1": 8, "x2": 9}

_lock = threading.RLock()
_disp = None
_last_inject = 0.0
_spare_keycode: int | None = None


# ----------------------------------------------------------------------------- connection
def _d():
    """Shared display connection for the UI thread and input jobs (guarded by _lock)."""
    global _disp
    if _disp is None:
        if X is None:
            raise OSError("python-xlib is not installed: run  pip install python-xlib")
        try:
            _disp = xdisplay.Display()
        except Exception as e:  # no $DISPLAY, refused, ...
            raise OSError(f"Cannot connect to the X display ({e}). InputBot needs an X11 session "
                          "(on Ubuntu: 'Ubuntu on Xorg' on the login screen).") from e
        if not _disp.has_extension("XTEST"):
            raise OSError("The X server has no XTEST extension, so input can't be injected")
    return _disp


def _root():
    return _d().screen().root


def _atom(name: str) -> int:
    return _d().intern_atom(name)


def _injected() -> None:
    global _last_inject
    _last_inject = time.monotonic()


def recently_injected(within: float = 0.15) -> bool:
    """XTEST events look like real ones to RECORD, so the recorder skips events that arrive
    right after we injected something."""
    return time.monotonic() - _last_inject < within


def session_warning() -> str | None:
    if os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland" or (
            os.environ.get("WAYLAND_DISPLAY") and not os.environ.get("DISPLAY")):
        return ("Wayland session: input only reaches X11/XWayland apps. For full support log in "
                "with 'Ubuntu on Xorg' (gear icon on the login screen).")
    return None


# ----------------------------------------------------------------------------- system
def enable_precise_timers() -> None:
    pass  # Linux timers are already fine-grained


def is_admin() -> bool:
    return hasattr(os, "geteuid") and os.geteuid() == 0


def relaunch_as_admin() -> bool:
    return False  # not needed: X11 has no UIPI-style isolation between users' own windows


# ----------------------------------------------------------------------------- screen
def virtual_screen() -> tuple[int, int, int, int]:
    with _lock:
        s = _d().screen()
        return 0, 0, s.width_in_pixels, s.height_in_pixels


def get_cursor_pos() -> tuple[int, int]:
    with _lock:
        p = _root().query_pointer()
        return p.root_x, p.root_y


def set_cursor_pos(x: int, y: int) -> None:
    with _lock:
        _root().warp_pointer(int(x), int(y))
        _d().sync()


def cursor_available() -> bool:
    try:
        get_cursor_pos()
        return True
    except Exception:
        return False


def in_failsafe_corner(margin: int = 2) -> bool:
    try:
        x, y = get_cursor_pos()
    except Exception:
        return False
    return x <= margin and y <= margin


def pixel(x: int, y: int) -> tuple[int, int, int] | None:
    try:
        with _lock:
            img = _root().get_image(int(x), int(y), 1, 1, X.ZPixmap, 0xFFFFFFFF)
        b, g, r = img.data[0], img.data[1], img.data[2]
        return r, g, b
    except Exception:
        return None


# ----------------------------------------------------------------------------- mouse
def move_to(x: int, y: int, exact: bool = True) -> None:
    with _lock:
        xtest.fake_input(_d(), X.MotionNotify, x=int(x), y=int(y))
        _d().sync()
        _injected()


def mouse_button(button: str, up: bool) -> None:
    with _lock:
        xtest.fake_input(_d(), X.ButtonRelease if up else X.ButtonPress, BUTTONS[button])
        _d().sync()
        _injected()


def wheel(delta: int, horizontal: bool = False) -> None:
    """delta follows Windows: +120 = one notch up (or right when horizontal)."""
    if horizontal:
        btn = 7 if delta > 0 else 6
    else:
        btn = 4 if delta > 0 else 5
    with _lock:
        for _ in range(max(1, round(abs(delta) / WHEEL_DELTA))):
            xtest.fake_input(_d(), X.ButtonPress, btn)
            xtest.fake_input(_d(), X.ButtonRelease, btn)
        _d().sync()
        _injected()


def flash_click(x: int, y: int, button: str = "left", clicks: int = 1) -> None:
    """Move -> click -> move back, sent together so the pointer barely appears to move."""
    with _lock:
        d = _d()
        ox, oy = get_cursor_pos()
        xtest.fake_input(d, X.MotionNotify, x=int(x), y=int(y))
        for _ in range(max(1, clicks)):
            xtest.fake_input(d, X.ButtonPress, BUTTONS[button])
            xtest.fake_input(d, X.ButtonRelease, BUTTONS[button])
        xtest.fake_input(d, X.MotionNotify, x=ox, y=oy)
        d.sync()
        _injected()


# ----------------------------------------------------------------------------- keyboard
_VK_KEYSYM_NAMES = {
    0x08: "BackSpace", 0x09: "Tab", 0x0D: "Return", 0x10: "Shift_L", 0x11: "Control_L", 0x12: "Alt_L",
    0x13: "Pause", 0x14: "Caps_Lock", 0x1B: "Escape", 0x20: "space", 0x21: "Prior", 0x22: "Next",
    0x23: "End", 0x24: "Home", 0x25: "Left", 0x26: "Up", 0x27: "Right", 0x28: "Down", 0x2C: "Print",
    0x2D: "Insert", 0x2E: "Delete", 0x5B: "Super_L", 0x5C: "Super_R", 0x5D: "Menu",
    0x6A: "KP_Multiply", 0x6B: "KP_Add", 0x6D: "KP_Subtract", 0x6E: "KP_Decimal", 0x6F: "KP_Divide",
    0x90: "Num_Lock", 0x91: "Scroll_Lock", 0xA0: "Shift_L", 0xA1: "Shift_R", 0xA2: "Control_L",
    0xA3: "Control_R", 0xA4: "Alt_L", 0xA5: "Alt_R", 0xBA: "semicolon", 0xBB: "equal", 0xBC: "comma",
    0xBD: "minus", 0xBE: "period", 0xBF: "slash", 0xC0: "grave", 0xDB: "bracketleft",
    0xDC: "backslash", 0xDD: "bracketright", 0xDE: "apostrophe",
}
_VK_KEYSYM_XF86 = {0xAD: 0x1008FF12, 0xAE: 0x1008FF11, 0xAF: 0x1008FF13, 0xB0: 0x1008FF17,
                   0xB1: 0x1008FF16, 0xB2: 0x1008FF15, 0xB3: 0x1008FF14}
_vk_to_keysym: dict[int, int] = {}
_keysym_to_vk: dict[int, int] = {}


def _tables() -> None:
    if _vk_to_keysym or X is None:
        return
    for vk, name in _VK_KEYSYM_NAMES.items():
        ks = XK.string_to_keysym(name)
        if ks:
            _vk_to_keysym[vk] = ks
    _vk_to_keysym.update(_VK_KEYSYM_XF86)
    for c in range(0x41, 0x5B):
        _vk_to_keysym[c] = ord(chr(c).lower())
    for dgt in range(10):
        _vk_to_keysym[0x30 + dgt] = ord(str(dgt))
        _vk_to_keysym[0x60 + dgt] = XK.string_to_keysym(f"KP_{dgt}")
    for n in range(1, 25):
        _vk_to_keysym[0x6F + n] = XK.string_to_keysym(f"F{n}")
    for vk, ks in _vk_to_keysym.items():
        # Generic modifiers (0x10/0x11/0x12) and left ones share keysyms: keep the generic VK.
        _keysym_to_vk.setdefault(ks, vk)
    for c in range(0x41, 0x5B):
        _keysym_to_vk[ord(chr(c))] = c  # upper-case keysyms too


def _keycode_for_vk(vk: int) -> int:
    if vk >= RAW_KEYCODE:
        return vk - RAW_KEYCODE
    _tables()
    ks = _vk_to_keysym.get(vk)
    kc = _d().keysym_to_keycode(ks) if ks else 0
    if not kc:
        raise OSError(f"No key for '{vk_name(vk)}' on this keyboard layout")
    return kc


def key(vk: int, up: bool) -> None:
    with _lock:
        kc = _keycode_for_vk(vk)
        xtest.fake_input(_d(), X.KeyRelease if up else X.KeyPress, kc)
        _d().sync()
        _injected()


def _char_keysym(ch: str) -> int:
    o = ord(ch)
    if 0x20 <= o <= 0x7E or 0xA0 <= o <= 0xFF:
        return o
    return 0x01000000 + o


def foreground_layout():
    return None


def caps_lock_on() -> bool:
    try:
        with _lock:
            return bool(_d().get_keyboard_control().led_mask & 1)
    except Exception:
        return False


def char_to_key(ch: str, hkl=None) -> tuple[int, bool] | None:
    """(pseudo virtual key, needs_shift) for a character on the current layout, or None when it
    has to be typed as a raw Unicode character."""
    if ch == "\n":
        return 0x0D, False
    if ch == "\t":
        return 0x09, False
    if len(ch) != 1:
        return None
    with _lock:
        found = sorted(_d().keysym_to_keycodes(_char_keysym(ch)), key=lambda kc_idx: kc_idx[1])
    for kc, index in found:
        if index in (0, 1):
            shift = index == 1
            if ch.isalpha() and caps_lock_on():
                shift = not shift
            return RAW_KEYCODE + kc, shift
    return None


def _spare() -> int:
    """A keycode with no keysyms, borrowed to type characters missing from the layout."""
    global _spare_keycode
    if _spare_keycode is None:
        d = _d()
        lo, hi = d.display.info.min_keycode, d.display.info.max_keycode
        mapping = d.get_keyboard_mapping(lo, hi - lo + 1)
        for i in range(len(mapping) - 1, -1, -1):
            if not any(mapping[i]):
                _spare_keycode = lo + i
                break
        else:
            _spare_keycode = hi
    return _spare_keycode


def unicode_char(ch: str, up: bool) -> None:
    with _lock:
        d = _d()
        kc = _spare()
        if not up:
            ks = _char_keysym(ch)
            d.change_keyboard_mapping(kc, [(ks, ks)])
            d.sync()
            time.sleep(0.01)  # let clients pick up the MappingNotify
        xtest.fake_input(d, X.KeyRelease if up else X.KeyPress, kc)
        d.sync()
        _injected()


def keycode_info(keycode: int, shift: bool, caps: bool) -> tuple[int | None, str | None]:
    """(virtual key, typed character) for a keycode seen by the recorder."""
    _tables()
    with _lock:
        d = _d()
        base = d.keycode_to_keysym(keycode, 0)
        typed = d.keycode_to_keysym(keycode, 1 if shift else 0) or base
    vk = _keysym_to_vk.get(base)
    if base == XK.string_to_keysym("Return"):
        return vk, "\n"
    ch = None
    if 0x20 <= typed <= 0x7E or 0xA0 <= typed <= 0xFF:
        ch = chr(typed)
    elif typed >= 0x01000100:
        ch = chr(typed - 0x01000000)
    if ch and ch.isalpha() and caps:
        ch = ch.swapcase()
    return vk, ch


# ----------------------------------------------------------------------------- windows
def _win(wid: int):
    return _d().create_resource_object("window", int(wid))


def _prop(wid_or_win, name: str):
    try:
        w = wid_or_win if hasattr(wid_or_win, "get_full_property") else _win(wid_or_win)
        p = w.get_full_property(_atom(name), X.AnyPropertyType)
        return p.value if p else None
    except Exception:
        return None


def list_windows() -> list[tuple[int, str]]:
    with _lock:
        ids = _prop(_root(), "_NET_CLIENT_LIST") or []
        return [(int(i), window_title(int(i))) for i in ids if window_title(int(i))]


def window_title(hwnd: int) -> str:
    if not hwnd:
        return ""
    with _lock:
        v = _prop(hwnd, "_NET_WM_NAME")
        if v:
            return v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v)
        try:
            return _win(hwnd).get_wm_name() or ""
        except Exception:
            return ""


def window_class(hwnd: int) -> str:
    try:
        with _lock:
            c = _win(hwnd).get_wm_class()
        return c[1] if c else ""
    except Exception:
        return ""


def window_at(x: int, y: int) -> int:
    """Top-most visible client window containing the screen point."""
    with _lock:
        root = _root()
        ids = _prop(root, "_NET_CLIENT_LIST_STACKING") or _prop(root, "_NET_CLIENT_LIST") or []
        hidden = _atom("_NET_WM_STATE_HIDDEN")
        for wid in reversed(list(ids)):
            try:
                w = _win(wid)
                if w.get_attributes().map_state != X.IsViewable:
                    continue
                if hidden in (_prop(w, "_NET_WM_STATE") or []):
                    continue
                g = w.get_geometry()
                pos = w.translate_coords(root, 0, 0)
                ox, oy = -pos.x, -pos.y
                if ox <= x < ox + g.width and oy <= y < oy + g.height:
                    return int(wid)
            except Exception:
                continue
    return 0


def root_window(hwnd: int) -> int:
    return hwnd  # window_at already returns top-level client windows


def foreground_window() -> int:
    with _lock:
        v = _prop(_root(), "_NET_ACTIVE_WINDOW")
    return int(v[0]) if v else 0


def find_window(title_part: str) -> int:
    needle = title_part.lower().strip()
    for wid, title in list_windows():
        if needle in title.lower():
            return wid
    return 0


def focus_window(hwnd: int) -> bool:
    if not hwnd:
        return False
    with _lock:
        d, root = _d(), _root()
        ev = xevent.ClientMessage(window=_win(hwnd), client_type=_atom("_NET_ACTIVE_WINDOW"),
                                  data=(32, [2, X.CurrentTime, 0, 0, 0]))
        root.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        d.sync()
    for _ in range(25):
        if foreground_window() == hwnd:
            return True
        time.sleep(0.02)
    return foreground_window() == hwnd


# ----------------------------------------------------------------------------- background mode
def _no_background(*_a, **_k):
    raise OSError("Background delivery uses Windows messages and isn't available on Linux. "
                  "Use 'Active window' (physical) delivery instead.")


post_click = post_wheel = post_char = post_key = _no_background


# ----------------------------------------------------------------------------- code editors
CODE_EDITORS = {
    "code": "VS Code", "code-insiders": "VS Code Insiders", "codium": "VSCodium", "cursor": "Cursor",
    "windsurf": "Windsurf", "zed": "Zed", "zed-editor": "Zed", "sublime_text": "Sublime Text",
    "kate": "Kate", "geany": "Geany", "spyder": "Spyder", "thonny": "Thonny", "studio": "Android Studio",
}
_JETBRAINS = {"idea": "IntelliJ IDEA", "pycharm": "PyCharm", "webstorm": "WebStorm", "phpstorm": "PhpStorm",
              "clion": "CLion", "goland": "GoLand", "rider": "Rider", "rubymine": "RubyMine",
              "datagrip": "DataGrip", "rustrover": "RustRover", "studio": "Android Studio"}


def window_process_name(hwnd: int) -> str:
    with _lock:
        pid = _prop(hwnd, "_NET_WM_PID")
    if not pid:
        return ""
    pid = int(pid[0])
    try:
        return os.path.basename(os.readlink(f"/proc/{pid}/exe")).lower()
    except OSError:
        try:
            with open(f"/proc/{pid}/comm", encoding="utf-8") as f:
                return f.read().strip().lower()
        except OSError:
            return ""


def foreground_code_editor() -> str | None:
    try:
        hwnd = foreground_window()
        if not hwnd:
            return None
        found = CODE_EDITORS.get(window_process_name(hwnd))
        if found:
            return found
        cls = window_class(hwnd).lower()
        if cls.startswith("jetbrains-"):
            return _JETBRAINS.get(cls[len("jetbrains-"):], "JetBrains IDE")
        return CODE_EDITORS.get(cls)
    except Exception:
        return None


# ----------------------------------------------------------------------------- clipboard (via Qt)
_clip = None


def _clipboard():
    global _clip
    if _clip is None:
        from PySide6.QtCore import QObject, QThread, Qt, Signal
        from PySide6.QtWidgets import QApplication

        class _Clip(QObject):
            request = Signal(object)

            def __init__(self):
                super().__init__()
                self.seq = 0
                self.moveToThread(QApplication.instance().thread())
                self.request.connect(self._run, Qt.BlockingQueuedConnection)
                QApplication.clipboard().dataChanged.connect(self._changed)

            def _changed(self):
                self.seq += 1

            def _run(self, job):
                cb = QApplication.clipboard()
                if job["op"] == "get":
                    job["result"] = cb.text() if cb.mimeData() and cb.mimeData().hasText() else None
                else:
                    cb.setText(job["text"]) if job["text"] is not None else cb.clear()
                    job["result"] = True

            def call(self, job):
                if QThread.currentThread() is self.thread():
                    self._run(job)
                else:
                    self.request.emit(job)
                return job.get("result")

        _clip = _Clip()
    return _clip


def clipboard_seq() -> int:
    return _clipboard().seq


def get_clipboard_text() -> str | None:
    return _clipboard().call({"op": "get"})


def set_clipboard_text(text: str | None, private: bool = True) -> bool:
    return bool(_clipboard().call({"op": "set", "text": text}))


# ----------------------------------------------------------------------------- global hotkeys

def _hotkey_masks(win_mods: int) -> int:
    m = 0
    if win_mods & 0x1:
        m |= X.Mod1Mask      # Alt
    if win_mods & 0x2:
        m |= X.ControlMask
    if win_mods & 0x4:
        m |= X.ShiftMask
    if win_mods & 0x8:
        m |= X.Mod4Mask      # Super
    return m


class HotkeyLoop:
    """XGrabKey on the root window, on its own connection and thread."""

    def __init__(self, mapping: dict[str, str], on_trigger: Callable[[str], None],
                 on_fail: Callable[[str, str], None]):
        self.mapping, self.on_trigger, self.on_fail = mapping, on_trigger, on_fail
        self._stop = threading.Event()

    def run(self, ready: threading.Event) -> None:
        try:
            d = xdisplay.Display()
        except Exception:
            for name, combo in self.mapping.items():
                if combo:
                    self.on_fail(name, combo)
            ready.set()
            return
        root = d.screen().root
        relevant = X.ShiftMask | X.ControlMask | X.Mod1Mask | X.Mod4Mask
        grabs: dict[tuple[int, int], str] = {}
        for name, combo in self.mapping.items():
            if not combo:
                continue
            try:
                mods, vk = parse_hotkey(combo)
                _tables()
                ks = _vk_to_keysym.get(vk)
                kc = d.keysym_to_keycode(ks) if ks else 0
                if not kc:
                    raise ValueError(combo)
                mask = _hotkey_masks(mods)
                catch = xerror.CatchError(xerror.BadAccess)
                for extra in (0, X.LockMask, X.Mod2Mask, X.LockMask | X.Mod2Mask):  # Caps/NumLock
                    root.grab_key(kc, mask | extra, True, X.GrabModeAsync, X.GrabModeAsync, onerror=catch)
                d.sync()
                if catch.get_error():
                    raise ValueError(combo)
                grabs[(kc, mask)] = name
            except ValueError:
                self.on_fail(name, combo)
        ready.set()
        try:
            while not self._stop.is_set():
                if not d.pending_events():
                    time.sleep(0.03)
                    continue
                ev = d.next_event()
                if ev.type == X.KeyRelease and d.pending_events():
                    nxt = d.next_event()  # auto-repeat sends Release+Press with the same time
                    if nxt.type == X.KeyPress and nxt.detail == ev.detail and nxt.time == ev.time:
                        continue
                    ev = nxt
                if ev.type == X.KeyPress:
                    name = grabs.get((ev.detail, ev.state & relevant))
                    if name:
                        self.on_trigger(name)
        finally:
            for (kc, mask) in grabs:
                for extra in (0, X.LockMask, X.Mod2Mask, X.LockMask | X.Mod2Mask):
                    root.ungrab_key(kc, mask | extra)
            d.close()

    def stop(self) -> None:
        self._stop.set()


# ----------------------------------------------------------------------------- recorder
class RecordSession:
    """Captures real input through the RECORD extension.

    Calls on_event with dicts:
      {"k": "mdown"/"mup", "b": button, "x", "y"}
      {"k": "wheel", "x", "y", "d": +-120, "h": bool}
      {"k": "kdown"/"kup", "vk": vk, "ch": char-or-None, "shift": bool}
    """

    _MOUSE = {1: "left", 2: "middle", 3: "right", 8: "x1", 9: "x2"}

    def __init__(self, on_event: Callable[[dict], None]):
        self.on_event = on_event
        self._ctx = None
        self._d = None

    def run(self, ready: threading.Event) -> None:
        try:
            self._d = d = xdisplay.Display()
            if not d.has_extension("RECORD"):
                raise OSError("no RECORD extension")
            self._ctx = d.record_create_context(0, [record.AllClients], [{
                "core_requests": (0, 0), "core_replies": (0, 0),
                "ext_requests": (0, 0, 0, 0), "ext_replies": (0, 0, 0, 0),
                "delivered_events": (0, 0), "device_events": (X.KeyPress, X.MotionNotify),
                "errors": (0, 0), "client_started": False, "client_died": False}])
        except Exception:
            ready.set()
            return
        ready.set()
        try:
            d.record_enable_context(self._ctx, self._reply)  # blocks until stop()
            d.record_free_context(self._ctx)
        except Exception:
            pass
        finally:
            d.close()

    def _reply(self, reply) -> None:
        if reply.category != record.FromServer or reply.client_swapped or not reply.data:
            return
        if reply.data[0] < 2:
            return
        data = reply.data
        while len(data):
            ev, data = rq.EventField(None).parse_binary_value(data, self._d.display, None, None)
            try:
                self._handle(ev)
            except Exception:
                pass

    def _handle(self, ev) -> None:
        if ev.type in (X.ButtonPress, X.ButtonRelease):
            b, x, y = ev.detail, ev.root_x, ev.root_y
            if b in (4, 5, 6, 7):
                if ev.type == X.ButtonPress:
                    self.on_event({"k": "wheel", "x": x, "y": y, "d": 120 if b in (4, 7) else -120,
                                   "h": b in (6, 7)})
            elif b in self._MOUSE:
                self.on_event({"k": "mdown" if ev.type == X.ButtonPress else "mup",
                               "b": self._MOUSE[b], "x": x, "y": y})
        elif ev.type in (X.KeyPress, X.KeyRelease):
            shift = bool(ev.state & X.ShiftMask)
            vk, ch = keycode_info(ev.detail, shift, bool(ev.state & X.LockMask))
            if vk is not None:
                self.on_event({"k": "kdown" if ev.type == X.KeyPress else "kup", "vk": vk,
                               "ch": ch if ev.type == X.KeyPress else None})

    def stop(self) -> None:
        if self._ctx is None:
            return
        try:
            d2 = xdisplay.Display()
            d2.record_disable_context(self._ctx)
            d2.flush()
            d2.close()
        except Exception:
            pass
