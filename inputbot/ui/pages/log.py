from __future__ import annotations

import html
import time

from PySide6.QtWidgets import QApplication, QComboBox, QTextEdit

from .. import theme
from ..widgets import Card, button
from .base import Page

COLORS = {"info": "#8A90A6", "ok": "#2EE59D", "warn": "#FFB547", "error": "#FF5C7A", "debug": "#5B6177"}
LEVELS = {"All": None, "Info": {"info", "ok", "warn", "error"}, "Warnings & errors": {"warn", "error"},
          "Errors": {"error"}, "Debug": {"debug", "error"}}


class LogPage(Page):
    def __init__(self, app):
        super().__init__(app, "Activity", "Everything InputBot did, as it happened.", scroll=False)
        self.lines: list[tuple[str, str, str]] = []
        self.filter = QComboBox()
        self.filter.addItems(list(LEVELS))
        self.filter.setCurrentText("Info")
        self.filter.currentTextChanged.connect(self._rerender)
        copy = button("Copy", None, "")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(
            "\n".join(f"{t} [{lvl}] {m}" for t, lvl, m in self.lines)))
        clear = button("Clear", None, "")
        clear.clicked.connect(self._clear)
        for w in (self.filter, copy, clear):
            self.actions.addWidget(w)
        card = Card()
        self.view = QTextEdit()
        self.view.setReadOnly(True)
        self.view.document().setMaximumBlockCount(3000)
        self.view.setStyleSheet(f"font-family: {theme.css_fonts(theme.MONO_FONTS)}; font-size: 12px; border: none;"
                                "background: transparent;")
        card.add(self.view, 1)
        self.root.addWidget(card, 1)
        app.engine.log.connect(self.add)

    def add(self, level: str, msg: str):
        t = time.strftime("%H:%M:%S")
        self.lines.append((t, level, msg))
        self.lines = self.lines[-3000:]
        allowed = LEVELS[self.filter.currentText()]
        if allowed is None or level in allowed:
            self.view.append(self._fmt(t, level, msg))

    def _fmt(self, t, level, msg):
        c = COLORS.get(level, "#8A90A6")
        body = html.escape(msg).replace("\n", "<br>")
        return (f"<span style='color:#5B6177'>{t}</span>&nbsp;&nbsp;"
                f"<span style='color:{c}; font-weight:600'>{level.upper():<5}</span>&nbsp;&nbsp;{body}")

    def _rerender(self):
        self.view.clear()
        allowed = LEVELS[self.filter.currentText()]
        for t, lvl, m in self.lines:
            if allowed is None or lvl in allowed:
                self.view.append(self._fmt(t, lvl, m))

    def _clear(self):
        self.lines.clear()
        self.view.clear()
