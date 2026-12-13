"""Runs input jobs on worker threads with stop / failsafe / stuck-key protection."""
from __future__ import annotations

import contextlib
import dataclasses
import itertools
import math
import random
import threading
import time
import traceback
from typing import Callable

from PySide6.QtCore import QObject, Signal

from . import human
from .osinput import backend as w
from .editor import EditorTyper


class Stopped(Exception):
    pass


class Job:
    _ids = itertools.count(1)

    def __init__(self, name: str, kind: str):
        self.id = next(self._ids)
        self.name = name
        self.kind = kind
        self.stop = threading.Event()
        self.started = time.time()
        self.thread: threading.Thread | None = None
        self.held_keys: set[int] = set()
        self.held_buttons: set[str] = set()
        self.status = "running"


class Ctx:
    """Handed to job functions: cancellable sleeps and safe key/button presses."""

    def __init__(self, engine: "Engine", job: Job):
        self.engine = engine
        self.job = job

    def check(self) -> None:
        if self.job.stop.is_set():
            raise Stopped()
        if self.engine.settings.get("failsafe", True) and w.in_failsafe_corner():
            self.engine.stop_all("Failsafe: cursor pushed into the top-left corner")
            raise Stopped()

    def sleep(self, seconds: float) -> None:
        end = time.perf_counter() + max(0.0, seconds)
        while True:
            self.check()
            rem = end - time.perf_counter()
            if rem <= 0:
                return
            if rem < 0.03:
                time.sleep(rem)
            else:
                self.job.stop.wait(min(rem - 0.01, 0.05))

    # --- tracked presses: always released when the job ends, even on Stop
    def key_down(self, vk: int) -> None:
        w.key(vk, False)
        self.job.held_keys.add(vk)

    def key_up(self, vk: int) -> None:
        w.key(vk, True)
        self.job.held_keys.discard(vk)

    def btn_down(self, b: str) -> None:
        w.mouse_button(b, False)
        self.job.held_buttons.add(b)

    def btn_up(self, b: str) -> None:
        w.mouse_button(b, True)
        self.job.held_buttons.discard(b)


class Engine(QObject):
    log = Signal(str, str)                 # level, message
    jobs_changed = Signal()
    stats_changed = Signal()
    progress = Signal(int, int, int)       # job id, done, total
    job_finished = Signal(int, str)        # job id, status

    def __init__(self, settings: dict):
        super().__init__()
        self.settings = settings
        self.rng = random.Random()
        self.jobs: dict[int, Job] = {}
        self.input_lock = threading.RLock()
        self._jobs_lock = threading.Lock()
        self.stats = {"clicks": 0, "keys": 0, "scrolls": 0, "actions": 0}

    # ------------------------------------------------------------------ jobs
    def start_job(self, name: str, fn: Callable[[Ctx], None], kind: str = "task") -> Job:
        job = Job(name, kind)
        ctx = Ctx(self, job)

        def runner():
            self.log.emit("info", f"▶ {name} started")
            try:
                fn(ctx)
                job.status = "done"
                self.log.emit("ok", f"✓ {name} finished")
            except Stopped:
                job.status = "stopped"
                self.log.emit("warn", f"■ {name} stopped")
            except Exception as e:  # noqa: BLE001
                job.status = "error"
                self.log.emit("error", f"✕ {name}: {e}")
                self.log.emit("debug", traceback.format_exc())
            finally:
                for vk in list(job.held_keys):
                    with contextlib.suppress(Exception):
                        w.key(vk, True)
                for b in list(job.held_buttons):
                    with contextlib.suppress(Exception):
                        w.mouse_button(b, True)
                with self._jobs_lock:
                    self.jobs.pop(job.id, None)
                self.job_finished.emit(job.id, job.status)
                self.jobs_changed.emit()

        job.thread = threading.Thread(target=runner, name=f"job-{job.id}", daemon=True)
        with self._jobs_lock:
            self.jobs[job.id] = job
        job.thread.start()
        self.jobs_changed.emit()
        return job

    def stop_job(self, job_id: int) -> None:
        job = self.jobs.get(job_id)
        if job:
            job.stop.set()

    def stop_kind(self, kind: str) -> None:
        for job in list(self.jobs.values()):
            if job.kind == kind:
                job.stop.set()

    def stop_all(self, reason: str = "Stop all") -> None:
        if self.jobs:
            self.log.emit("warn", f"⛔ {reason}")
        for job in list(self.jobs.values()):
            job.stop.set()

    def running(self, kind: str | None = None) -> list[Job]:
        return [j for j in self.jobs.values() if kind is None or j.kind == kind]

    def _bump(self, key: str, n: int = 1) -> None:
        self.stats[key] += n
        self.stats_changed.emit()

    # ------------------------------------------------------------------ primitives
    def _jitter_point(self, x: int, y: int, radius: int) -> tuple[int, int]:
        if radius <= 0:
            return int(x), int(y)
        r = min(radius, abs(self.rng.gauss(0, radius / 2)))
        a = self.rng.uniform(0, math.tau)
        return int(round(x + r * math.cos(a))), int(round(y + r * math.sin(a)))

    def move(self, ctx: Ctx, x: int, y: int, human_like: bool | None = None, speed: float = 1.0) -> None:
        if human_like is None:
            human_like = self.settings.get("human_mouse", True)
        if not human_like:
            w.move_to(x, y)
            return
        spd = speed * float(self.settings.get("mouse_speed", 1.0))
        for px, py, dt in human.mouse_path(w.get_cursor_pos(), (x, y), self.rng, spd):
            if dt > 0:
                ctx.sleep(dt)
            w.move_to(px, py, exact=False)
        w.move_to(x, y)

    def click(self, ctx: Ctx, x: int | None, y: int | None, button: str = "left", clicks: int = 1,
              mode: str = "physical", offset: int = 0, human_like: bool | None = None) -> None:
        if x is None or y is None:
            x, y = w.get_cursor_pos()
            here = True
        else:
            x, y = self._jitter_point(x, y, offset)
            here = False
        if mode == "background":
            w.post_click(x, y, button, clicks)
        elif mode == "flash":
            with self.input_lock:
                w.flash_click(x, y, button, clicks)
        else:
            with self.input_lock:
                if not here:
                    self.move(ctx, x, y, human_like)
                    ctx.sleep(self.rng.uniform(0.03, 0.12))
                for n in range(max(1, clicks)):
                    ctx.btn_down(button)
                    ctx.sleep(self.rng.uniform(0.045, 0.11))
                    ctx.btn_up(button)
                    if n < clicks - 1:
                        ctx.sleep(self.rng.uniform(0.06, 0.13))
        self._bump("clicks", max(1, clicks))

    def drag(self, ctx: Ctx, a: tuple[int, int], b: tuple[int, int], button: str = "left") -> None:
        with self.input_lock:
            self.move(ctx, *a)
            ctx.sleep(self.rng.uniform(0.05, 0.15))
            ctx.btn_down(button)
            ctx.sleep(self.rng.uniform(0.08, 0.2))
            self.move(ctx, *b, human_like=True, speed=0.7)
            ctx.sleep(self.rng.uniform(0.05, 0.15))
            ctx.btn_up(button)
        self._bump("clicks")

    def scroll(self, ctx: Ctx, x: int | None, y: int | None, direction: str = "down", amount: int = 3,
               smooth: bool = True, mode: str = "physical") -> None:
        horizontal = direction in ("left", "right")
        sign = -1 if direction in ("down", "left") else 1
        if horizontal:
            sign = -sign  # positive HWHEEL scrolls right
        if x is None or y is None:
            x, y = w.get_cursor_pos()
            here = True
        else:
            here = False
        if mode == "background":
            for i in range(amount):
                w.post_wheel(x, y, sign * w.WHEEL_DELTA, horizontal)
                if i < amount - 1:
                    ctx.sleep(self.rng.uniform(0.02, 0.06))
            self._bump("scrolls", amount)
            return
        with self.input_lock:
            if not here:
                self.move(ctx, x, y)
                ctx.sleep(self.rng.uniform(0.05, 0.15))
            for i in range(amount):
                if smooth:
                    # notch "flicks": short bursts with tiny pauses between them
                    for part in (40, 40, 40):
                        w.wheel(sign * part, horizontal)
                        ctx.sleep(self.rng.uniform(0.006, 0.014))
                    ctx.sleep(self.rng.uniform(0.03, 0.09) * (3 if self.rng.random() < 0.12 else 1))
                else:
                    w.wheel(sign * w.WHEEL_DELTA, horizontal)
                    ctx.sleep(0.01)
                self._bump("scrolls")

    def press_combo(self, ctx: Ctx, combo: str, hold_ms: int = 60, mode: str = "physical",
                    target: tuple[int, int] | None = None) -> None:
        vks = w.parse_combo(combo)
        if mode == "background":
            hwnd = w.window_at(*target) if target else 0
            if not hwnd:
                raise OSError("No window at background target point")
            for vk in vks:
                w.post_key(hwnd, vk, False)
            for vk in reversed(vks):
                w.post_key(hwnd, vk, True)
        else:
            with self.input_lock:
                for vk in vks:
                    ctx.key_down(vk)
                    ctx.sleep(self.rng.uniform(0.02, 0.05))
                ctx.sleep(max(0, hold_ms) / 1000 * self.rng.uniform(0.85, 1.15))
                for vk in reversed(vks):
                    ctx.key_up(vk)
                    ctx.sleep(self.rng.uniform(0.01, 0.03))
        self._bump("keys", len(vks))

    def type_text(self, ctx: Ctx, text: str, profile: human.TypingProfile, mode: str = "physical",
                  target: tuple[int, int] | None = None, editor: bool = False, tab_size: int = 4) -> None:
        text = human.expand_text(text, self.rng).replace("\r\n", "\n").replace("\r", "\n")
        if not editor and mode != "background" and self.settings.get("auto_editor_mode", True):
            found = w.foreground_code_editor()
            if found:
                editor = True
                self.log.emit("info", f"{found} detected: using code editor mode "
                                      "(checks auto-inserted brackets, quotes and indentation)")
        if editor:
            if mode == "background":
                self.log.emit("warn", "Code editor mode needs the active window (physical delivery); "
                                      "typing without checks")
            else:
                self._type_in_editor(ctx, text, profile, tab_size)
                return
        ops = human.plan_typing(text, profile, self.rng)
        total = len(ops)
        hwnd = 0
        if mode == "background":
            hwnd = w.window_at(*target) if target else 0
            if not hwnd:
                raise OSError("No window at background target point")
        hkl = w.foreground_layout()
        lock = self.input_lock if mode != "background" else contextlib.nullcontext()
        with lock:
            for i, op in enumerate(ops, 1):
                ctx.sleep(op.delay)
                if op.kind == "pause":
                    continue
                if mode == "background":
                    self._post_char(hwnd, op, hkl)
                elif op.kind == "back":
                    ctx.key_down(0x08)
                    ctx.sleep(op.hold)
                    ctx.key_up(0x08)
                else:
                    self._physical_char(ctx, op.ch, op.hold, hkl)
                self.stats["keys"] += 1
                if i % 3 == 0 or i == total:
                    if ctx.job.kind == "typer":
                        self.progress.emit(ctx.job.id, i, total)
                    self.stats_changed.emit()

    def _type_in_editor(self, ctx: Ctx, text: str, profile: human.TypingProfile, tab_size: int) -> None:
        """Type into a code editor, checking what it really shows and correcting auto-inserted
        brackets, quotes, tags and indentation (see core/editor.py)."""
        saved = w.get_clipboard_text()
        io = _EditorIO(self, ctx, profile, w.foreground_layout())
        job = ctx.job

        def progress(done: int, total: int) -> None:
            if job.kind == "typer":
                self.progress.emit(job.id, done, total)
            self.stats_changed.emit()

        typer = EditorTyper(io, tab_size=tab_size, log=lambda lv, m: self.log.emit(lv, m), progress=progress)
        try:
            with self.input_lock:
                typer.run(text)
        finally:
            if saved is not None:
                w.set_clipboard_text(saved)  # give the user their clipboard back

    def _run_ops(self, ctx: Ctx, ops: list, hkl) -> None:
        for op in ops:
            ctx.sleep(op.delay)
            if op.kind == "pause":
                continue
            if op.kind == "back":
                ctx.key_down(0x08)
                ctx.sleep(op.hold)
                ctx.key_up(0x08)
            else:
                self._physical_char(ctx, op.ch, op.hold, hkl)
            self.stats["keys"] += 1

    @staticmethod
    def _post_char(hwnd: int, op, hkl) -> None:
        """Hybrid background typing: plain keys go as WM_KEYDOWN/UP (the target's own message
        loop translates them - Qt, Chromium and Win32 all accept that); shifted, AltGr and
        Unicode characters go as WM_CHAR, because a posted Shift is ignored (apps read the
        real key state)."""
        if op.kind == "back":
            vk = 0x08
        else:
            mapped = w.char_to_key(op.ch, hkl)
            vk = mapped[0] if mapped and not mapped[1] else None
        if vk is None:
            w.post_char(hwnd, op.ch)
        else:
            w.post_key(hwnd, vk, False)
            w.post_key(hwnd, vk, True)

    def _physical_char(self, ctx: Ctx, ch: str, hold: float, hkl) -> None:
        mapped = w.char_to_key(ch, hkl)
        if mapped is None:
            w.unicode_char(ch, False)
            ctx.sleep(hold)
            w.unicode_char(ch, True)
            return
        vk, shift = mapped
        if shift:
            ctx.key_down(0xA0)
            ctx.sleep(self.rng.uniform(0.015, 0.045))
        ctx.key_down(vk)
        ctx.sleep(hold)
        ctx.key_up(vk)
        if shift:
            ctx.sleep(self.rng.uniform(0.005, 0.03))
            ctx.key_up(0xA0)

    # ------------------------------------------------------------------ step dispatcher
    def execute_step(self, ctx: Ctx, s: dict) -> None:
        ctx.check()
        t = s["type"]
        pt = tuple(s.get("point", (0, 0)))
        if t == "click":
            x, y = (None, None) if s.get("use_cursor") else pt
            self.click(ctx, x, y, s.get("button", "left"), int(s.get("clicks", 1)), s.get("mode", "physical"),
                       int(s.get("offset", 0)), s.get("human", True))
        elif t == "drag":
            self.drag(ctx, pt, tuple(s["point2"]), s.get("button", "left"))
        elif t == "scroll":
            x, y = (None, None) if s.get("use_cursor") else pt
            self.scroll(ctx, x, y, s.get("direction", "down"), int(s.get("amount", 3)),
                        s.get("smooth", True), s.get("mode", "physical"))
        elif t == "type":
            prof = human.TypingProfile.from_dict(self.settings.get("typing_profile"))
            if s.get("wpm", 0) > 0:
                prof.wpm = float(s["wpm"])
            if s.get("typos", -1) >= 0:
                prof.typo_rate = float(s["typos"]) / 100
            self.type_text(ctx, s.get("text", ""), prof, s.get("mode", "physical"), pt,
                           editor=bool(s.get("editor", False)))
        elif t == "key":
            rep = max(1, int(s.get("repeat", 1)))
            for r in range(rep):
                self.press_combo(ctx, s["keys"], int(s.get("hold", 60)), s.get("mode", "physical"), pt)
                if r < rep - 1:
                    ctx.sleep(int(s.get("interval", 100)) / 1000)
        elif t == "move":
            with self.input_lock:
                self.move(ctx, *pt, human_like=s.get("human", True))
        elif t == "wait":
            lo, hi = int(s.get("min", 0)), int(s.get("max", 0))
            ctx.sleep(self.rng.uniform(lo, max(lo, hi)) / 1000)
        elif t == "wait_pixel":
            self._wait_pixel(ctx, s)
        elif t == "focus":
            deadline = time.time() + float(s.get("timeout", 5))
            while True:
                hwnd = w.find_window(s.get("title", ""))
                if hwnd and w.focus_window(hwnd):
                    ctx.sleep(self.rng.uniform(0.15, 0.3))
                    break
                if time.time() >= deadline:
                    msg = f"Window “{s.get('title')}” not found"
                    if s.get("on_fail") == "stop":
                        raise RuntimeError(msg)
                    self.log.emit("warn", msg + " - continuing")
                    break
                ctx.sleep(0.25)
        self.stats["actions"] += 1
        self.stats_changed.emit()

    def _wait_pixel(self, ctx: Ctx, s: dict) -> None:
        hexc = s.get("color", "#FFFFFF").lstrip("#")
        want = tuple(int(hexc[i:i + 2], 16) for i in (0, 2, 4))
        tol = int(s.get("tolerance", 10))
        until_match = s.get("until", "match") == "match"
        deadline = time.time() + float(s.get("timeout", 30))
        x, y = s["point"]
        while True:
            got = w.pixel(x, y)
            match = got is not None and max(abs(a - b) for a, b in zip(got, want)) <= tol
            if match == until_match:
                return
            if time.time() >= deadline:
                msg = f"Pixel ({x},{y}) timeout waiting for {s.get('color')}"
                if s.get("on_fail") == "stop":
                    raise RuntimeError(msg)
                self.log.emit("warn", msg + " - continuing")
                return
            ctx.sleep(0.1)

    def run_steps(self, name: str, steps: list[dict], loops: int = 1, kind: str = "task",
                  on_step: Callable[[int], None] | None = None) -> Job:
        steps = [dict(s) for s in steps]

        def fn(ctx: Ctx):
            total = len(steps) * max(1, loops) if loops > 0 else 0
            done = 0
            n = 0
            while loops <= 0 or n < loops:
                for i, s in enumerate(steps):
                    if on_step:
                        on_step(i)
                    self.execute_step(ctx, s)
                    done += 1
                    self.progress.emit(ctx.job.id, done, total)
                n += 1
                if not steps:
                    break

        return self.start_job(name, fn, kind)


class _EditorIO:
    """Real-input backend for EditorTyper: shortcuts via SendInput, text via the human model,
    reads through the clipboard."""

    def __init__(self, engine: Engine, ctx: Ctx, profile: human.TypingProfile, hkl):
        self.e, self.ctx, self.hkl = engine, ctx, hkl
        self.profile = profile
        self.exact = dataclasses.replace(profile, typo_rate=0.0, think_rate=0.0)  # deliberate corrections

    def press(self, combo: str) -> None:
        ctx, rng = self.ctx, self.e.rng
        vks = w.parse_combo(combo)
        for vk in vks:
            ctx.key_down(vk)
            ctx.sleep(rng.uniform(0.008, 0.02))
        ctx.sleep(rng.uniform(0.02, 0.045))
        for vk in reversed(vks):
            ctx.key_up(vk)
            ctx.sleep(rng.uniform(0.006, 0.015))
        ctx.sleep(rng.uniform(0.01, 0.03))

    def copy(self) -> str | None:
        if getattr(w, "CLIPBOARD_SENTINEL", False):
            return self._copy_with_marker()
        seq = w.clipboard_seq()
        self.press("ctrl+c")
        for _ in range(60):  # up to ~0.6 s for the editor to fill the clipboard
            if w.clipboard_seq() != seq:
                self.ctx.sleep(0.01)
                return w.get_clipboard_text()
            self.ctx.sleep(0.01)
        return None

    def _copy_with_marker(self) -> str | None:
        """For clipboards without a change counter (X11): put a unique marker on the clipboard,
        copy, and wait until the marker has been replaced."""
        marker = f"⁣inputbot-{time.perf_counter_ns()}"
        w.set_clipboard_text(marker)
        self.press("ctrl+c")
        for _ in range(80):  # up to ~0.8 s; X11 clipboard hand-over is a little slower
            self.ctx.sleep(0.01)
            text = w.get_clipboard_text()
            if text is not None and text != marker:
                return text
        return None

    def type(self, text: str, human_: bool) -> None:
        ops = human.plan_typing(text, self.profile if human_ else self.exact, self.e.rng)
        self.e._run_ops(self.ctx, ops, self.hkl)

    def pause(self, kind: str) -> None:
        lo, hi = (0.12, 0.35) if kind == "glance" else (0.18, 0.5)
        self.ctx.sleep(self.e.rng.uniform(lo, hi))
