"""
Pomodoro — a small stand-alone focus timer started from the tomato on the ribbon.

One run is a focus period then a break:
  idle  →(click)→  work  →(time up)→  work_done  →(click)→  break  →(time up)→  idle
Reaching the end of the focus period does not start the break: the bar pulses green
and waits for a click, so a run in the zone is never cut off. When the break ends
the timer stops; the next run is started by hand. A running period can be paused.

Nothing is logged against the day. The state is kept in settings
(`pomodoro_state`) so a running timer survives a restart or Refresh.
"""
from __future__ import annotations

import json
import math
import time

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from modeswitch.db import models

IDLE, WORK, WORK_DONE, BREAK = "idle", "work", "work_done", "break"


class Pomodoro(QObject):
    changed = pyqtSignal()
    notify = pyqtSignal(str)   # a message worth a tray notification

    def __init__(self, parent=None):
        super().__init__(parent)
        self.phase = IDLE
        self._started = 0.0        # wall-clock seconds when the period started
        self._paused_at = None     # when it was paused, if it is
        self._paused_total = 0.0   # seconds spent paused earlier in the period
        self._load()
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self._tick(quiet=True)     # a period that ran out while the app was closed
        self._sync_timer()

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    @staticmethod
    def work_minutes() -> int:
        return models.get_int_setting("pomodoro_work", 25)

    @staticmethod
    def break_minutes() -> int:
        return models.get_int_setting("pomodoro_break", 5)

    def set_minutes(self, work: int, brk: int) -> None:
        models.set_setting("pomodoro_work", str(work))
        models.set_setting("pomodoro_break", str(brk))
        self._tick()
        self.changed.emit()

    def _load(self) -> None:
        try:
            state = json.loads(models.get_setting("pomodoro_state", "") or "{}")
        except ValueError:
            state = {}
        if state.get("phase") in (WORK, WORK_DONE, BREAK):
            self.phase = state["phase"]
            self._started = float(state.get("started", 0))
            self._paused_at = state.get("paused_at")
            self._paused_total = float(state.get("paused_total", 0))

    def _save(self) -> None:
        models.set_setting("pomodoro_state", "" if self.phase == IDLE else json.dumps({
            "phase": self.phase, "started": self._started,
            "paused_at": self._paused_at, "paused_total": self._paused_total,
        }))

    # ------------------------------------------------------------------
    # Readings
    # ------------------------------------------------------------------
    @property
    def active(self) -> bool:
        return self.phase != IDLE

    @property
    def paused(self) -> bool:
        return self._paused_at is not None and self.phase in (WORK, BREAK)

    def length(self) -> float:
        """The current period's length, in seconds."""
        return 60.0 * (self.break_minutes() if self.phase == BREAK else self.work_minutes())

    def elapsed(self) -> float:
        if self.phase == WORK_DONE:
            return self.length()
        now = self._paused_at if self._paused_at is not None else time.time()
        return max(0.0, now - self._started - self._paused_total)

    def fraction(self) -> float:
        """How far through the current period, 0 to 1."""
        return 0.0 if self.phase == IDLE else min(1.0, self.elapsed() / self.length())

    def minutes_left(self) -> int:
        return math.ceil(max(0.0, self.length() - self.elapsed()) / 60)

    def describe(self) -> str:
        """One line for the tomato's tooltip and the pop-up."""
        work, brk = self.work_minutes(), self.break_minutes()
        if self.phase == IDLE:
            return f"Pomodoro: click to start {work} min of focus"
        if self.phase == WORK_DONE:
            return f"Focus done. Click to start your {brk} min break"
        what = "Focus" if self.phase == WORK else "Break"
        left = self.minutes_left()
        text = f"{what}: {left} min left"
        return f"{text} (paused)" if self.paused else text

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def click(self) -> None:
        """The tomato: start, pause or resume, or start the waiting break."""
        if self.phase == IDLE:
            self._begin(WORK)
        elif self.phase == WORK_DONE:
            self._begin(BREAK)
        else:
            self.toggle_pause()

    def toggle_pause(self) -> None:
        if self.phase not in (WORK, BREAK):
            return
        if self._paused_at is None:
            self._paused_at = time.time()
        else:
            self._paused_total += time.time() - self._paused_at
            self._paused_at = None
        self._changed()

    def skip(self) -> None:
        """Move on now: focus goes straight to the break, a break ends the run."""
        if self.phase in (WORK, WORK_DONE):
            self._begin(BREAK)
        elif self.phase == BREAK:
            self.stop()

    def stop(self) -> None:
        self.phase = IDLE
        self._paused_at = None
        self._changed()

    def _begin(self, phase: str) -> None:
        self.phase = phase
        self._started = time.time()
        self._paused_at = None
        self._paused_total = 0.0
        self._changed()

    def _changed(self) -> None:
        self._save()
        self._sync_timer()
        self.changed.emit()

    def _sync_timer(self) -> None:
        if self.phase in (WORK, BREAK) and not self.paused:
            self._timer.start()
        else:
            self._timer.stop()

    def _tick(self, quiet: bool = False) -> None:
        if self.phase not in (WORK, BREAK) or self.paused:
            return
        if self.elapsed() < self.length():
            if not quiet:
                self.changed.emit()
            return
        if self.phase == WORK:
            self.phase = WORK_DONE
            message = f"Focus period done. Click the tomato to start your {self.break_minutes()} min break."
        else:
            self.phase = IDLE
            message = "Break over. Click the tomato to start another focus period."
        self._save()
        if not quiet:
            self._sync_timer()
            self.changed.emit()
            self.notify.emit(message)
