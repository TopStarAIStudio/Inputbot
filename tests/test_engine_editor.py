"""Engine.type_text(editor=True) end to end, with the Win32 layer replaced by a simulated editor."""
import unittest
from unittest import mock

from PySide6.QtCore import QCoreApplication

from inputbot.core import engine as E, human
from inputbot.core.osinput import backend as w
from tests.sim_editor import CASES, SimEditor

VK = {0x25: "left", 0x27: "right", 0x24: "home", 0x23: "end", 0x08: "backspace", 0x2E: "delete", 0x43: "c"}
MODS = {0x10: "shift", 0xA0: "shift", 0xA1: "shift", 0x11: "ctrl", 0xA2: "ctrl", 0xA3: "ctrl"}


class FakeDesktop:
    def __init__(self, ed):
        self.ed, self.down, self.seq = ed, set(), 1

    def key(self, vk, up):
        if vk in MODS:
            (self.down.discard if up else self.down.add)(MODS[vk])
            return
        if up:
            return
        combo = "+".join([m for m in ("ctrl", "shift") if m in self.down] + [VK[vk]])
        if self.ed.press(combo) and combo == "ctrl+c":
            self.seq += 1

    def set_clip(self, text, private=True):
        self.ed.clip, self.seq = text, self.seq + 1
        return True


class EngineEditorModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def run_case(self, text, editor=True, detected=None, auto=True):
        ed = SimEditor("// top\n\n// bottom\n", caret=len("// top\n"))
        ed.clip = "user clipboard"
        desk = FakeDesktop(ed)
        eng = E.Engine({"failsafe": False, "auto_editor_mode": auto})
        logs = []
        eng.log.connect(lambda lv, m: logs.append((lv, m)))
        prof = human.TypingProfile(**{**human.PRESETS["Sloppy & rushed"].__dict__,
                                      "wpm": 5000, "think_rate": 0, "punct_pause": 0})
        before, after = ed.doc[:ed.caret], ed.doc[ed.caret:]
        with mock.patch.object(w, "key", desk.key), \
                mock.patch.object(w, "clipboard_seq", lambda: desk.seq), \
                mock.patch.object(w, "get_clipboard_text", lambda: ed.clip), \
                mock.patch.object(w, "set_clipboard_text", desk.set_clip), \
                mock.patch.object(w, "foreground_layout", lambda: 0), \
                mock.patch.object(w, "in_failsafe_corner", lambda: False), \
                mock.patch.object(w, "foreground_code_editor", lambda: detected), \
                mock.patch.object(E.Engine, "_physical_char", lambda self, ctx, ch, hold, hkl: ed.type_char(ch)):
            ctx = E.Ctx(eng, E.Job("test", "typer"))
            eng.type_text(ctx, text, prof, "physical", None, editor=editor, tab_size=4)
        return ed, before + text + after, logs

    def test_cases_match_and_clipboard_is_restored(self):
        for name, text in CASES.items():
            with self.subTest(case=name):
                ed, want, logs = self.run_case(text)
                self.assertEqual(ed.doc.replace("\t", "    "), want.replace("\t", "    "))
                self.assertTrue(any("verified" in m for _, m in logs), logs)
                self.assertEqual(ed.clip, "user clipboard")

    def test_detected_code_editor_switches_mode_on(self):
        ed, want, logs = self.run_case(CASES["python"], editor=False, detected="VS Code")
        self.assertEqual(ed.doc, want)
        self.assertTrue(any("VS Code detected" in m for _, m in logs), logs)

    def test_auto_detection_can_be_turned_off(self):
        ed, want, logs = self.run_case("def f():\n    return 1", editor=False, detected="VS Code", auto=False)
        self.assertFalse(any("detected" in m for _, m in logs))
        self.assertIn("        return 1", ed.doc)  # typed blindly: auto-indent + typed indent = doubled


if __name__ == "__main__":
    unittest.main()
