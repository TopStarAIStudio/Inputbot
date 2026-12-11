"""Thin ctypes layer over the Win32 input / window APIs.

Three ways of delivering input are exposed:

* **physical**   - ``SendInput``: events enter the OS input stream exactly like
  hardware events (raw input, hooks, focus, cursor all behave normally).
* **flash**      - one atomic ``SendInput`` batch that moves, clicks and moves the
  cursor back, so the pointer appears not to move at all.
* **background** - ``PostMessage`` straight into a window's message queue.  The
  cursor and focus are untouched, but apps that read raw input (games, some
  browsers' canvas) will not see it.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import math
import sys

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
try:
    winmm = ctypes.WinDLL("winmm")
except OSError:  # pragma: no cover
    winmm = None

ULONG_PTR = ctypes.c_size_t
LRESULT = ctypes.c_ssize_t

# Every event we inject carries this tag so our own recorder can ignore it.
EXTRA_TAG = 0x1B07B07

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
WHEEL_DELTA = 120

WM_KEYDOWN, WM_KEYUP, WM_CHAR = 0x0100, 0x0101, 0x0102
WM_MOUSEMOVE = 0x0200
WM_MOUSEWHEEL, WM_MOUSEHWHEEL = 0x020A, 0x020E
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

# button -> (down flag, up flag, mouseData, WM_down, WM_up, WM_dbl, MK_ flag)
BUTTONS = {
    "left": (0x0002, 0x0004, 0, 0x0201, 0x0202, 0x0203, 0x0001),
    "right": (0x0008, 0x0010, 0, 0x0204, 0x0205, 0x0206, 0x0002),
    "middle": (0x0020, 0x0040, 0, 0x0207, 0x0208, 0x0209, 0x0010),
    "x1": (0x0080, 0x0100, 1, 0x020B, 0x020C, 0x020D, 0x0020),
    "x2": (0x0080, 0x0100, 2, 0x020B, 0x020C, 0x020D, 0x0040),
}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


class MSG(ctypes.Structure):
    _fields_ = [("hwnd", wt.HWND), ("message", wt.UINT), ("wParam", wt.WPARAM),
                ("lParam", wt.LPARAM), ("time", wt.DWORD), ("pt", wt.POINT)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)
WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

# ---- prototypes (handles must be declared or they get truncated on x64) ----
user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wt.UINT
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.MapVirtualKeyW.argtypes = [wt.UINT, wt.UINT]
user32.MapVirtualKeyW.restype = wt.UINT
user32.VkKeyScanExW.argtypes = [wt.WCHAR, wt.HKL]
user32.VkKeyScanExW.restype = ctypes.c_short
user32.GetKeyboardLayout.argtypes = [wt.DWORD]
user32.GetKeyboardLayout.restype = wt.HKL
user32.GetKeyState.argtypes = [ctypes.c_int]
user32.GetKeyState.restype = ctypes.c_short
user32.ToUnicodeEx.argtypes = [wt.UINT, wt.UINT, ctypes.POINTER(ctypes.c_ubyte),
                               wt.LPWSTR, ctypes.c_int, wt.UINT, wt.HKL]
user32.GetDC.argtypes = [wt.HWND]
user32.GetDC.restype = wt.HDC
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
gdi32.GetPixel.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
gdi32.GetPixel.restype = wt.DWORD
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.GetAncestor.restype = wt.HWND
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.ScreenToClient.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostMessageW.restype = wt.BOOL
user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindow.argtypes = [wt.HWND]
user32.IsIconic.argtypes = [wt.HWND]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.BringWindowToTop.argtypes = [wt.HWND]
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wt.HWND, wt.UINT, wt.UINT]
user32.GetMessageW.restype = wt.BOOL
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.GetCurrentThreadId.restype = wt.DWORD
shell32.ShellExecuteW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, ctypes.c_int]
shell32.ShellExecuteW.restype = ctypes.c_void_p


def enable_precise_timers() -> None:
    """1 ms scheduler granularity so human timings are not quantised to 15.6 ms."""
    if winmm is not None:
        winmm.timeBeginPeriod(1)


def is_admin() -> bool:
    try:
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin() -> bool:
    params = " ".join(f'"{a}"' for a in sys.argv)
    r = shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
    return (r or 0) > 32


# --------------------------------------------------------------------------- screen
def virtual_screen() -> tuple[int, int, int, int]:
    gsm = user32.GetSystemMetrics
    return gsm(76), gsm(77), gsm(78), gsm(79)


def get_cursor_pos() -> tuple[int, int]:
    pt = wt.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def pixel(x: int, y: int) -> tuple[int, int, int] | None:
    hdc = user32.GetDC(None)
    try:
        c = gdi32.GetPixel(hdc, int(x), int(y))
    finally:
        user32.ReleaseDC(None, hdc)
    if c == 0xFFFFFFFF:
        return None
    return c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF


def cursor_available() -> bool:
    pt = wt.POINT()
    return bool(user32.GetCursorPos(ctypes.byref(pt)))


def in_failsafe_corner(margin: int = 2) -> bool:
    pt = wt.POINT()
    if not user32.GetCursorPos(ctypes.byref(pt)):
        return False  # no input desktop (locked / UAC / RDP minimised) - not a user abort
    x, y = pt.x, pt.y
    vx, vy, _, _ = virtual_screen()
    return (x <= vx + margin and y <= vy + margin) or (abs(x) <= margin and abs(y) <= margin)


# --------------------------------------------------------------------------- SendInput
def _send(*inputs: INPUT) -> int:
    if not inputs:
        return 0
    arr = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        raise OSError("Windows blocked SendInput - the target window is elevated (run InputBot as administrator), "
                      "or the desktop is locked / showing a UAC prompt. Background mode still works.")
    return sent


def _mouse(flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> INPUT:
    i = INPUT(type=INPUT_MOUSE)
    i.mi = MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, EXTRA_TAG)
    return i


def _abs_move(x: int, y: int) -> INPUT:
    vx, vy, vw, vh = virtual_screen()
    nx = ((int(x) - vx) * 65536 + vw // 2) // max(vw, 1)
    ny = ((int(y) - vy) * 65536 + vh // 2) // max(vh, 1)
    nx, ny = max(0, min(65535, nx)), max(0, min(65535, ny))
    return _mouse(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, nx, ny)


def move_to(x: int, y: int, exact: bool = True) -> None:
    _send(_abs_move(x, y))
    if exact and get_cursor_pos() != (int(x), int(y)):
        user32.SetCursorPos(int(x), int(y))


def mouse_button(button: str, up: bool) -> None:
    down_f, up_f, data, *_ = BUTTONS[button]
    _send(_mouse(up_f if up else down_f, data=data))


def wheel(delta: int, horizontal: bool = False) -> None:
    _send(_mouse(MOUSEEVENTF_HWHEEL if horizontal else MOUSEEVENTF_WHEEL, data=int(delta)))


def flash_click(x: int, y: int, button: str = "left", clicks: int = 1) -> None:
    """Move -> click -> move back in ONE atomic SendInput batch.

    Windows processes the whole batch before any other input, so the pointer is
    back where the user left it before the next frame is drawn.
    """
    ox, oy = get_cursor_pos()
    down_f, up_f, data, *_ = BUTTONS[button]
    batch = [_abs_move(x, y)]
    for _ in range(max(1, clicks)):
        batch += [_mouse(down_f, data=data), _mouse(up_f, data=data)]
    batch.append(_abs_move(ox, oy))
    _send(*batch)
    user32.SetCursorPos(ox, oy)


EXTENDED_VKS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E,
                0x5B, 0x5C, 0x5D, 0x6F, 0x90, 0xA3, 0xA5}


def _key(vk: int, up: bool) -> INPUT:
    scan = user32.MapVirtualKeyW(vk, 0)
    flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_VKS else 0)
    i = INPUT(type=INPUT_KEYBOARD)
    i.ki = KEYBDINPUT(vk, scan, flags, 0, EXTRA_TAG)
    return i


def key(vk: int, up: bool) -> None:
    _send(_key(vk, up))


def unicode_char(ch: str, up: bool) -> None:
    units = ch.encode("utf-16-le")
    events = []
    for n in range(0, len(units), 2):
        code = int.from_bytes(units[n:n + 2], "little")
        i = INPUT(type=INPUT_KEYBOARD)
        i.ki = KEYBDINPUT(0, code, KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0), 0, EXTRA_TAG)
        events.append(i)
    _send(*events)


def foreground_layout() -> int:
    hwnd = user32.GetForegroundWindow()
    tid = user32.GetWindowThreadProcessId(hwnd, None) if hwnd else 0
    return user32.GetKeyboardLayout(tid)


def char_to_key(ch: str, hkl=None) -> tuple[int, bool] | None:
    """Map a character to (virtual key, needs_shift) on the active layout."""
    if ch == "\n":
        return 0x0D, False
    if ch == "\t":
        return 0x09, False
    if len(ch) != 1:
        return None
    r = user32.VkKeyScanExW(ch, hkl)
    if r == -1:
        return None
    vk, mods = r & 0xFF, (r >> 8) & 0xFF
    if mods & 0x06:  # needs Ctrl/Alt (AltGr) -> use unicode packet instead
        return None
    shift = bool(mods & 1)
    if ch.isalpha() and caps_lock_on():
        shift = not shift
    return vk, shift


def caps_lock_on() -> bool:
    return bool(user32.GetKeyState(0x14) & 1)


# --------------------------------------------------------------------------- key names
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


# --------------------------------------------------------------------------- windows
def window_at(x: int, y: int) -> int:
    return user32.WindowFromPoint(wt.POINT(int(x), int(y))) or 0


def root_window(hwnd: int) -> int:
    return user32.GetAncestor(hwnd, 2) or 0 if hwnd else 0


def window_title(hwnd: int) -> str:
    if not hwnd:
        return ""
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def list_windows() -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            t = window_title(hwnd)
            if t:
                out.append((hwnd, t))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


def find_window(title_part: str) -> int:
    needle = title_part.lower().strip()
    for hwnd, title in list_windows():
        if needle in title.lower():
            return hwnd
    return 0


def focus_window(hwnd: int) -> bool:
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    if user32.SetForegroundWindow(hwnd) and user32.GetForegroundWindow() == hwnd:
        return True
    fg = user32.GetForegroundWindow()
    fg_tid = user32.GetWindowThreadProcessId(fg, None)
    me = kernel32.GetCurrentThreadId()
    user32.AttachThreadInput(me, fg_tid, True)
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        user32.AttachThreadInput(me, fg_tid, False)
    return user32.GetForegroundWindow() == hwnd


# --------------------------------------------------------------------------- PostMessage (background)
def _client_lparam(hwnd: int, x: int, y: int) -> int:
    pt = wt.POINT(int(x), int(y))
    user32.ScreenToClient(hwnd, ctypes.byref(pt))
    return ((pt.y & 0xFFFF) << 16) | (pt.x & 0xFFFF)


def post_click(x: int, y: int, button: str = "left", clicks: int = 1) -> int:
    hwnd = window_at(x, y)
    if not hwnd:
        raise OSError("No window at target point")
    _, _, xdata, wm_down, wm_up, wm_dbl, mk = BUTTONS[button]
    lp = _client_lparam(hwnd, x, y)
    wp = mk | (xdata << 16)
    post = user32.PostMessageW
    post(hwnd, WM_MOUSEMOVE, 0, lp)
    post(hwnd, wm_down, wp, lp)
    post(hwnd, wm_up, xdata << 16, lp)
    for _ in range(max(0, clicks - 1)):
        post(hwnd, wm_dbl, wp, lp)
        post(hwnd, wm_up, xdata << 16, lp)
    return hwnd


def post_wheel(x: int, y: int, delta: int, horizontal: bool = False) -> int:
    hwnd = window_at(x, y)
    if not hwnd:
        raise OSError("No window at target point")
    wp = (int(delta) & 0xFFFF) << 16
    lp = ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)  # wheel uses screen coords
    user32.PostMessageW(hwnd, WM_MOUSEHWHEEL if horizontal else WM_MOUSEWHEEL, wp, lp)
    return hwnd


def post_char(hwnd: int, ch: str) -> None:
    if ch == "\n":
        ch = "\r"
    units = ch.encode("utf-16-le")
    for n in range(0, len(units), 2):
        user32.PostMessageW(hwnd, WM_CHAR, int.from_bytes(units[n:n + 2], "little"), 1)


def post_key(hwnd: int, vk: int, up: bool) -> None:
    scan = user32.MapVirtualKeyW(vk, 0)
    lp = 1 | (scan << 16) | ((1 << 24) if vk in EXTENDED_VKS else 0)
    if up:
        lp |= 0xC0000000
    user32.PostMessageW(hwnd, WM_KEYUP if up else WM_KEYDOWN, vk, lp)


def distance(a: tuple[int, int], b: tuple[int, int]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---------------------------------------------------------------------------- clipboard
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
user32.OpenClipboard.argtypes = [wt.HWND]
user32.OpenClipboard.restype = wt.BOOL
user32.CloseClipboard.restype = wt.BOOL
user32.EmptyClipboard.restype = wt.BOOL
user32.GetClipboardData.argtypes = [wt.UINT]
user32.GetClipboardData.restype = wt.HANDLE
user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
user32.SetClipboardData.restype = wt.HANDLE
user32.IsClipboardFormatAvailable.argtypes = [wt.UINT]
user32.GetClipboardSequenceNumber.restype = wt.DWORD
user32.RegisterClipboardFormatW.argtypes = [wt.LPCWSTR]
user32.RegisterClipboardFormatW.restype = wt.UINT
kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wt.HGLOBAL
kernel32.GlobalLock.argtypes = [wt.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wt.HGLOBAL]
kernel32.GlobalFree.argtypes = [wt.HGLOBAL]


def clipboard_seq() -> int:
    return user32.GetClipboardSequenceNumber()


def _open_clipboard(tries: int = 20) -> bool:
    import time as _t
    for _ in range(tries):
        if user32.OpenClipboard(None):
            return True
        _t.sleep(0.01)
    return False


def get_clipboard_text() -> str | None:
    if not _open_clipboard():
        return None
    try:
        if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        p = kernel32.GlobalLock(h)
        if not p:
            return None
        try:
            return ctypes.wstring_at(p)
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def set_clipboard_text(text: str | None, private: bool = True) -> bool:
    """Put text on the clipboard (None just empties it). `private` asks Windows not to
    record it in clipboard history / cloud clipboard."""
    if not _open_clipboard():
        return False
    try:
        user32.EmptyClipboard()
        if text is None:
            return True
        data = (text + "\0").encode("utf-16-le")
        h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not h:
            return False
        p = kernel32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        kernel32.GlobalUnlock(h)
        if not user32.SetClipboardData(CF_UNICODETEXT, h):
            kernel32.GlobalFree(h)
            return False
        if private:
            for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory"):
                fmt = user32.RegisterClipboardFormatW(name)
                hz = kernel32.GlobalAlloc(GMEM_MOVEABLE, 4)
                pz = kernel32.GlobalLock(hz)
                ctypes.memmove(pz, b"\0\0\0\0", 4)
                kernel32.GlobalUnlock(hz)
                user32.SetClipboardData(fmt, hz)
        return True
    finally:
        user32.CloseClipboard()


# ---------------------------------------------------------------------------- code editor detection
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.QueryFullProcessImageNameW.restype = wt.BOOL

# Executables of editors that auto-close brackets/quotes, auto-indent and show autocomplete popups.
CODE_EDITORS = {
    "code.exe": "VS Code", "code - insiders.exe": "VS Code Insiders", "vscodium.exe": "VSCodium",
    "cursor.exe": "Cursor", "windsurf.exe": "Windsurf", "trae.exe": "Trae", "zed.exe": "Zed",
    "devenv.exe": "Visual Studio", "sublime_text.exe": "Sublime Text", "notepad++.exe": "Notepad++",
    "idea64.exe": "IntelliJ IDEA", "pycharm64.exe": "PyCharm", "webstorm64.exe": "WebStorm",
    "phpstorm64.exe": "PhpStorm", "clion64.exe": "CLion", "goland64.exe": "GoLand",
    "rider64.exe": "Rider", "rubymine64.exe": "RubyMine", "datagrip64.exe": "DataGrip",
    "rustrover64.exe": "RustRover", "fleet.exe": "Fleet", "studio64.exe": "Android Studio",
    "atom.exe": "Atom", "brackets.exe": "Brackets", "spyder.exe": "Spyder", "thonny.exe": "Thonny",
}


def window_process_name(hwnd: int) -> str:
    """Lower-case executable name of the process owning hwnd ('' if unknown)."""
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(len(buf))
        if not kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return ""
        return buf.value.replace("/", "\\").rsplit("\\", 1)[-1].lower()
    finally:
        kernel32.CloseHandle(h)


def foreground_code_editor() -> str | None:
    """Name of the code editor in the foreground, or None."""
    hwnd = user32.GetForegroundWindow()
    return CODE_EDITORS.get(window_process_name(hwnd)) if hwnd else None
