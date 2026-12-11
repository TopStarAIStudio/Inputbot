import unittest

from inputbot.core.editor import EditorTyper
from tests.sim_editor import CASES, SimEditor, SimIO


def type_into(ed, text, typo=0.0, seed=1):
    before, after = ed.doc[:ed.caret], ed.doc[ed.caret:]
    typer = EditorTyper(SimIO(ed, typo, seed))
    verified = typer.run(text)
    want = before + text + after
    return verified, ed.doc.replace("\t", "    ") == want.replace("\t", "    "), ed.doc


EDITORS = {
    "vscode": lambda: SimEditor(),
    "vscode-crlf": lambda: SimEditor(crlf=True),
    "notepad": lambda: SimEditor(smart=False, line_copy=False),
    "mid-document": lambda: SimEditor("# header\nx = 1\n\n# footer\n", caret=len("# header\nx = 1\n")),
    "mid-line": lambda: SimEditor("prefix: ;tail", caret=len("prefix: ")),
}


class EditorModeTests(unittest.TestCase):
    def test_all_cases_all_editors(self):
        for ename, make in EDITORS.items():
            for cname, text in CASES.items():
                with self.subTest(editor=ename, case=cname):
                    verified, match, got = type_into(make(), text)
                    self.assertTrue(match, got)
                    self.assertTrue(verified)

    def test_with_random_typos(self):
        for cname, text in CASES.items():
            for seed in range(40):
                with self.subTest(case=cname, seed=seed):
                    verified, match, got = type_into(SimEditor(), text, typo=0.12, seed=seed)
                    self.assertTrue(match, got)
                    self.assertTrue(verified)

    def test_removes_auto_closed_bracket(self):
        ed = SimEditor()
        verified, match, _ = type_into(ed, "print(x)\n")
        self.assertTrue(match and verified)
        self.assertEqual(ed.doc, "print(x)\n")

    def test_does_not_double_indent(self):
        ed = SimEditor()
        type_into(ed, "def f():\n    return 1")
        self.assertEqual(ed.doc, "def f():\n    return 1")

    def test_unreadable_editor_falls_back_to_plain_typing(self):
        ed = SimEditor(smart=False, line_copy=False)
        io = SimIO(ed)
        io.copy = lambda: None  # Ctrl+C does nothing
        self.assertFalse(EditorTyper(io).run("abc\ndef"))
        self.assertEqual(ed.doc, "abc\ndef")


if __name__ == "__main__":
    unittest.main()
