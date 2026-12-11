from __future__ import annotations

import random

from PySide6.QtCore import QTimer
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor, QTextOption
from PySide6.QtWidgets import (QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QPlainTextEdit, QProgressBar,
                               QApplication, QVBoxLayout)

from ...core import human
from ..widgets import Card, PointEdit, Segmented, SliderRow, ToggleRow, button, form_row, label, spin
from .base import Page

SAMPLE = ("Hi there! This text is typed {just like a human|like a real person|naturally} - with a varying "
          "rhythm, the occasional typo, and quick corrections.\nToday is {date}.")


def fmt_secs(s: float) -> str:
    s = int(round(s))
    return f"{s // 60}m {s % 60:02d}s" if s >= 60 else f"{s}s"


class TyperPage(Page):
    def __init__(self, app):
        super().__init__(app, "Human typer", "Types into any field with natural rhythm, speed swings, "
                                             "realistic typos and self-corrections.")
        self.state = app.page_state("typer", {"text": SAMPLE, "mode": "physical", "countdown": 3,
                                              "target": [600, 400], "editor": False, "tab_size": 4})
        self.job = None
        self._count = 0

        # ---------------- editor
        ed = Card("Text to type", "Supports spintax {a|b|c}, {date}, {time}, {datetime}, {rand:1-100}.", "")
        tools = QHBoxLayout()
        for tip, icon, fn in (("Open text file", "\uE8E5", self._load), ("Paste clipboard", "\uE77F", self._paste),
                              ("Clear", "\uE74D", lambda: self.editor.clear())):
            b = button("", "Ghost", icon, tip)
            b.clicked.connect(fn)
            tools.addWidget(b)
        tools.addStretch(1)
        ed.header.addLayout(tools)
        self.editor = QPlainTextEdit(self.state["text"])
        self.editor.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.editor.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.editor.setMinimumHeight(150)
        self.editor.textChanged.connect(self._text_changed)
        ed.add(self.editor, 1)
        self.counts = label("", "Faint", wrap=True)
        ed.add(self.counts)

        # ---------------- humanization profile
        pc = Card("Humanization", "Shape how the typing feels.", "")
        self.preset = QComboBox()
        self.preset.addItems(list(human.PRESETS) + ["Custom"])
        self.preset.currentTextChanged.connect(self._apply_preset)
        pc.add(form_row("Preset", self.preset))
        p = human.TypingProfile.from_dict(app.settings.get("typing_profile"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(22)
        grid.setVerticalSpacing(10)
        self.sliders = {
            "wpm": SliderRow("Speed", 10, 220, p.wpm, 1, "{:.0f} wpm"),
            "variance": SliderRow("Rhythm variance", 0, 0.9, p.variance, 0.01, "{:.2f}",
                                  "How uneven each keystroke interval is"),
            "burstiness": SliderRow("Fast / slow swings", 0, 1, p.burstiness, 0.01, "{:.0%}",
                                    "Speed drifts between fast bursts and slower phases"),
            "typo_rate": SliderRow("Typo rate", 0, 0.15, p.typo_rate, 0.005, "{:.1%}",
                                   "Chance per letter: neighbour key, double letter, skipped or swapped letters"),
            "fix_rate": SliderRow("Corrects mistakes", 0, 1, p.fix_rate, 0.01, "{:.0%}",
                                  "Share of typos noticed and fixed with backspace"),
            "notice_max": SliderRow("Notices typo after", 0, 6, p.notice_max, 1, "≤ {:.0f} chars"),
            "punct_pause": SliderRow("Pause after sentences", 0, 2, p.punct_pause, 0.05, "{:.2f}s"),
            "think_rate": SliderRow("Thinking pauses", 0, 0.15, p.think_rate, 0.005, "{:.1%}",
                                    "Chance of a longer pause between words"),
            "think_pause": SliderRow("Thinking pause length", 0.2, 5, p.think_pause, 0.1, "{:.1f}s"),
            "hold_ms": SliderRow("Key hold time", 20, 200, p.hold_ms, 1, "{:.0f} ms"),
        }
        for i, s in enumerate(self.sliders.values()):
            grid.addWidget(s, i, 0)
            s.changed.connect(self._profile_changed)
        pc.add(grid)
        self._match_preset()

        self.flow(ed, pc, min_width=430)

        # ---------------- run
        run = Card("Output", "Physical → focused field. Background → control at a picked point.", "")
        self.mode = Segmented([("physical", "Active window"), ("background", "Background control")],
                              self.state["mode"])
        self.mode.changed.connect(self._mode_changed)
        run.add(form_row("Delivery", self.mode))
        self.countdown = spin(0, 60, self.state["countdown"], " s")
        self.countdown.valueChanged.connect(lambda v: self._set("countdown", v))
        run.add(form_row("Countdown", self.countdown, "Time to click into the target field"))
        self.target = PointEdit(*self.state["target"])
        self.target.changed.connect(lambda x, y: self._set("target", [x, y]))
        self.target.picked.connect(lambda i: self.status.setText(f"Target: “{i['title']}” · {i['class']}"))
        self.target_row = form_row("Target control", self.target, "Pick the text field to type into")
        run.add(self.target_row)
        self.editor_mode = ToggleRow(
            "Code editor mode",
            "For VS Code, IDEs and smart editors: checks what the editor actually shows and fixes "
            "auto-inserted brackets, quotes, tags and indentation. Uses the clipboard "
            "(restored afterwards); not for terminals.", self.state["editor"])
        self.editor_mode.toggled.connect(self._editor_changed)
        run.add(self.editor_mode)
        self.tab_size = spin(1, 8, self.state["tab_size"], " spaces")
        self.tab_size.valueChanged.connect(lambda v: self._set("tab_size", v))
        self.tab_row = form_row("Editor tab size", self.tab_size, "So a Tab and spaces count as the same indent")
        run.add(self.tab_row)
        run.body.addStretch(1)
        btns = QHBoxLayout()
        self.start_btn = button("Start typing", "Primary", "")
        self.start_btn.clicked.connect(self.start)
        self.stop_btn = button("Stop", "Danger", "")
        self.stop_btn.clicked.connect(self.stop)
        self.stop_btn.setEnabled(False)
        btns.addWidget(self.start_btn, 2)
        btns.addWidget(self.stop_btn, 1)
        run.add(btns)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        run.add(self.progress)
        self.status = label("Ready.", "Muted", wrap=True)
        run.add(self.status)

        # ---------------- preview
        pv = Card("Live preview", "Simulates the keystroke plan in-app only.",
                  "")
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.preview.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.preview.setMinimumHeight(110)
        pv.add(self.preview, 1)
        pr = QHBoxLayout()
        self.pv_speed = QComboBox()
        self.pv_speed.addItems(["1× real time", "2×", "4×"])
        self.pv_btn = button("Simulate", None, "")
        self.pv_btn.clicked.connect(self._toggle_preview)
        self.pv_info = label("", "Faint", wrap=True)
        pr.addWidget(self.pv_btn)
        pr.addWidget(self.pv_speed)
        pr.addWidget(self.pv_info, 1)
        pv.add(pr)
        self.flow(run, pv, min_width=430)
        self.root.addStretch(1)

        self._pv_ops: list[human.Op] = []
        self._pv_i = 0
        self._pv_timer = QTimer(self)
        self._pv_timer.setSingleShot(True)
        self._pv_timer.timeout.connect(self._pv_step)
        self._cd_timer = QTimer(self)
        self._cd_timer.timeout.connect(self._cd_tick)

        app.engine.progress.connect(self._on_progress)
        app.engine.job_finished.connect(self._on_finished)
        self._mode_changed(self.state["mode"])
        self._text_changed()

    # ------------------------------------------------------------------ state
    def _set(self, k, v):
        self.state[k] = v
        self.app.save()

    def profile(self) -> human.TypingProfile:
        return human.TypingProfile.from_dict({k: s.value() for k, s in self.sliders.items()})

    def _profile_changed(self, *_):
        self.app.settings["typing_profile"] = self.profile().to_dict()
        self.app.save()
        self._match_preset()
        self._text_changed()

    def _match_preset(self):
        cur = self.profile().to_dict()
        name = "Custom"
        for n, p in human.PRESETS.items():
            if all(abs(float(cur[k]) - float(v)) < 1e-3 for k, v in p.to_dict().items()):
                name = n
                break
        self.preset.blockSignals(True)
        self.preset.setCurrentText(name)
        self.preset.blockSignals(False)

    def _apply_preset(self, name: str):
        p = human.PRESETS.get(name)
        if not p:
            return
        for k, s in self.sliders.items():
            s.blockSignals(True)
            s.setValue(getattr(p, k))
            s.blockSignals(False)
        self._profile_changed()

    def _mode_changed(self, mode: str):
        self._set("mode", mode)
        self.target_row.setEnabled(mode == "background")
        self.countdown.setEnabled(mode == "physical")
        self.editor_mode.setEnabled(mode == "physical")
        self._editor_changed(self.state["editor"], save=False)

    def _editor_changed(self, on: bool, save: bool = True):
        if save:
            self._set("editor", on)
        self.tab_row.setVisible(on and self.mode.value() == "physical")

    def _text_changed(self):
        text = self.editor.toPlainText()
        self.state["text"] = text
        self.app.save()
        ops = human.plan_typing(human.expand_text(text, random.Random(1)), self.profile(), random.Random(1))
        words = len(text.split())
        self.counts.setText(f"{len(text):,} characters · {words:,} words · ≈ {fmt_secs(human.plan_duration(ops))} "
                            f"to type with the current profile")

    def _load(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open text", "", "Text files (*.txt *.md *.csv);;All files (*)")
        if path:
            with open(path, encoding="utf-8", errors="replace") as f:
                self.editor.setPlainText(f.read())

    def _paste(self):
        self.editor.insertPlainText(QApplication.clipboard().text())

    # ------------------------------------------------------------------ run
    def running(self) -> bool:
        return self.job is not None or self._cd_timer.isActive()

    def start(self, immediate: bool = False):
        if self.running():
            return
        text = self.editor.toPlainText()
        if not text.strip():
            self.status.setText("Nothing to type.")
            return
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.progress.setValue(0)
        if self.mode.value() == "physical" and not immediate and self.countdown.value() > 0:
            self._count = self.countdown.value()
            self.status.setText(f"Click into the target field — typing starts in {self._count}s…")
            self._cd_timer.start(1000)
        else:
            self._launch()

    def _cd_tick(self):
        self._count -= 1
        if self._count <= 0:
            self._cd_timer.stop()
            self._launch()
        else:
            self.status.setText(f"Click into the target field — typing starts in {self._count}s…")

    def _launch(self):
        text, prof, mode = self.editor.toPlainText(), self.profile(), self.mode.value()
        target = self.target.point()
        eng = self.app.engine
        self.status.setText("Typing…")
        editor, tab = self.state["editor"], self.tab_size.value()
        self.job = eng.start_job("Human typer", lambda ctx: eng.type_text(ctx, text, prof, mode, target,
                                                                         editor=editor, tab_size=tab), "typer")

    def stop(self):
        if self._cd_timer.isActive():
            self._cd_timer.stop()
            self._reset("Cancelled.")
        if self.job:
            self.app.engine.stop_job(self.job.id)

    def toggle_hotkey(self):
        if self.running():
            self.stop()
        else:
            self.start(immediate=True)

    def _on_progress(self, job_id, done, total):
        if self.job and job_id == self.job.id and total:
            self.progress.setValue(int(done * 100 / total))

    def _on_finished(self, job_id, status):
        if self.job and job_id == self.job.id:
            self.job = None
            self._reset({"done": "Done ✓", "stopped": "Stopped.", "error": "Error — see Activity log."}.get(status, status))
            if status == "done":
                self.progress.setValue(100)

    def _reset(self, msg):
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.status.setText(msg)

    # ------------------------------------------------------------------ preview
    def _toggle_preview(self):
        if self._pv_timer.isActive() or self._pv_ops:
            self._pv_timer.stop()
            self._pv_ops = []
            self.pv_btn.setText("  Simulate")
            return
        text = human.expand_text(self.editor.toPlainText()).replace("\r", "")
        self._pv_ops = human.plan_typing(text, self.profile())
        self._pv_i = 0
        self._typos = sum(1 for o in self._pv_ops if o.kind == "back")
        self.preview.clear()
        self.pv_btn.setText("  Stop")
        self._pv_schedule()

    def _pv_schedule(self):
        if self._pv_i >= len(self._pv_ops):
            self._pv_ops = []
            self.pv_btn.setText("  Simulate")
            self.pv_info.setText(f"Finished · {self._typos} backspaces used for corrections")
            return
        op = self._pv_ops[self._pv_i]
        factor = (1, 2, 4)[self.pv_speed.currentIndex()]
        self._pv_timer.start(int((op.delay + op.hold) * 1000 / factor))

    def _pv_step(self):
        op = self._pv_ops[self._pv_i]
        c = self.preview.textCursor()
        c.movePosition(QTextCursor.End)
        if op.kind == "char":
            c.insertText(op.ch)
        elif op.kind == "back":
            c.deletePreviousChar()
        self.preview.setTextCursor(c)
        self._pv_i += 1
        self.pv_info.setText(f"{self._pv_i}/{len(self._pv_ops)} keystrokes")
        self._pv_schedule()
