from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from ..widgets import label


class Page(QWidget):
    def __init__(self, app, title: str, subtitle: str, scroll: bool = True):
        super().__init__()
        self.app = app
        self._flows: list[list] = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QWidget()
        inner.setObjectName("Page")
        self.root = QVBoxLayout(inner)
        self.root.setContentsMargins(14, 14, 14, 18)
        self.root.setSpacing(12)

        head_w = QWidget()
        head_w.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        head = QVBoxLayout(head_w)
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(6)
        # title lives in the app bar (phone style); pages only show the subtitle
        self.title = title
        head.addWidget(label(subtitle, "Faint", wrap=True))
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        head.addLayout(self.actions)
        self.root.addWidget(head_w)

        if scroll:
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.NoFrame)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            area.setWidget(inner)
            outer.addWidget(area)
        else:
            outer.addWidget(inner)

    def flow(self, *widgets, min_width: int = 380) -> QGridLayout:
        """Responsive row: as many columns as fit, wrapping onto new rows when narrow."""
        grid = QGridLayout()
        grid.setSpacing(12)
        self.root.addLayout(grid)
        self._flows.append([grid, widgets, min_width, 0])
        self._reflow()
        return grid

    def _reflow(self):
        avail = max(1, self.width() - 28)
        for f in self._flows:
            grid, ws, mw, cur = f
            cols = max(1, min(len(ws), avail // mw))
            if cols == cur:
                continue
            f[3] = cols
            for w in ws:
                grid.removeWidget(w)
            for i, w in enumerate(ws):
                grid.addWidget(w, i // cols, i % cols)
            for c in range(len(ws)):
                grid.setColumnStretch(c, 1 if c < cols else 0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._reflow()

    def row(self, *widgets, stretches=None, spacing: int = 12) -> QHBoxLayout:
        lay = QHBoxLayout()
        lay.setSpacing(spacing)
        for i, w in enumerate(widgets):
            s = stretches[i] if stretches else 1
            if isinstance(w, QWidget):
                lay.addWidget(w, s)
            else:
                lay.addLayout(w, s)
        self.root.addLayout(lay)
        return lay
