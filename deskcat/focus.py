"""Focus mode (Pomodoro + distraction guard), break countdown, and the continuous-work reminder.

Phases: idle -> focus -> break -> idle.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer, Signal

from . import winapi


class FocusController(QObject):
    guard_needed = Signal(object, int)   # logical Rect, hwnd
    guard_cleared = Signal()
    started = Signal(int, int)           # focus minutes, break minutes
    stopped = Signal()
    focus_finished = Signal(int, int)    # focus minutes done, break minutes starting now
    break_started = Signal(int)
    break_finished = Signal()

    def __init__(self, world, config):
        super().__init__()
        self.world = world
        self.config = config
        self.phase = "idle"
        self.end_time = 0.0
        self.focus_minutes = 0
        self.break_minutes = 0
        self.guarding = False
        self.passes: dict[int, float] = {}   # hwnd -> pass expiry
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._check)
        self._timer.start(1000)

    # ---------------------------------------------------------------- public
    @property
    def active(self) -> bool:
        """True during a focus session (used to mute the break reminder)."""
        return self.phase == "focus"

    def remaining(self) -> float:
        return max(0.0, self.end_time - time.monotonic()) if self.phase != "idle" else 0.0

    def start(self, focus_minutes: int | None = None, break_minutes: int | None = None) -> None:
        self.focus_minutes = int(focus_minutes or self.config.data["focus_minutes"])
        self.break_minutes = int(break_minutes or self.config.data["break_minutes"])
        self.phase = "focus"
        self.end_time = time.monotonic() + self.focus_minutes * 60
        self.passes.clear()
        self.started.emit(self.focus_minutes, self.break_minutes)

    def start_break(self, minutes: int | None = None) -> None:
        self._clear_guard()
        self.break_minutes = int(minutes or self.config.data["break_minutes"])
        self.phase = "break"
        self.end_time = time.monotonic() + self.break_minutes * 60
        self.break_started.emit(self.break_minutes)

    def stop(self) -> None:
        if self.phase == "idle":
            return
        self.phase = "idle"
        self._clear_guard()
        self.stopped.emit()

    def grant_pass(self, hwnd: int) -> None:
        self.passes[hwnd] = time.monotonic() + self.config.data["guard_pass_minutes"] * 60
        self.guarding = False

    def is_distraction(self, title: str) -> bool:
        t = title.lower()
        return any(k.lower() in t for k in self.config.data["distraction_keywords"])

    # --------------------------------------------------------------- internal
    def _clear_guard(self) -> None:
        if self.guarding:
            self.guarding = False
            self.guard_cleared.emit()

    def _check(self) -> None:
        if self.phase == "idle":
            return
        if self.remaining() <= 0:
            if self.phase == "focus":
                self._clear_guard()
                done = self.focus_minutes
                self.start_break(self.break_minutes)
                self.focus_finished.emit(done, self.break_minutes)
            else:
                self.phase = "idle"
                self.break_finished.emit()
            return
        if self.phase != "focus":
            return
        fg = winapi.get_foreground_window()
        if fg is None or fg.hwnd in self.world.own_hwnds:
            return
        if self.is_distraction(fg.title) and self.passes.get(fg.hwnd, 0) < time.monotonic():
            self.guarding = True
            self.guard_needed.emit(self.world.to_logical(fg), fg.hwnd)
        else:
            self._clear_guard()


class BreakReminder(QObject):
    """Fires `remind` after N minutes of continuous activity. A pause of 3+ minutes resets it."""

    remind = Signal(int)
    RESET_IDLE_SECONDS = 180

    def __init__(self, world, config):
        super().__init__()
        self.world = world
        self.config = config
        self.active_since = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._check)
        self._timer.start(10_000)

    def reset(self) -> None:
        self.active_since = time.monotonic()

    def _check(self) -> None:
        if not self.config.data["break_reminder_enabled"]:
            self.reset()
            return
        if self.world.idle_seconds >= self.RESET_IDLE_SECONDS:
            self.reset()
            return
        minutes = self.config.data["work_minutes_before_reminder"]
        if time.monotonic() - self.active_since >= minutes * 60:
            self.reset()
            self.remind.emit(minutes)
