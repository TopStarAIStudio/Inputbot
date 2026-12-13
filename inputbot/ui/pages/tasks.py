from __future__ import annotations

import copy
import datetime as dt
import json
import sys
import time

from PySide6.QtCore import QDateTime, Qt, QTimer
from PySide6.QtGui import QTextOption
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateTimeEdit, QDialog, QDoubleSpinBox, QFileDialog,
                               QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMenu, QPlainTextEdit,
                               QProgressBar, QSizePolicy, QSpinBox, QStackedWidget, QVBoxLayout, QWidget, QMessageBox)

from ...core import steps as S
from ...core.scheduler import DAYS, new_task, normalize_task
from ..widgets import (Card, ColorEdit, PointEdit, Segmented, ToggleRow, button, form_row, glyph, label, spin)
from .base import Page


# ============================================================================ step dialog
class StepDialog(QDialog):
    def __init__(self, parent, step: dict):
        super().__init__(parent)
        self.step = S.normalize(copy.deepcopy(step))
        schema = S.SCHEMAS[self.step["type"]]
        self.setWindowTitle(f"Edit step · {schema['label']}")
        self.setMinimumWidth(360)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(glyph(schema["glyph"], 22, "accent"))
        head.addWidget(label(schema["label"], "H2"), 1)
        lay.addLayout(head)
        self.widgets: dict[str, QWidget] = {}
        self.rows: dict[str, QWidget] = {}
        for key, kind, title, _default, extra in schema["fields"]:
            v = self.step.get(key)
            if kind == "point":
                wdg = PointEdit(*v)
                wdg.picked.connect(self._on_pick)
            elif kind == "int":
                wdg = QSpinBox()
                wdg.setRange(*extra)
                wdg.setValue(int(v))
            elif kind == "float":
                wdg = QDoubleSpinBox()
                wdg.setRange(*extra)
                wdg.setDecimals(1)
                wdg.setValue(float(v))
            elif kind == "choice":
                wdg = QComboBox()
                for k, t in extra:
                    wdg.addItem(t, k)
                wdg.setCurrentIndex(max(0, wdg.findData(v)))
                wdg.currentIndexChanged.connect(self._rules)
            elif kind == "bool":
                wdg = QCheckBox()
                wdg.setChecked(bool(v))
                wdg.toggled.connect(self._rules)
            elif kind == "color":
                wdg = ColorEdit(v)
            elif kind == "multiline":
                wdg = QPlainTextEdit(v)
                wdg.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
                wdg.setMinimumHeight(110)
            else:
                wdg = QLineEdit(str(v))
                if key == "title":
                    holder = QWidget()
                    hl = QHBoxLayout(holder)
                    hl.setContentsMargins(0, 0, 0, 0)
                    hl.addWidget(wdg, 1)
                    pick = button("Pick", None, "", "Click a window to use its title")
                    pick.clicked.connect(self._pick_window)
                    hl.addWidget(pick)
                    self.widgets[key] = wdg
                    row = form_row(title, holder)
                    self.rows[key] = row
                    lay.addWidget(row)
                    continue
            self.widgets[key] = wdg
            if kind == "multiline":
                row = QWidget()
                rl = QVBoxLayout(row)
                rl.setContentsMargins(0, 0, 0, 0)
                rl.addWidget(label(title))
                rl.addWidget(wdg)
            else:
                row = form_row(title, wdg)
            self.rows[key] = row
            lay.addWidget(row)
        self.err = label("", "Faint", wrap=True)
        lay.addWidget(self.err)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = button("Cancel")
        cancel.clicked.connect(self.reject)
        ok = button("Save step", "Primary", "")
        ok.clicked.connect(self._accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        lay.addLayout(btns)
        self._rules()

    def _rules(self, *_):
        t = self.step["type"]
        mode = self.widgets.get("mode")
        if t in ("type", "key") and "point" in self.rows:
            self.rows["point"].setEnabled(mode is not None and mode.currentData() == "background")
        if t in ("click", "scroll"):
            self.rows["point"].setEnabled(not self.widgets["use_cursor"].isChecked())

    def _on_pick(self, info: dict):
        if "color" in self.widgets:
            self.widgets["color"].setValue(info["color"])
        self.err.setText(f"Picked window: “{info['title']}”  ·  control: {info['class']}  ·  color {info['color']}")

    def _pick_window(self):
        from ..picker import pick_point
        pick_point(self, lambda info: self.widgets["title"].setText(info["title"]))

    def _accept(self):
        for key, kind, _t, _d, _e in S.SCHEMAS[self.step["type"]]["fields"]:
            wdg = self.widgets[key]
            if kind == "point":
                self.step[key] = list(wdg.point())
            elif kind in ("int", "float"):
                self.step[key] = wdg.value()
            elif kind == "choice":
                self.step[key] = wdg.currentData()
            elif kind == "bool":
                self.step[key] = wdg.isChecked()
            elif kind == "color":
                self.step[key] = wdg.value()
            elif kind == "multiline":
                self.step[key] = wdg.toPlainText()
            else:
                self.step[key] = wdg.text().strip()
        if self.step["type"] == "key":
            from ...core.osinput import backend as w
            try:
                w.parse_combo(self.step["keys"])
            except ValueError as e:
                self.err.setText(f"⚠ {e}")
                return
        if self.step["type"] == "wait" and self.step["max"] < self.step["min"]:
            self.step["max"] = self.step["min"]
        self.accept()


# ============================================================================ tasks page
class TasksPage(Page):
    def __init__(self, app):
        super().__init__(app, "Tasks & schedules", "Chain clicks, scrolls, typing, shortcuts and waits — then "
                                                   "run them on demand, on an interval, daily, or once.")
        self.task: dict | None = None
        self._loading = False

        for text, icon, fn in (("Import", "", self._import), ("Export", "", self._export)):
            b = button(text, None, icon)
            b.clicked.connect(fn)
            self.actions.addWidget(b)

        # ---------------- task list
        left = Card("Your tasks", None, "")
        self.list = QListWidget()
        self.list.setMinimumHeight(60)
        self.list.setMaximumHeight(150)
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.currentRowChanged.connect(self._select)
        left.add(self.list, 1)
        lb = QHBoxLayout()
        for text, icon, fn, obj in (("New", "", self._new, "Primary"), ("", "", self._dup, None),
                                    ("", "", self._delete, None)):
            b = button(text, obj, icon)
            b.clicked.connect(fn)
            lb.addWidget(b, 2 if text else 0)
        left.add(lb)

        # ---------------- editor
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(12)

        head = Card()
        hl = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("Task name")
        self.name.setStyleSheet("font-size: 15px; font-weight: 600; padding: 6px 10px;")
        self.name.textEdited.connect(self._rename)
        hl.addWidget(self.name, 1)
        self.run_btn = button("", "Primary", "")
        self.run_btn.clicked.connect(self._run)
        self.run_btn.setToolTip("Run now")
        self.stop_btn = button("", "Danger", "")
        self.stop_btn.clicked.connect(lambda: self.task and app.scheduler.stop(self.task))
        hl.addWidget(self.run_btn)
        hl.addWidget(self.stop_btn)
        head.add(hl)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        head.add(self.progress)
        rl.addWidget(head)

        # trigger card
        trig = Card("Trigger", "When should this task run?", "")
        self.enabled = ToggleRow("Schedule active", "Run automatically according to the trigger below")
        self.enabled.toggled.connect(self._enabled_changed)
        trig.add(self.enabled)
        self.ttype = Segmented([("manual", "Manual"), ("interval", "Interval"), ("daily", "Daily"),
                                ("once", "Once")])
        self.ttype.changed.connect(self._trigger_type)
        trig.add(self.ttype)
        self.tstack = QStackedWidget()
        self.tstack.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        # manual
        m = QWidget()
        ml = QVBoxLayout(m)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.addWidget(label("Runs only when you press Run now.", "Muted"))
        ml.addStretch(1)
        self.tstack.addWidget(m)
        # interval
        iv = QWidget()
        il = QVBoxLayout(iv)
        il.setContentsMargins(0, 0, 0, 0)
        ir = QHBoxLayout()
        self.every = QDoubleSpinBox()
        self.every.setRange(0.1, 1_000_000)
        self.every.setDecimals(1)
        self.unit = QComboBox()
        self.unit.addItems(["seconds", "minutes", "hours"])
        ir.addWidget(self.every, 2)
        ir.addWidget(self.unit, 1)
        h = QWidget()
        ir.setContentsMargins(0, 0, 0, 0)
        h.setLayout(ir)
        il.addWidget(form_row("Every", h))
        self.tjitter = spin(0, 90, 10, " %")
        il.addWidget(form_row("Random jitter", self.tjitter, "Vary each gap so it never looks clockwork"))
        self.trepeat = spin(0, 1_000_000, 0)
        self.trepeat.setSpecialValueText("∞ forever")
        il.addWidget(form_row("Stop after runs", self.trepeat))
        self.start_now = ToggleRow("Run immediately when activated")
        il.addWidget(self.start_now)
        self.tstack.addWidget(iv)
        # daily
        dl_w = QWidget()
        dl = QVBoxLayout(dl_w)
        dl.setContentsMargins(0, 0, 0, 0)
        self.times = QLineEdit()
        self.times.setPlaceholderText("09:00, 13:30, 18:45")
        dl.addWidget(form_row("Times", self.times, "24-hour HH:MM, comma separated"))
        dr = QHBoxLayout()
        self.day_boxes = []
        dr.setSpacing(4)
        for d in DAYS:
            cb = QCheckBox(d[:2])
            cb.toggled.connect(self._trigger_fields)
            self.day_boxes.append(cb)
            dr.addWidget(cb)
        dl.addLayout(dr)
        dl.addStretch(1)
        self.tstack.addWidget(dl_w)
        # once
        on_w = QWidget()
        ol = QVBoxLayout(on_w)
        ol.setContentsMargins(0, 0, 0, 0)
        self.at = QDateTimeEdit()
        self.at.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.at.setCalendarPopup(True)
        ol.addWidget(form_row("Run at", self.at))
        ol.addStretch(1)
        self.tstack.addWidget(on_w)
        trig.add(self.tstack)
        trig.body.addStretch(1)
        self.loops = spin(0, 1_000_000, 1)
        self.loops.setSpecialValueText("∞ loop until stopped")
        trig.add(form_row("Loops per run", self.loops, "Repeat the whole step list this many times"))
        self.next_lbl = label("", "Pill")
        trig.add(self.next_lbl)
        for wdg in (self.every, self.tjitter, self.trepeat, self.loops):
            wdg.valueChanged.connect(self._trigger_fields)
        self.unit.currentIndexChanged.connect(self._trigger_fields)
        self.times.editingFinished.connect(self._trigger_fields)
        self.at.dateTimeChanged.connect(self._trigger_fields)
        self.start_now.toggled.connect(self._trigger_fields)

        # steps card
        sc = Card("Steps", "Executed top to bottom. Double-click to edit.", "")
        add = button("Add step", "Primary", "")
        menu = QMenu(add)
        for kind, sch in S.SCHEMAS.items():
            act = menu.addAction(sch["label"])
            act.triggered.connect(lambda _=False, k=kind: self._add_step(k))
        add.setMenu(menu)
        sc.header.addWidget(add)
        self.steps = QListWidget()
        self.steps.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.steps.setMinimumHeight(200)
        self.steps.setDragDropMode(QListWidget.InternalMove)
        self.steps.model().rowsMoved.connect(self._rows_moved)
        self.steps.itemDoubleClicked.connect(lambda _: self._edit_step())
        sc.add(self.steps, 1)
        sb = QHBoxLayout()
        for text, icon, fn, tip in (("Edit", "", self._edit_step, None),
                                    ("Test", "", self._test_step, "Run only the selected step"),
                                    ("", "", self._dup_step, "Duplicate"),
                                    ("", "", lambda: self._move(-1), "Move up"),
                                    ("", "", lambda: self._move(1), "Move down"),
                                    ("", "", self._del_step, "Delete step")):
            b = button(text, "Ghost", icon, tip)
            b.clicked.connect(fn)
            sb.addWidget(b)
        sb.addStretch(1)
        sc.add(sb)

        self.cols = cols = QHBoxLayout()
        cols.setSpacing(12)
        cols.addWidget(sc, 3)
        cols.addWidget(trig, 2)
        rl.addLayout(cols, 1)

        self.editor = right
        self.flow(left, right, min_width=900)

        app.scheduler.changed.connect(self._refresh_status)
        app.engine.progress.connect(self._on_progress)
        self._reload_list()
        if not app.tasks:
            self._seed_example()
        self.list.setCurrentRow(0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        narrow = self.width() < 1180
        want = QHBoxLayout.TopToBottom if narrow else QHBoxLayout.LeftToRight
        if self.cols.direction() != want:
            self.cols.setDirection(want)

    # ------------------------------------------------------------------ helpers
    def _seed_example(self):
        hello = {**S.new_step("type"), "text": "{Hello|Hi|Hey} from InputBot! It is {time}.\n"}
        if sys.platform == "win32":
            t = new_task("Example · Notepad hello")
            t["steps"] = [
                {**S.new_step("key"), "keys": "win+r"},
                {**S.new_step("wait"), "min": 600, "max": 900},
                {**S.new_step("type"), "text": "notepad\n"},
                {**S.new_step("focus"), "title": "Notepad", "timeout": 6.0},
                hello,
            ]
        else:  # Ubuntu / GNOME: open Text Editor from the Activities search
            t = new_task("Example · Text Editor hello")
            t["steps"] = [
                {**S.new_step("key"), "keys": "win"},
                {**S.new_step("wait"), "min": 700, "max": 1000},
                {**S.new_step("type"), "text": "text editor"},
                {**S.new_step("wait"), "min": 500, "max": 700},
                {**S.new_step("key"), "keys": "enter"},
                {**S.new_step("focus"), "title": "Text Editor", "timeout": 8.0},
                hello,
            ]
        self.app.tasks.append(t)
        self.app.scheduler.reschedule(t)
        self._reload_list()
        self.app.save()

    def _reload_list(self, keep_id: str | None = None):
        self.list.blockSignals(True)
        self.list.clear()
        sel = 0
        for i, t in enumerate(self.app.tasks):
            it = QListWidgetItem(self._task_label(t))
            self.list.addItem(it)
            if keep_id and t["id"] == keep_id:
                sel = i
        self.list.blockSignals(False)
        if self.app.tasks:
            self.list.setCurrentRow(sel)
            self._select(sel)
        else:
            self._select(-1)

    def _task_label(self, t: dict) -> str:
        dot = "●" if self.app.scheduler.is_running(t["id"]) else ("◉" if t.get("enabled") else "○")
        return f"{dot}  {t['name']}   ·  {len(t['steps'])} steps"

    def _refresh_status(self):
        for i, t in enumerate(self.app.tasks):
            if self.list.item(i):
                self.list.item(i).setText(self._task_label(t))
        if not self.task:
            return
        running = self.app.scheduler.is_running(self.task["id"])
        self.run_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)
        if not running and self.progress.value() not in (0, 100):
            self.progress.setValue(0)
        if self.enabled.isChecked() != bool(self.task.get("enabled")):
            self._loading = True
            self.enabled.setChecked(bool(self.task.get("enabled")))
            self._loading = False
        nxt = self.app.scheduler.next_run(self.task["id"])
        if self.task.get("enabled") and nxt:
            self.next_lbl.setText("Next run " + time.strftime("%a %d %b · %H:%M:%S", time.localtime(nxt)))
        elif self.task["trigger"]["type"] == "manual":
            self.next_lbl.setText("Manual trigger")
        else:
            self.next_lbl.setText("Schedule paused")

    def _select(self, row: int):
        self.task = self.app.tasks[row] if 0 <= row < len(self.app.tasks) else None
        self.editor.setEnabled(self.task is not None)
        if not self.task:
            return
        self._loading = True
        t, tr = self.task, self.task["trigger"]
        self.name.setText(t["name"])
        self.enabled.setChecked(bool(t.get("enabled")))
        self.ttype.setValue(tr["type"])
        self.tstack.setCurrentIndex(["manual", "interval", "daily", "once"].index(tr["type"]))
        sec = float(tr.get("interval", 60))
        unit = 2 if sec >= 3600 and sec % 3600 == 0 else 1 if sec >= 60 and sec % 60 == 0 else 0
        self.unit.setCurrentIndex(unit)
        self.every.setValue(sec / (1, 60, 3600)[unit])
        self.tjitter.setValue(int(tr.get("jitter", 0)))
        self.trepeat.setValue(int(tr.get("repeat", 0)))
        self.start_now.setChecked(bool(tr.get("start_now", True)))
        self.times.setText(", ".join(tr.get("times", [])))
        for i, cb in enumerate(self.day_boxes):
            cb.setChecked(i in tr.get("days", []))
        self.at.setDateTime(QDateTime.fromString(tr.get("at", ""), "yyyy-MM-dd HH:mm"))
        self.loops.setValue(int(t.get("loops", 1)))
        self._loading = False
        self._render_steps()
        self.progress.setValue(0)
        self._refresh_status()

    def _render_steps(self, select: int | None = None):
        self.steps.clear()
        for i, s in enumerate(self.task["steps"] if self.task else []):
            sch = S.SCHEMAS.get(s["type"], {"glyph": "?"})
            it = QListWidgetItem(f"{i + 1:>2}.   {S.summary(S.normalize(s))}")
            it.setToolTip(json.dumps(s, indent=1, ensure_ascii=False))
            it.setData(Qt.UserRole, sch["glyph"])
            it.setData(Qt.UserRole + 1, i)
            self.steps.addItem(it)
        if select is not None and 0 <= select < self.steps.count():
            self.steps.setCurrentRow(select)

    def _changed(self, reschedule: bool = False):
        if reschedule and self.task:
            self.app.scheduler.reschedule(self.task)
        self.app.save()
        self._refresh_status()

    # ------------------------------------------------------------------ task CRUD
    def _new(self):
        t = new_task(f"Task {len(self.app.tasks) + 1}")
        self.app.tasks.append(t)
        self.app.scheduler.reschedule(t)
        self._reload_list(t["id"])
        self.app.save()
        self.name.setFocus()
        self.name.selectAll()

    def _dup(self):
        if not self.task:
            return
        t = normalize_task(copy.deepcopy(self.task))
        t["id"] = new_task()["id"]
        t["name"] += " (copy)"
        t["enabled"] = False
        self.app.tasks.append(t)
        self.app.scheduler.reschedule(t)
        self._reload_list(t["id"])
        self.app.save()

    def _delete(self):
        if not self.task:
            return
        if QMessageBox.question(self, "Delete task", f"Delete “{self.task['name']}”?") != QMessageBox.Yes:
            return
        self.app.scheduler.forget(self.task["id"])
        self.app.tasks.remove(self.task)
        self.task = None
        self._reload_list()
        self.app.save()

    def _rename(self, text: str):
        if self.task:
            self.task["name"] = text
            self.list.currentItem().setText(self._task_label(self.task))
            self.app.save()

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import tasks", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            items = data if isinstance(data, list) else data.get("tasks", [data])
            for raw in items:
                t = normalize_task(raw)
                t["id"] = new_task()["id"]
                t["enabled"] = False
                t["steps"] = [S.normalize(s) for s in t["steps"] if s.get("type") in S.SCHEMAS]
                self.app.tasks.append(t)
                self.app.scheduler.reschedule(t)
            self._reload_list(self.app.tasks[-1]["id"] if self.app.tasks else None)
            self.app.save()
            self.app.engine.log.emit("ok", f"Imported {len(items)} task(s)")
        except (OSError, ValueError, AttributeError) as e:
            QMessageBox.warning(self, "Import failed", str(e))

    def _export(self):
        if not self.app.tasks:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export tasks", "inputbot-tasks.json", "JSON (*.json)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"tasks": self.app.tasks}, f, indent=2, ensure_ascii=False)
            self.app.engine.log.emit("ok", f"Exported {len(self.app.tasks)} task(s) to {path}")

    # ------------------------------------------------------------------ trigger
    def _enabled_changed(self, on: bool):
        if self._loading or not self.task:
            return
        if on and self.task["trigger"]["type"] == "manual":
            self.app.engine.log.emit("warn", "Pick Interval, Daily or Once to schedule this task.")
        self.task["enabled"] = on
        self._changed(reschedule=True)

    def _trigger_type(self, kind: str):
        self.tstack.setCurrentIndex(["manual", "interval", "daily", "once"].index(kind))
        if self.task and not self._loading:
            self.task["trigger"]["type"] = kind
            self._changed(reschedule=True)

    def _trigger_fields(self, *_):
        if self._loading or not self.task:
            return
        tr = self.task["trigger"]
        tr["interval"] = self.every.value() * (1, 60, 3600)[self.unit.currentIndex()]
        tr["jitter"] = self.tjitter.value()
        tr["repeat"] = self.trepeat.value()
        tr["start_now"] = self.start_now.isChecked()
        times = []
        for part in self.times.text().replace(";", ",").split(","):
            part = part.strip()
            try:
                times.append(dt.datetime.strptime(part, "%H:%M").strftime("%H:%M"))
            except ValueError:
                continue
        tr["times"] = times
        tr["days"] = [i for i, cb in enumerate(self.day_boxes) if cb.isChecked()]
        tr["at"] = self.at.dateTime().toString("yyyy-MM-dd HH:mm")
        self.task["loops"] = self.loops.value()
        self._changed(reschedule=True)

    # ------------------------------------------------------------------ steps
    def _cur(self) -> int:
        return self.steps.currentRow()

    def _add_step(self, kind: str):
        if not self.task:
            return
        dlg = StepDialog(self, S.new_step(kind))
        if dlg.exec():
            pos = self._cur() + 1 if self._cur() >= 0 else len(self.task["steps"])
            self.task["steps"].insert(pos, dlg.step)
            self._render_steps(pos)
            self._changed()

    def _edit_step(self):
        i = self._cur()
        if not self.task or i < 0:
            return
        dlg = StepDialog(self, self.task["steps"][i])
        if dlg.exec():
            self.task["steps"][i] = dlg.step
            self._render_steps(i)
            self._changed()

    def _dup_step(self):
        i = self._cur()
        if self.task and i >= 0:
            self.task["steps"].insert(i + 1, copy.deepcopy(self.task["steps"][i]))
            self._render_steps(i + 1)
            self._changed()

    def _del_step(self):
        i = self._cur()
        if self.task and i >= 0:
            del self.task["steps"][i]
            self._render_steps(min(i, len(self.task["steps"]) - 1))
            self._changed()

    def _move(self, d: int):
        i = self._cur()
        j = i + d
        if self.task and 0 <= i < len(self.task["steps"]) and 0 <= j < len(self.task["steps"]):
            st = self.task["steps"]
            st[i], st[j] = st[j], st[i]
            self._render_steps(j)
            self._changed()

    def _rows_moved(self, *_):
        QTimer.singleShot(0, self._apply_order)

    def _apply_order(self):
        if not self.task:
            return
        order = [self.steps.item(r).data(Qt.UserRole + 1) for r in range(self.steps.count())]
        old = self.task["steps"]
        if sorted(order) != list(range(len(old))):
            return
        self.task["steps"] = [old[k] for k in order]
        self._render_steps(self._cur())
        self._changed()

    def _test_step(self):
        i = self._cur()
        if self.task and i >= 0:
            s = self.task["steps"][i]
            self.app.engine.run_steps(f"Test: {S.summary(S.normalize(s))}", [s], 1, kind="test")

    # ------------------------------------------------------------------ run
    def _run(self):
        if self.task:
            self.progress.setValue(0)
            self.app.scheduler.run_now(self.task)

    def _on_progress(self, job_id, done, total):
        if not self.task:
            return
        st = self.app.scheduler.state.get(self.task["id"], {})
        if st.get("job") == job_id:
            if total:
                self.progress.setValue(int(done * 100 / total))
            n = len(self.task["steps"])
            if n:
                self.steps.setCurrentRow(done % n if done < total or not total else n - 1)
