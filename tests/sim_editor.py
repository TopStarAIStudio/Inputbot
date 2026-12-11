"""Simulated text editors used to test code editor mode without real keyboard input.

`SimEditor(smart=True)` behaves like VS Code: auto-closing pairs with overtype, pair backspace,
auto-indent (splitting `{|}` over three lines), electric `}`, Tab -> spaces, smart backspace,
HTML closing tags, Markdown list continuation and whole-line copy on an empty selection.
`SimEditor(smart=False, line_copy=False)` behaves like Notepad.
"""
import random
import re

CLOSE = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'", "`": "`"}


class SimEditor:
    def __init__(self, text="", caret=None, smart=True, line_copy=True, crlf=False):
        self.doc = text
        self.caret = len(text) if caret is None else caret
        self.anchor = None
        self.smart = smart
        self.line_copy = line_copy
        self.crlf = crlf
        self.auto = set()      # positions of auto-inserted closers (for overtype)
        self.clip = "USER CLIPBOARD"
        self.keys = 0

    # selection helpers
    def sel(self):
        if self.anchor is None or self.anchor == self.caret:
            return None
        return (min(self.anchor, self.caret), max(self.anchor, self.caret))

    def _replace_sel(self):
        s = self.sel()
        if s:
            self.doc = self.doc[:s[0]] + self.doc[s[1]:]
            self.caret = s[0]
            self.auto.clear()
        self.anchor = None

    def _ins(self, t):
        self.doc = self.doc[:self.caret] + t + self.doc[self.caret:]
        self.auto = {p + len(t) if p >= self.caret else p for p in self.auto}
        self.caret += len(t)

    def line_start(self, pos=None):
        pos = self.caret if pos is None else pos
        return self.doc.rfind("\n", 0, pos) + 1

    def cur_line_head(self):
        return self.doc[self.line_start():self.caret]

    # typing
    def type_char(self, ch):
        self.keys += 1
        self._replace_sel()
        if not self.smart:
            self._ins(ch)
            return
        nxt = self.doc[self.caret:self.caret + 1]
        if ch in (")", "]", "}", '"', "'", "`") and nxt == ch and self.caret in self.auto:
            self.auto.discard(self.caret)
            self.caret += 1                        # overtype
            return
        if ch == "\n":
            head = self.cur_line_head()
            ind = re.match(r"[ \t]*", head).group(0)
            m = re.match(r"([ \t]*)([-*] )", head)
            if m and head.strip() not in ("-", "*"):
                self._ins("\n" + ind + m.group(2))  # markdown list continuation
                return
            prev = head.rstrip()[-1:]
            extra = "    " if prev in (":", "{", "(", "[") else ""
            if prev in ("{", "(", "[") and nxt == CLOSE[prev]:
                self._ins("\n" + ind + extra)
                keep = self.caret
                self._ins("\n" + ind)
                self.caret = keep
                self.auto.clear()
                return
            self._ins("\n" + ind + extra)
            return
        if ch == "\t":
            self._ins("    ")
            return
        if ch == "}" and not self.cur_line_head().strip():
            # electric brace: re-indent to the line holding the matching "{"
            depth, j = 0, self.caret - 1
            while j >= 0:
                c = self.doc[j]
                if c == "}":
                    depth += 1
                elif c == "{":
                    if depth == 0:
                        break
                    depth -= 1
                j -= 1
            if j >= 0:
                ol = self.doc[self.line_start(j):j]
                target = re.match(r"[ \t]*", ol).group(0)
                ls = self.line_start()
                self.doc = self.doc[:ls] + target + self.doc[self.caret:]
                self.caret = ls + len(target)
        if ch in CLOSE and (nxt == "" or nxt in " \n)]}") and not (ch in "\"'`" and self.doc[self.caret - 1:self.caret].isalnum()):
            self._ins(ch)
            self.doc = self.doc[:self.caret] + CLOSE[ch] + self.doc[self.caret:]
            self.auto = {p + 1 if p >= self.caret else p for p in self.auto}
            self.auto.add(self.caret)
            return
        self._ins(ch)
        if ch == ">":
            m = re.search(r"<([a-zA-Z][\w-]*)[^<>]*>$", self.doc[:self.caret])
            if m and not m.group(0).endswith("/>"):
                self.doc = self.doc[:self.caret] + f"</{m.group(1)}>" + self.doc[self.caret:]

    def press(self, combo):
        self.keys += 1
        k = combo
        if k == "left":
            s = self.sel()
            self.caret = s[0] if s else max(0, self.caret - 1)
            self.anchor = None
        elif k == "right":
            s = self.sel()
            self.caret = s[1] if s else min(len(self.doc), self.caret + 1)
            self.anchor = None
        elif k.startswith("shift+") or k.startswith("ctrl+shift+"):
            if self.anchor is None:
                self.anchor = self.caret
            d = k.split("+")[-1]
            self.caret = {"left": max(0, self.caret - 1), "right": min(len(self.doc), self.caret + 1),
                          "home": 0, "end": len(self.doc)}[d]
        elif k == "backspace":
            if self.sel():
                self._replace_sel()
                return
            self.anchor = None
            if self.caret == 0:
                return
            head = self.cur_line_head()
            if self.smart and head and not head.strip(" ") and len(head) % 4 == 0:
                n = 4                                  # smart backspace: one indent unit
            else:
                n = 1
            if self.smart and self.caret in self.auto and self.doc[self.caret - 1:self.caret] in CLOSE:
                self.doc = self.doc[:self.caret - 1] + self.doc[self.caret + 1:]
                self.auto.discard(self.caret)
                self.caret -= 1
                return
            self.doc = self.doc[:self.caret - n] + self.doc[self.caret:]
            self.caret -= n
        elif k == "delete":
            if self.sel():
                self._replace_sel()
                return
            self.doc = self.doc[:self.caret] + self.doc[self.caret + 1:]
        elif k == "ctrl+c":
            s = self.sel()
            t = None
            if s:
                t = self.doc[s[0]:s[1]]
            elif self.line_copy:
                ls = self.line_start()
                le = self.doc.find("\n", self.caret)
                t = self.doc[ls:le if le >= 0 else len(self.doc)] + "\n"
            if t is not None:
                self.clip = t.replace("\n", "\r\n") if self.crlf else t
                return True
            return False
        else:
            raise ValueError(k)


class SimIO:
    def __init__(self, ed, typo_rate=0.0, seed=0):
        self.ed = ed
        self.rng = random.Random(seed)
        self.typo_rate = typo_rate

    def press(self, combo):
        self.ed.press(combo)

    def copy(self):
        return self.ed.clip if self.ed.press("ctrl+c") else None

    def type(self, text, human):
        for ch in text:
            if human and ch.isalpha() and self.rng.random() < self.typo_rate:
                self.ed.type_char("x" if ch != "x" else "z")
                self.ed.press("backspace")
            self.ed.type_char(ch)

    def pause(self, kind):
        pass


CASES = {
    "python": "def greet(name):\n    if name:\n        print(f\"Hello, {name}!\")\n    return [1, 2, (3, 4)]\n\nprint(greet('x'))",
    "js": "function add(a, b) {\n    const r = { sum: a + b };\n    if (r.sum > 10) {\n        return \"big\";\n    }\n    return r;\n}",
    "html": "<div class=\"box\">\n    <p>Hi <b>there</b></p>\n</div>",
    "markdown": "# Title\n\n- one\n- two\n\nText (with) \"quotes\".",
    "tabs": "if (x) {\n\treturn 1;\n}",
    "leading_newline": "\nfoo(1)\n  bar[2]",
    "blank_lines": "a = {\n\n    'k': 1,\n\n}\n",
    "brace_first": "{\n    \"a\": [1, 2]\n}",
    "dedent": "class A:\n    def f(self):\n        pass\n\nx = A()",
}
