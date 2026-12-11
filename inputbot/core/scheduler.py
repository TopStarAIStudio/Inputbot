"""Time-based triggers for tasks (interval with jitter, daily times, one-shot)."""
from __future__ import annotations

import datetime as dt
import random
import time
import uuid

from PySide6.QtCore import QObject, QTimer, Signal

from .engine import Engine

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def new_task(name: str = "New task") -> dict:
    return {
        "id": uuid.uuid4().hex[:10],
        "name": name,
        "enabled": False,
        "loops": 1,
        "steps": [],
        "trigger": {"type": "manual", "interval": 60.0, "jitter": 10, "repeat": 0,
                    "start_now": True, "times": ["09:00"], "days": list(range(7)),
                    "at": (dt.datetime.now() + dt.timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")},
    }


def normalize_task(t: dict) -> dict:
    base = new_task(t.get("name", "Task"))
    trig = {**base["trigger"], **t.get("trigger", {})}
    base.update(t)
    base["trigger"] = trig
    return base


class Scheduler(QObject):
    changed = Signal()

    def __init__(self, engine: Engine, tasks: list[dict]):
        super().__init__()
        self.engine = engine
        self.tasks = tasks
        self.state: dict[str, dict] = {}   # id -> {"next": ts|None, "runs": int, "job": id|None}
        self.rng = random.Random()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(250)
        engine.job_finished.connect(self._on_job_finished)
        for t in tasks:
            self.reschedule(t, fresh=True)

    # ------------------------------------------------------------------ scheduling
    def _next_daily(self, trig: dict, now: dt.datetime) -> float | None:
        days = set(trig.get("days") or range(7))
        best = None
        for add in range(0, 8):
            day = (now + dt.timedelta(days=add)).date()
            if day.weekday() not in days:
                continue
            for hhmm in trig.get("times", []):
                try:
                    h, m = (int(v) for v in hhmm.strip().split(":")[:2])
                except ValueError:
                    continue
                cand = dt.datetime.combine(day, dt.time(h % 24, m % 60))
                if cand > now and (best is None or cand < best):
                    best = cand
            if best:
                break
        return best.timestamp() if best else None

    def compute_next(self, task: dict, after_run: bool) -> float | None:
        trig = task["trigger"]
        kind = trig.get("type", "manual")
        now = time.time()
        if kind == "interval":
            base = max(0.2, float(trig.get("interval", 60)))
            j = float(trig.get("jitter", 0)) / 100
            if not after_run and trig.get("start_now", True):
                return now + 0.3
            return now + base * (1 + self.rng.uniform(-j, j))
        if kind == "daily":
            return self._next_daily(trig, dt.datetime.now())
        if kind == "once":
            if after_run:
                return None
            try:
                at = dt.datetime.strptime(trig.get("at", ""), "%Y-%m-%d %H:%M").timestamp()
            except ValueError:
                return None
            return at if at > now else None
        return None

    def reschedule(self, task: dict, fresh: bool = True) -> None:
        st = self.state.setdefault(task["id"], {"next": None, "runs": 0, "job": None})
        if fresh:
            st["runs"] = 0
        st["next"] = self.compute_next(task, after_run=False) if task.get("enabled") else None
        self.changed.emit()

    def forget(self, task_id: str) -> None:
        st = self.state.pop(task_id, None)
        if st and st.get("job"):
            self.engine.stop_job(st["job"])
        self.changed.emit()

    def next_run(self, task_id: str) -> float | None:
        return self.state.get(task_id, {}).get("next")

    def is_running(self, task_id: str) -> bool:
        return bool(self.state.get(task_id, {}).get("job"))

    # ------------------------------------------------------------------ running
    def run_now(self, task: dict):
        st = self.state.setdefault(task["id"], {"next": None, "runs": 0, "job": None})
        if st.get("job"):
            return None
        if not task["steps"]:
            self.engine.log.emit("warn", f"Task “{task['name']}” has no steps")
            return None
        job = self.engine.run_steps(task["name"], task["steps"], int(task.get("loops", 1)), kind=f"task:{task['id']}")
        st["job"] = job.id
        self.changed.emit()
        return job

    def stop(self, task: dict) -> None:
        st = self.state.get(task["id"])
        if st and st.get("job"):
            self.engine.stop_job(st["job"])

    def _on_job_finished(self, job_id: int, _status: str) -> None:
        for st in self.state.values():
            if st.get("job") == job_id:
                st["job"] = None
        self.changed.emit()

    def _tick(self) -> None:
        now = time.time()
        for task in self.tasks:
            st = self.state.get(task["id"])
            if not st or not task.get("enabled") or st["next"] is None or now < st["next"]:
                continue
            trig = task["trigger"]
            if st.get("job"):
                self.engine.log.emit("warn", f"“{task['name']}” still running - skipped this trigger")
            else:
                self.run_now(task)
                st["runs"] += 1
            limit = int(trig.get("repeat", 0))
            if trig.get("type") == "interval" and limit and st["runs"] >= limit:
                task["enabled"] = False
                st["next"] = None
                self.engine.log.emit("info", f"“{task['name']}” reached {limit} runs - schedule disabled")
            else:
                st["next"] = self.compute_next(task, after_run=True)
                if st["next"] is None:
                    task["enabled"] = False
            self.changed.emit()
