from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QListWidget, QListWidgetItem, QVBoxLayout, QWidget, QFrame

from ..widgets import Card, StatTile, button, glyph, glyph_css, label
from .base import Page

HOTKEY_LABELS = {"panic": "Emergency stop everything", "clicker": "Start / stop auto-clicker",
                 "typer": "Type now into active window / stop", "recorder": "Start / stop macro recorder",
                 "pick": "Log cursor position & color"}


class DashboardPage(Page):
    def __init__(self, app, navigate):
        super().__init__(app, "Dashboard", "Human-grade keyboard & mouse automation for Windows.")
        self.navigate = navigate

        hero = QFrame()
        hero.setObjectName("Hero")
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(18, 16, 18, 16)
        col = QVBoxLayout()
        col.setSpacing(6)
        t = label("Automate like a human.", "H1")
        t.setStyleSheet("font-size: 20px; color: white;")
        col.addWidget(t)
        sub = label("Natural typing rhythm with real mistakes and corrections, curved mouse paths, "
                    "scheduled clicks, scrolls and shortcuts — delivered as genuine OS input.", wrap=True)
        sub.setStyleSheet("color: rgba(255,255,255,0.85); font-size: 12px;")
        col.addWidget(sub)
        btns = QGridLayout()
        btns.setSpacing(8)
        for n, (text, icon, page) in enumerate((("Type", "\uE765", 1), ("Click & scroll", "\uE962", 2),
                                                ("New task", "\uE710", 3), ("Record", "\uE7C8", 4))):
            b = button(text, "HeroBtn", icon)
            b.clicked.connect(lambda _=False, p=page: self.navigate(p))
            btns.addWidget(b, n // 2, n % 2)
        col.addSpacing(8)
        col.addLayout(btns)
        hl.addLayout(col, 1)
        self.root.addWidget(hero)

        grid = QGridLayout()
        grid.setSpacing(10)
        self.tiles = {
            "clicks": StatTile("Clicks", "", "#7C5CFF"),
            "keys": StatTile("Keystrokes", "", "#22D3EE"),
            "scrolls": StatTile("Scroll notches", "", "#2EE59D"),
            "actions": StatTile("Task steps run", "", "#FFB547"),
        }
        for i, tile in enumerate(self.tiles.values()):
            grid.addWidget(tile, i // 2, i % 2)
        self.root.addLayout(grid)

        self.jobs_card = Card("Running now", "Live jobs. Stop them individually or hit the panic hotkey.", "")
        self.jobs = QListWidget()
        self.jobs.setMinimumHeight(90)
        self.jobs_card.add(self.jobs)
        self.empty_jobs = label("Nothing running. Everything is idle.", "Faint")
        self.jobs_card.add(self.empty_jobs)

        self.sched_card = Card("Upcoming schedule", "Next trigger time of every enabled task.", "")
        self.sched = QListWidget()
        self.sched.setWordWrap(True)
        self.sched.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sched.setMinimumHeight(90)
        self.sched_card.add(self.sched)

        hk = Card("Global hotkeys", "Work from any application. Change them in Settings.", "")
        self.hk_rows = QVBoxLayout()
        hk.add(self.hk_rows)
        tip = label("Failsafe: slam the mouse into the top-left screen corner to abort all jobs.", "Faint",
                    wrap=True)
        hk.add(tip)

        self.flow(self.jobs_card, self.sched_card, hk, min_width=300)
        self.root.addStretch(1)

        app.engine.stats_changed.connect(self._stats)
        app.engine.jobs_changed.connect(self._jobs)
        app.scheduler.changed.connect(self._schedule)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._schedule)
        self._timer.start(1000)
        self.refresh_hotkeys()
        self._stats()
        self._jobs()
        self._schedule()

    def refresh_hotkeys(self):
        while self.hk_rows.count():
            item = self.hk_rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for name, desc in HOTKEY_LABELS.items():
            combo = self.app.settings["hotkeys"].get(name, "")
            r = QWidget()
            lay = QHBoxLayout(r)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.addWidget(label(desc, "Muted"), 1)
            lay.addWidget(label(combo.upper() or "—", "Kbd"))
            self.hk_rows.addWidget(r)

    def _stats(self):
        for k, tile in self.tiles.items():
            tile.set(self.app.engine.stats[k])

    def _jobs(self):
        self.jobs.clear()
        jobs = self.app.engine.running()
        self.empty_jobs.setVisible(not jobs)
        for job in jobs:
            item = QListWidgetItem()
            w = QWidget()
            lay = QHBoxLayout(w)
            lay.setContentsMargins(4, 0, 4, 0)
            lay.addWidget(glyph("", 14, "accent"))
            lay.addWidget(label(job.name), 1)
            lay.addWidget(label(time.strftime("since %H:%M:%S", time.localtime(job.started)), "Faint"))
            stop = button("", "Ghost", "", "Stop this job")
            stop.clicked.connect(lambda _=False, j=job.id: self.app.engine.stop_job(j))
            lay.addWidget(stop)
            item.setSizeHint(w.sizeHint())
            self.jobs.addItem(item)
            self.jobs.setItemWidget(item, w)

    def _schedule(self):
        self.sched.clear()
        now = time.time()
        rows = []
        for t in self.app.tasks:
            nxt = self.app.scheduler.next_run(t["id"])
            if t.get("enabled") and nxt:
                rows.append((nxt, t["name"]))
        rows.sort()
        if not rows:
            it = QListWidgetItem("No scheduled tasks. Enable a schedule on the Tasks page.")
            it.setFlags(Qt.NoItemFlags)
            self.sched.addItem(it)
        for nxt, name in rows[:20]:
            d = max(0, int(nxt - now))
            eta = f"{d // 3600}h {d % 3600 // 60}m" if d >= 3600 else f"{d // 60}m {d % 60:02d}s"
            self.sched.addItem(QListWidgetItem(f"{name}   ·   in {eta}   ·   {time.strftime('%a %H:%M:%S', time.localtime(nxt))}"))
