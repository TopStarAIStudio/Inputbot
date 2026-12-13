from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit

from ...core.osinput import backend as w
from ...core.steps import BUTTONS, MODES, MODES_NO_FLASH
from ..widgets import Card, PointEdit, Segmented, ToggleRow, button, form_row, label, spin
from .base import Page


def combo(options, value) -> QComboBox:
    c = QComboBox()
    for key, text in options:
        c.addItem(text, key)
    i = c.findData(value)
    c.setCurrentIndex(max(0, i))
    return c


class RepeaterCard(Card):
    """Shared plumbing: interval + jitter + count + start/stop + live counter."""

    def __init__(self, page, key: str, title: str, subtitle: str, icon: str, defaults: dict):
        super().__init__(title, subtitle, icon)
        self.page, self.app = page, page.app
        self.key = key
        self.st = self.app.page_state(key, defaults)
        self.job = None
        self.pill = label("Idle", "Pill")
        self.header.addWidget(self.pill, 0, Qt.AlignTop)

    def timing_rows(self):
        self.interval = spin(1, 86_400_000, self.st["interval"], " ms")
        self.jitter = spin(0, 100, self.st["jitter"], " %")
        self.count = spin(0, 10_000_000, self.st["count"])
        self.count.setSpecialValueText("∞ until stopped")
        r = QHBoxLayout()
        r.addWidget(self.interval, 2)
        r.addWidget(label("±"))
        r.addWidget(self.jitter, 1)
        from PySide6.QtWidgets import QWidget
        holder = QWidget()
        r.setContentsMargins(0, 0, 0, 0)
        holder.setLayout(r)
        self.add(form_row("Interval", holder, "± random jitter"))
        self.add(form_row("Repeat", self.count, "0 = run until stopped"))
        self.rate = label("", "Faint")
        self.add(self.rate)
        for s in (self.interval, self.jitter, self.count):
            s.valueChanged.connect(self._sync)

    def target_rows(self, allow_cursor: bool = True):
        self.target = Segmented([("cursor", "At cursor"), ("point", "Fixed point")],
                                self.st["target"]) if allow_cursor else None
        if self.target:
            self.target.changed.connect(self._sync)
            self.add(form_row("Target", self.target))
        self.point = PointEdit(*self.st["point"])
        self.point.changed.connect(self._sync)
        self.point_row = form_row("Point", self.point)
        self.add(self.point_row)

    def buttons(self):
        self.body.addStretch(1)
        b = QHBoxLayout()
        self.start_btn = button("Start", "Primary", "")
        self.start_btn.clicked.connect(self.toggle)
        b.addWidget(self.start_btn)
        self.add(b)

    def _sync(self, *_):
        self.st.update(self.read())
        ms = max(1, self.interval.value())
        self.rate.setText(f"≈ {1000 / ms:.2f} per second" if ms < 1000 else f"every {ms / 1000:.2f} s")
        if hasattr(self, "point_row"):
            uses_point = self.target is None or self.target.value() == "point" or self.needs_point()
            self.point_row.setEnabled(uses_point)
        self.app.save()

    def needs_point(self) -> bool:
        return False

    def read(self) -> dict:
        d = {"interval": self.interval.value(), "jitter": self.jitter.value(), "count": self.count.value()}
        if hasattr(self, "point"):
            d["point"] = list(self.point.point())
        if getattr(self, "target", None):
            d["target"] = self.target.value()
        return d

    def toggle(self):
        if self.job:
            self.app.engine.stop_job(self.job.id)
            return
        self._sync()
        st = dict(self.st)
        eng = self.app.engine
        action = self.make_action(st)
        n_max = st["count"]

        def fn(ctx):
            n = 0
            while n_max == 0 or n < n_max:
                action(ctx)
                n += 1
                eng.progress.emit(ctx.job.id, n, n_max)
                if n_max and n >= n_max:
                    break
                j = st["jitter"] / 100
                ctx.sleep(st["interval"] * eng.rng.uniform(1 - j, 1 + j) / 1000)

        self.job = eng.start_job(self.title_text(), fn, self.key)
        self.start_btn.setText("  Stop")
        self.start_btn.setObjectName("Danger")
        self.start_btn.setStyle(self.start_btn.style())
        self.pill.setText("Running")
        self.pill.setObjectName("PillOk")
        self.pill.setStyle(self.pill.style())

    def on_progress(self, job_id, done, total):
        if self.job and job_id == self.job.id:
            self.pill.setText(f"{done:,}" + (f" / {total:,}" if total else ""))

    def on_finished(self, job_id, _status):
        if self.job and job_id == self.job.id:
            self.job = None
            self.start_btn.setText("  Start")
            self.start_btn.setObjectName("Primary")
            self.start_btn.setStyle(self.start_btn.style())
            self.pill.setObjectName("Pill")
            self.pill.setText("Idle")
            self.pill.setStyle(self.pill.style())

    def title_text(self) -> str:
        return self.key


class ClickCard(RepeaterCard):
    def __init__(self, page):
        super().__init__(page, "clicker", "Auto clicker", "Interval clicking at the cursor or a fixed point.",
                         "", {"interval": 500, "jitter": 15, "count": 0, "target": "cursor",
                                    "point": [600, 400], "button": "left", "clicks": 1, "mode": "physical",
                                    "offset": 3, "human": True})
        self.target_rows()
        self.btn = combo(BUTTONS, self.st["button"])
        self.kind = combo([(1, "Single"), (2, "Double"), (3, "Triple")], self.st["clicks"])
        r = QHBoxLayout()
        r.addWidget(self.btn)
        r.addWidget(self.kind)
        from PySide6.QtWidgets import QWidget
        h = QWidget()
        r.setContentsMargins(0, 0, 0, 0)
        h.setLayout(r)
        self.add(form_row("Button", h))
        self.mode = combo(MODES, self.st["mode"])
        self.add(form_row("Delivery", self.mode, "Stealth flash leaves your cursor in place"))
        self.offset = spin(0, 200, self.st["offset"], " px")
        self.add(form_row("Random offset", self.offset, "Avoid hitting the same pixel"))
        self.human = ToggleRow("Human-like movement to point", "Curved, eased path with slight overshoot",
                               self.st["human"])
        self.add(self.human)
        self.timing_rows()
        self.buttons()
        for c in (self.btn, self.kind, self.mode):
            c.currentIndexChanged.connect(self._sync)
        self.offset.valueChanged.connect(self._sync)
        self.human.toggled.connect(self._sync)
        self._sync()

    def read(self):
        d = super().read()
        d.update(button=self.btn.currentData(), clicks=self.kind.currentData(), mode=self.mode.currentData(),
                 offset=self.offset.value(), human=self.human.isChecked())
        return d

    def needs_point(self):
        return self.mode.currentData() == "background" if hasattr(self, "mode") else False

    def title_text(self):
        return "Auto clicker"

    def make_action(self, st):
        eng = self.app.engine
        at_cursor = st["target"] == "cursor"

        def act(ctx):
            if at_cursor:
                if st["mode"] == "background":
                    x, y = w.get_cursor_pos()
                    eng.click(ctx, x, y, st["button"], st["clicks"], "background", 0)
                else:
                    eng.click(ctx, None, None, st["button"], st["clicks"], "physical")
            else:
                eng.click(ctx, *st["point"], st["button"], st["clicks"], st["mode"], st["offset"], st["human"])
        return act


class ScrollCard(RepeaterCard):
    def __init__(self, page):
        super().__init__(page, "scroller", "Auto scroller", "Periodic smooth scrolling, e.g. for feeds or long pages.",
                         "", {"interval": 1500, "jitter": 30, "count": 0, "target": "cursor",
                                    "point": [600, 400], "direction": "down", "amount": 3, "smooth": True,
                                    "mode": "physical"})
        self.target_rows()
        self.direction = combo([("down", "Down"), ("up", "Up"), ("left", "Left"), ("right", "Right")],
                               self.st["direction"])
        self.add(form_row("Direction", self.direction))
        self.amount = spin(1, 100, self.st["amount"], " notches")
        self.add(form_row("Per tick", self.amount))
        self.mode = combo(MODES_NO_FLASH, self.st["mode"])
        self.add(form_row("Delivery", self.mode))
        self.smooth = ToggleRow("Smooth, human-paced wheel", "Splits notches into small flicks", self.st["smooth"])
        self.add(self.smooth)
        self.timing_rows()
        self.buttons()
        for c in (self.direction, self.mode):
            c.currentIndexChanged.connect(self._sync)
        self.amount.valueChanged.connect(self._sync)
        self.smooth.toggled.connect(self._sync)
        self._sync()

    def read(self):
        d = super().read()
        d.update(direction=self.direction.currentData(), amount=self.amount.value(), mode=self.mode.currentData(),
                 smooth=self.smooth.isChecked())
        return d

    def needs_point(self):
        return self.mode.currentData() == "background" if hasattr(self, "mode") else False

    def title_text(self):
        return "Auto scroller"

    def make_action(self, st):
        eng = self.app.engine

        def act(ctx):
            if st["target"] == "cursor":
                x, y = (w.get_cursor_pos() if st["mode"] == "background" else (None, None))
            else:
                x, y = st["point"]
            eng.scroll(ctx, x, y, st["direction"], st["amount"], st["smooth"], st["mode"])
        return act


class KeyCard(RepeaterCard):
    def __init__(self, page):
        super().__init__(page, "keyrepeat", "Key repeater", "Press a key or shortcut on a schedule.", "",
                         {"interval": 2000, "jitter": 20, "count": 0, "keys": "space", "hold": 60,
                          "mode": "physical", "point": [600, 400], "target": "point"})
        self.keys = QLineEdit(self.st["keys"])
        self.keys.setPlaceholderText("e.g. space, f5, ctrl+s, alt+tab")
        self.add(form_row("Keys", self.keys, "Combine with +"))
        self.hold = spin(0, 10000, self.st["hold"], " ms")
        self.add(form_row("Hold", self.hold))
        self.mode = combo(MODES_NO_FLASH, self.st["mode"])
        self.add(form_row("Delivery", self.mode, "Background → control at point"))
        self.target = None
        self.point = PointEdit(*self.st["point"])
        self.point.changed.connect(self._sync)
        self.point_row = form_row("Background target", self.point)
        self.add(self.point_row)
        self.timing_rows()
        self.buttons()
        self.keys.textChanged.connect(self._sync)
        self.hold.valueChanged.connect(self._sync)
        self.mode.currentIndexChanged.connect(self._sync)
        self._sync()

    def _sync(self, *_):
        super()._sync()
        if hasattr(self, "mode"):
            self.point_row.setEnabled(self.mode.currentData() == "background")
        try:
            w.parse_combo(self.keys.text())
            self.keys.setStyleSheet("")
        except ValueError:
            self.keys.setStyleSheet("border-color: #FF5C7A;")

    def read(self):
        d = super().read()
        d.update(keys=self.keys.text().strip(), hold=self.hold.value(), mode=self.mode.currentData())
        return d

    def title_text(self):
        return f"Key repeater ({self.st['keys']})"

    def make_action(self, st):
        eng = self.app.engine
        w.parse_combo(st["keys"])  # validate early
        return lambda ctx: eng.press_combo(ctx, st["keys"], st["hold"], st["mode"], tuple(st["point"]))

    def toggle(self):
        try:
            super().toggle()
        except ValueError as e:
            self.app.engine.log.emit("error", f"Key repeater: {e}")


class ClickerPage(Page):
    def __init__(self, app):
        super().__init__(app, "Clicker & scroller", "Repeating clicks, scrolls and key presses with randomised, "
                                                    "human timing. Each runs independently.")
        self.click = ClickCard(self)
        self.scroll = ScrollCard(self)
        self.keys = KeyCard(self)
        self.flow(self.click, self.scroll, self.keys, min_width=330)
        self.root.addStretch(1)
        for c in (self.click, self.scroll, self.keys):
            app.engine.progress.connect(c.on_progress)
            app.engine.job_finished.connect(c.on_finished)
