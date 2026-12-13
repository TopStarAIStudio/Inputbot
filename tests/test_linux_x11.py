"""Real-input tests for the Linux (X11) backend.

They inject events with XTEST into a real Qt window, so they only run on Linux with an X display
(CI uses Xvfb + the Openbox window manager). Elsewhere they are skipped.
"""
import os
import sys
import threading
import time
import unittest

LINUX_X = sys.platform.startswith("linux") and bool(os.environ.get("DISPLAY"))

if LINUX_X:
    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6.QtGui import QPalette, QColor
    from PySide6.QtWidgets import QApplication, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

    from inputbot.core import engine as E, human
    from inputbot.core import linux as L
    from inputbot.core.hotkeys import HotkeyManager


def pump(seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.005)


def run_while_pumping(fn, timeout: float = 120.0):
    """Run fn on a worker thread (like an InputBot job) while the GUI thread keeps processing
    events, so the target window and the clipboard bridge stay responsive."""
    box = {}

    def target():
        try:
            box["result"] = fn()
        except BaseException as e:  # noqa: BLE001 - re-raised on the test thread
            box["error"] = e

    t = threading.Thread(target=target, daemon=True)
    t.start()
    end = time.monotonic() + timeout
    while t.is_alive() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.003)
    if t.is_alive():
        raise TimeoutError("worker did not finish")
    if "error" in box:
        raise box["error"]
    return box.get("result")


@unittest.skipUnless(LINUX_X, "needs Linux with an X display")
class X11BackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.win = QWidget()
        cls.win.setWindowTitle("InputBot X11 test")
        lay = QVBoxLayout(cls.win)
        cls.edit = QPlainTextEdit()
        cls.button = QPushButton("Click me")
        cls.swatch = QWidget()
        cls.swatch.setFixedHeight(40)
        cls.swatch.setAutoFillBackground(True)
        pal = cls.swatch.palette()
        pal.setColor(QPalette.Window, QColor(255, 0, 0))
        cls.swatch.setPalette(pal)
        lay.addWidget(cls.edit)
        lay.addWidget(cls.button)
        lay.addWidget(cls.swatch)
        cls.win.resize(520, 420)
        cls.win.move(80, 80)
        cls.win.show()
        pump(1.0)

    def setUp(self):
        self.win.raise_()
        self.win.activateWindow()
        self.edit.clear()
        self.edit.setFocus()
        pump(0.4)

    def center(self, widget):
        p = widget.mapToGlobal(widget.rect().center())
        return p.x(), p.y()

    def engine_ctx(self):
        eng = E.Engine({"failsafe": False, "auto_editor_mode": False, "human_mouse": False})
        logs = []
        eng.log.connect(lambda lv, m: logs.append((lv, m)))
        return eng, E.Ctx(eng, E.Job("x11-test", "typer")), logs

    @staticmethod
    def fast_profile(typos: float = 0.0):
        return human.TypingProfile(**{**human.PRESETS["Average human"].__dict__, "wpm": 600,
                                      "typo_rate": typos, "fix_rate": 1.0, "think_rate": 0,
                                      "punct_pause": 0})

    # ------------------------------------------------------------------ typing
    def test_types_text_with_symbols_unicode_and_newlines(self):
        text = "Hello, World! (x+y)*2 = {ok}; path=/tmp/a_b.txt?\nTabs\tand \"quotes\" 'single' ~`|\\\ncafé ✓ — ünïcødé"
        eng, ctx, _ = self.engine_ctx()
        run_while_pumping(lambda: eng.type_text(ctx, text, self.fast_profile(), "physical"))
        pump(0.3)
        self.assertEqual(self.edit.toPlainText(), text)

    def test_typos_are_corrected(self):
        text = "The quick brown fox jumps over the lazy dog"
        eng, ctx, _ = self.engine_ctx()
        run_while_pumping(lambda: eng.type_text(ctx, text, self.fast_profile(typos=0.15), "physical"))
        pump(0.3)
        self.assertEqual(self.edit.toPlainText(), text)

    def test_code_editor_mode_reads_through_the_real_clipboard(self):
        L.set_clipboard_text("user clipboard")
        text = "def f(x):\n    return [x, (x + 1)]\n"
        eng, ctx, logs = self.engine_ctx()
        run_while_pumping(lambda: eng.type_text(ctx, text, self.fast_profile(), "physical", editor=True))
        pump(0.3)
        self.assertEqual(self.edit.toPlainText(), text)
        self.assertTrue(any("verified" in m for _, m in logs), logs)
        self.assertEqual(L.get_clipboard_text(), "user clipboard")

    # ------------------------------------------------------------------ mouse
    def test_move_and_click(self):
        clicked = []
        self.button.clicked.connect(lambda: clicked.append(1))
        x, y = self.center(self.button)
        eng, ctx, _ = self.engine_ctx()
        run_while_pumping(lambda: eng.click(ctx, x, y, "left", 1, "physical", 0, False))
        pump(0.3)
        self.assertEqual(L.get_cursor_pos(), (x, y))
        self.assertEqual(len(clicked), 1)

    def test_wheel_scrolls(self):
        self.edit.setPlainText("\n".join(f"line {i}" for i in range(400)))
        pump(0.2)
        bar = self.edit.verticalScrollBar()
        bar.setValue(0)
        L.move_to(*self.center(self.edit))
        pump(0.1)
        L.wheel(-120 * 5)
        pump(0.4)
        self.assertGreater(bar.value(), 0)

    def test_pixel_color(self):
        r, g, b = L.pixel(*self.center(self.swatch))
        self.assertGreater(r, 200)
        self.assertLess(g, 60)
        self.assertLess(b, 60)

    # ------------------------------------------------------------------ windows
    def test_window_lookup_and_focus(self):
        wid = L.find_window("InputBot X11 test")
        self.assertTrue(wid)
        self.assertEqual(L.window_title(wid), "InputBot X11 test")
        self.assertEqual(L.window_at(*self.center(self.edit)), wid)
        self.assertTrue(L.focus_window(wid))
        self.assertEqual(L.foreground_window(), wid)

    # ------------------------------------------------------------------ hotkeys + recorder
    def test_global_hotkey(self):
        hits = []
        hk = HotkeyManager()
        hk.triggered.connect(hits.append)
        hk.set_bindings({"demo": "ctrl+alt+k"})
        pump(0.3)
        try:
            for vk in (0x11, 0x12, 0x4B):
                L.key(vk, False)
            for vk in (0x4B, 0x12, 0x11):
                L.key(vk, True)
            pump(0.6)
        finally:
            hk.stop()
        self.assertEqual(hits, ["demo"])

    def test_record_session_captures_clicks_and_keys(self):
        got = []
        session = L.RecordSession(got.append)
        ready = threading.Event()
        t = threading.Thread(target=session.run, args=(ready,), daemon=True)
        t.start()
        ready.wait(2)
        pump(0.3)
        x, y = self.center(self.edit)
        L.move_to(x, y)
        L.mouse_button("left", False)
        L.mouse_button("left", True)
        L.key(0x41, False)
        L.key(0x41, True)
        pump(0.6)
        session.stop()
        t.join(2)
        kinds = [e["k"] for e in got]
        self.assertIn("mdown", kinds)
        self.assertIn("mup", kinds)
        keys = [e for e in got if e["k"] == "kdown"]
        self.assertTrue(any(e["vk"] == 0x41 and e["ch"] == "a" for e in keys), got)


if __name__ == "__main__":
    unittest.main()
