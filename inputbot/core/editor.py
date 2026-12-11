"""Code-editor aware typing.

Code editors (VS Code, JetBrains, Sublime, Notepad++, browser IDEs, ...) insert text on their own:
closing brackets and quotes, closing tags, indentation after Enter, list markers. Typing blindly
then produces `foo())`, doubled indentation or a stray `}`.

`EditorTyper` types line by line and, like a person glancing at the screen, compares what the
editor *actually* shows with what it meant to write, then corrects the difference:

* after Enter it looks at what the editor already put on the new line (auto-indent, "- " list
  continuation, ...) and only types what is still missing, or removes what is wrong;
* before each Enter (and at the very end) it checks the text right of the caret for characters the
  editor auto-inserted (`)`, `"`, `</div>`, a `}` pushed to the next line) and deletes them,
  then checks the current line itself and fixes any difference.

The editor's text is read through the clipboard: select (Ctrl+Shift+Home / Ctrl+Shift+End),
Ctrl+C, then collapse the selection back to the caret. The user's clipboard is restored afterwards.
Reads are arranged so the selection is never empty, because many code editors copy the *whole
line* when nothing is selected.

The class is I/O agnostic: it talks to an `EditorIO` object so the logic can be tested against a
simulated editor.
"""
from __future__ import annotations

from typing import Callable, Protocol

PAIRS = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'", "`": "`"}
MAX_JUNK = 400  # never delete more than this many auto-inserted characters in one go


class EditorIO(Protocol):
    def press(self, combo: str) -> None: ...          # "left", "ctrl+shift+end", "backspace", ...
    def copy(self) -> str | None: ...                 # Ctrl+C and return clipboard text (None = nothing copied)
    def type(self, text: str, human: bool) -> None: ...  # human=True may include typos + corrections
    def pause(self, kind: str) -> None: ...           # "glance" (before a check) / "fix" (before a correction)


def _norm(s: str | None) -> str | None:
    return None if s is None else s.replace("\r\n", "\n").replace("\r", "\n")


def _last_line(s: str) -> str:
    return s.rsplit("\n", 1)[-1]


def _common_prefix(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def _indent(s: str) -> str:
    return s[:len(s) - len(s.lstrip(" \t"))]


class EditorTyper:
    def __init__(self, io: EditorIO, tab_size: int = 4, max_rounds: int = 3,
                 log: Callable[[str, str], None] | None = None,
                 progress: Callable[[int, int], None] | None = None):
        self.io = io
        self.tab = max(1, tab_size)
        self.max_rounds = max_rounds
        self.log = log or (lambda level, msg: None)
        self.progress = progress or (lambda done, total: None)
        self.fixes = 0
        self.head_nonempty = False
        self.t0 = ""        # text right of the caret before we started (must survive untouched)
        self.h0_line = ""   # text left of the caret on the starting line
        self.reads_ok = True

    # ------------------------------------------------------------------ reading the editor
    def _same(self, a: str, b: str) -> bool:
        return a.expandtabs(self.tab) == b.expandtabs(self.tab)

    def read_head_line(self) -> str | None:
        """Text left of the caret on the current line."""
        if not self.head_nonempty:
            return ""
        self.io.press("ctrl+shift+home")
        s = _norm(self.io.copy())
        self.io.press("right")  # collapse to the selection end = the caret
        if s is None:
            return None
        # A copy that ends in a newline means the caret sits at column 0 (or the editor copied a
        # whole line for an empty selection, which also only happens at column 0).
        return "" if s.endswith("\n") else _last_line(s)

    def read_tail(self) -> str | None:
        """Everything right of the caret. Starts the selection one character to the left so it can
        never be empty (an empty selection makes many editors copy the whole line)."""
        if self.head_nonempty:
            self.io.press("left")
            self.io.press("ctrl+shift+end")
            s = _norm(self.io.copy())
            self.io.press("left")   # collapse to the selection start (caret - 1) ...
            self.io.press("right")  # ... and step back to the caret
            if s is None:
                return None
            return s[1:]
        self.io.press("ctrl+shift+end")
        s = _norm(self.io.copy())
        self.io.press("left")
        return s

    # ------------------------------------------------------------------ correcting
    def _delete_back(self, n: int) -> None:
        """Select n characters left of the caret and delete them. A selection is used instead of
        n Backspaces because editors' smart backspace removes a whole indent unit at once."""
        if n <= 0:
            return
        self.io.pause("fix")
        if n == 1:
            self.io.press("shift+left")
        else:
            for _ in range(n):
                self.io.press("shift+left")
        self.io.press("backspace")
        self.fixes += 1

    def _delete_forward(self, n: int) -> None:
        if n <= 0:
            return
        self.io.pause("fix")
        for _ in range(n):
            self.io.press("shift+right")
        self.io.press("delete")
        self.fixes += 1

    def _type_rest(self, rest: str, human: bool) -> None:
        """Type indentation exactly and the rest with the human model."""
        ind = _indent(rest)
        if ind:
            self.io.type(ind, False)
        body = rest[len(ind):]
        if body:
            self.io.type(body, human)
            self.head_nonempty = True

    def _remove_junk(self) -> bool:
        """Delete characters the editor inserted right of the caret. Returns False if unreadable."""
        tail = self.read_tail()
        if tail is None:
            return False
        if tail == self.t0:
            return True
        if tail.endswith(self.t0):
            junk = tail[:len(tail) - len(self.t0)]
            if len(junk) > MAX_JUNK:
                self.log("warn", f"Editor added {len(junk)} characters after the caret; left them alone")
                return True
            self.log("debug", f"Removing auto-inserted {junk!r}")
            self._delete_forward(len(junk))
        else:
            self.log("debug", "Text after the caret changed in an unexpected way; not touching it")
            self.t0 = tail  # adopt the new state so later checks stay meaningful
        return True

    def _fix_line(self, want: str, first_line: bool = False) -> bool:
        """Make the text left of the caret on the current line equal `want`."""
        for _ in range(self.max_rounds):
            if not self._remove_junk():
                return False
            actual = self.read_head_line()
            if actual is None:
                return False
            if self._same(actual, want):
                return True
            p = _common_prefix(actual, want)
            self.log("debug", f"Line differs: have {actual!r}, want {want!r}")
            self._delete_back(len(actual) - p)
            # On the first line, deleting everything we typed may leave the caret at the document
            # start; later lines always have a newline to their left.
            self.head_nonempty = not first_line or bool(self.h0_line) or p > 0
            self._type_rest(want[p:], False)
        self.log("warn", f"Could not make the line match after {self.max_rounds} tries: {want!r}")
        return True

    # ------------------------------------------------------------------ main
    def run(self, text: str) -> bool:
        """Type `text`. Returns True if it was verified at the end."""
        text = _norm(text)
        if not text:
            return True
        lines = text.split("\n")
        total, done = len(text), 0

        # Bootstrap: type the first character so the caret has something on its left, then take
        # a snapshot of the surroundings.
        first = text[0]
        self.io.type(first, False)
        self.head_nonempty = True
        tail = self.read_tail()
        head = self.read_head_line()
        if tail is None or head is None:
            self.reads_ok = False
            self.log("warn", "Code editor mode: could not read the editor's text (Ctrl+C did nothing); "
                             "typing without checks")
            rest = text[1:]
            if rest:
                self.io.type(rest, True)
            self.progress(total, total)
            return False
        if first in PAIRS and tail.startswith(PAIRS[first]):
            tail = tail[1:]  # the editor auto-closed our very first character
            self._delete_forward(1)
        self.t0 = tail
        # The first character is now left of the caret; the rest of `head` is what was there before.
        self.h0_line = "" if first == "\n" else head[:-1]

        for i, line in enumerate(lines):
            if i == 0:
                if first != "\n":
                    if line[1:]:
                        self.io.type(line[1:], True)
                    self._fix_line(self.h0_line + line, first_line=True)
                done += len(line)
                self.progress(done, total)
                continue
            if not (i == 1 and first == "\n"):  # (a leading "\n" was typed by the bootstrap)
                self.io.type("\n", False)
            done += 1
            self.head_nonempty = True
            self.io.pause("glance")
            # Look at what the editor put on the new line by itself, keep what is useful.
            auto = self.read_head_line() or ""
            ind = _indent(line)
            if auto and not auto.strip(" \t") and self._same(auto, ind):
                start = len(ind)                     # auto-indent is exactly right
            else:
                start = _common_prefix(auto, line)   # keep the useful part, remove the rest
                if len(auto) > start:
                    self.log("debug", f"Editor pre-filled {auto!r}; adjusting")
                self._delete_back(len(auto) - start)
            self._type_rest(line[start:], True)
            self._fix_line(line)
            done += len(line)
            self.progress(min(done, total), total)

        return self.verify(text)

    def verify(self, text: str) -> bool:
        """Final check: the whole typed text, line by line, ignoring trailing spaces."""
        if not self._remove_junk():
            return False
        self.io.press("ctrl+shift+home")
        s = _norm(self.io.copy())
        self.io.press("right")
        if s is None:
            return False
        want = [ln.rstrip() for ln in (self.h0_line + text).split("\n")]
        have = [ln.rstrip() for ln in s.split("\n")]
        have = have[len(have) - len(want):] if len(have) >= len(want) else have
        # The first line may hold text from before the caret that we never saw in full (when the
        # text starts with a newline), so it only has to *end* with what we meant.
        same = (len(have) == len(want) and bool(want)
                and have[0].expandtabs(self.tab).endswith(want[0].expandtabs(self.tab))
                and all(self._same(a, b) for a, b in zip(have[1:], want[1:])))
        if same:
            self.log("ok", f"Code editor mode: verified, text matches ({self.fixes} corrections)")
        else:
            for n, (a, b) in enumerate(zip(have, want), 1):
                if not self._same(a, b):
                    self.log("warn", f"Code editor mode: line {n} differs: {a!r} vs {b!r}")
                    break
            else:
                self.log("warn", "Code editor mode: line count differs from the intended text")
        return same
