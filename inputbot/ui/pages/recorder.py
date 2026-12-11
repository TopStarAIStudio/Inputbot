from __future__ import annotations

import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QTableWidget, QTableWidgetItem, QHeaderView

from ...core import steps as S
from ...core.recorder import describe, events_to_steps
from ...core.scheduler import new_task
from ..widgets import Card, SliderRow, ToggleRow, button, label, spin, form_row
from .base import Page


class RecorderPage(Page):
    def __init__(self, app, main_hwnd_fn):
        super().__init__(app, "Macro recorder", "Record your real mouse clicks, drags, scrolls and typing, "
                                                "then replay them with human timing or save them as a task.")
        self.main_hwnd_fn = main_hwnd_fn
        self.st = app.page_state("recorder", {"mouse": True, "wheel": True, "keyboard": True, "timing": True,
                                              "speed": 1.0, "min_wait": 80})
        rec = app.recorder

        ctl = Card("Recording", "Clicks inside InputBot are ignored, so you can stop here or with the hotkey.",
                   "")
        self.rec_btn = button("Start recording", "Primary", "")
        self.rec_btn.setMinimumHeight(42)
        self.rec_btn.clicked.connect(self.toggle)
        ctl.add(self.rec_btn)
        info = QHBoxLayout()
        self.clock = label("00:00", "StatValue")
        info.addWidget(self.clock)
        info.addStretch(1)
        self.count = label("0 events", "Pill")
        info.addWidget(self.count)
        ctl.add(info)
        self.opt = {
            "mouse": ToggleRow("Mouse buttons", "Clicks, double-clicks and drags", self.st["mouse"]),
            "wheel": ToggleRow("Mouse wheel", "Vertical & horizontal scrolling", self.st["wheel"]),
            "keyboard": ToggleRow("Keyboard", "Text becomes human-typed text; shortcuts stay shortcuts",
                                  self.st["keyboard"]),
            "timing": ToggleRow("Keep pauses", "Insert waits for gaps between actions", self.st["timing"]),
        }
        for k, t in self.opt.items():
            t.toggled.connect(lambda v, k=k: self._set(k, v))
            ctl.add(t)
        self.speed = SliderRow("Playback speed of pauses", 0.25, 4, self.st["speed"], 0.25, "{:.2f}×")
        self.speed.changed.connect(lambda v: self._set("speed", v))
        ctl.add(self.speed)
        self.min_wait = spin(0, 5000, self.st["min_wait"], " ms")
        self.min_wait.valueChanged.connect(lambda v: self._set("min_wait", v))
        ctl.add(form_row("Ignore gaps shorter than", self.min_wait))
        ctl.body.addStretch(1)

        ev = Card("Captured events", "Raw input stream from the low-level hooks.", "")
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Time", "Event"])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setMinimumHeight(180)
        ev.add(self.table, 1)

        out = Card("Converted steps", "What will be replayed / saved.", "")
        self.steps_list = QListWidget()
        out.add(self.steps_list, 1)
        b = QHBoxLayout()
        self.play_btn = button("Play", None, "")
        self.play_btn.clicked.connect(self._play)
        self.save_btn = button("Save as task", "Primary", "")
        self.save_btn.clicked.connect(self._save_task)
        clear = button("", "Ghost", "", "Clear")
        clear.clicked.connect(self._clear)
        b.addWidget(self.play_btn)
        b.addWidget(self.save_btn, 1)
        b.addWidget(clear)
        out.add(b)

        self.flow(ctl, ev, out, min_width=330)
        self.root.addStretch(1)

        self._t0 = 0.0
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._update_clock)
        rec.recorded.connect(self._on_event)
        rec.state_changed.connect(self._on_state)
        self._converted: list[dict] = []

    def _set(self, k, v):
        self.st[k] = v
        self.app.save()
        if not self.app.recorder.active:
            self._convert()

    def toggle(self):
        rec = self.app.recorder
        if rec.active:
            rec.stop()
        else:
            self.table.setRowCount(0)
            self.steps_list.clear()
            self._t0 = time.perf_counter()
            rec.start({k: self.st[k] for k in ("mouse", "wheel", "keyboard")}, ignore_hwnd=self.main_hwnd_fn())

    def _on_state(self, active: bool):
        if active:
            self.rec_btn.setText("  Stop recording")
            self.rec_btn.setObjectName("Danger")
            self._tick.start(250)
            self.app.engine.log.emit("info", "● Recording started")
        else:
            self.rec_btn.setText("  Start recording")
            self.rec_btn.setObjectName("Primary")
            self._tick.stop()
            self._convert()
            self.app.engine.log.emit("info", f"Recording stopped · {len(self.app.recorder.events)} events")
        self.rec_btn.setStyle(self.rec_btn.style())

    def _update_clock(self):
        s = int(time.perf_counter() - self._t0)
        self.clock.setText(f"{s // 60:02d}:{s % 60:02d}")

    def _on_event(self, ev: dict):
        r = self.table.rowCount()
        if r > 3000:
            return
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(f"{ev['t'] - self._t0:7.2f}s"))
        self.table.setItem(r, 1, QTableWidgetItem(describe(ev)))
        self.table.scrollToBottom()
        self.count.setText(f"{len(self.app.recorder.events)} events")

    def _convert(self):
        evs = self.app.recorder.events
        self._converted = events_to_steps(evs, self.st["timing"], self.st["speed"], self.st["min_wait"])
        self.steps_list.clear()
        for i, s in enumerate(self._converted, 1):
            self.steps_list.addItem(f"{i:>2}.  {S.summary(s)}")

    def _play(self):
        if self._converted:
            self.app.engine.run_steps("Recorded macro", self._converted, 1, kind="macro")

    def _save_task(self):
        if not self._converted:
            return
        t = new_task(time.strftime("Recorded %b %d %H:%M"))
        t["steps"] = [dict(s) for s in self._converted]
        self.app.tasks.append(t)
        self.app.scheduler.reschedule(t)
        self.app.save()
        self.app.engine.log.emit("ok", f"Saved “{t['name']}” with {len(t['steps'])} steps — see Tasks")
        self.app.scheduler.changed.emit()
        if hasattr(self, "on_saved"):
            self.on_saved(t)

    def _clear(self):
        self.app.recorder.events = []
        self.table.setRowCount(0)
        self.steps_list.clear()
        self._converted = []
        self.count.setText("0 events")
        self.clock.setText("00:00")
