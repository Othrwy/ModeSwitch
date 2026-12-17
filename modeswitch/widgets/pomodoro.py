"""
The pomodoro timer's pieces on the ribbon:
  • TomatoButton — top right of the header; click to start, pause or resume, or to
    start the waiting break; right-click for the pop-up
  • PomodoroBar — a few pixels down the outer edge of the ribbon, filling top to
    bottom: red while focusing, teal on a break, pulsing green when focus is done
  • PomodoroPopup — period lengths, and Start / Pause, Skip and Stop
"""
from __future__ import annotations

import math

from PyQt6.QtCore import Qt, QPointF, QRect, QRectF, QTimer, QElapsedTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPolygonF
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSpinBox, QToolButton, QVBoxLayout, QFormLayout,
    QWidget,
)

from modeswitch.pomodoro import Pomodoro, IDLE, WORK, WORK_DONE, BREAK
from modeswitch.theme import current as theme

BAR_WIDTH = 4

WORK_COLOR = QColor("#ff1f1f")
BREAK_COLOR = QColor("#14c8b4")
DONE_COLOR = QColor("#26e600")


class TomatoButton(QToolButton):
    menu_requested = pyqtSignal()

    def __init__(self, pomodoro: Pomodoro, parent=None, size: int = 20):
        super().__init__(parent)
        self._pomodoro = pomodoro
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(pomodoro.click)
        pomodoro.changed.connect(self._on_changed)
        self._on_changed()

    def _on_changed(self) -> None:
        self.setToolTip(f"{self._pomodoro.describe()}. Right-click for timer settings")
        self.update()

    def contextMenuEvent(self, event):
        self.menu_requested.emit()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        pom = self._pomodoro
        if pom.phase == IDLE or pom.paused:
            bg = theme.q("hover") if self.underMouse() else theme.q("surface")
        else:
            bg = {WORK: QColor("#5a1c1c"), WORK_DONE: QColor("#1f4a24"),
                  BREAK: QColor("#174a45")}[pom.phase]
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(0, 0, w, h), 4, 4)

        lit = pom.phase != IDLE
        body = QColor("#e8322b") if lit else theme.q("faint")
        leaf = QColor("#4caf3a") if lit else theme.q("faint").darker(130)
        # The fruit: a slightly squat circle
        p.setBrush(body)
        p.drawEllipse(QRectF(w * 0.17, h * 0.30, w * 0.66, h * 0.56))
        if lit:   # a small highlight
            p.setBrush(QColor(255, 255, 255, 90))
            p.drawEllipse(QRectF(w * 0.30, h * 0.42, w * 0.13, h * 0.10))
        # The calyx: a five-pointed green star on top, and a stalk
        p.setBrush(leaf)
        cx, cy = w * 0.5, h * 0.33
        points = []
        for i in range(10):
            angle = -math.pi / 2 + i * math.pi / 5
            r = (w * 0.26) if i % 2 == 0 else (w * 0.08)
            points.append(QPointF(cx + r * math.cos(angle), cy + r * math.sin(angle) * 0.6))
        p.drawPolygon(QPolygonF(points))
        p.drawRoundedRect(QRectF(w * 0.46, h * 0.12, w * 0.08, h * 0.2), w * 0.03, w * 0.03)
        p.end()


class PomodoroBar(QWidget):
    """A thin bar down the ribbon's outer edge. Clicks pass through to the ribbon,
    so the edge column and the corner behave as they do without it."""

    def __init__(self, pomodoro: Pomodoro, parent=None):
        super().__init__(parent)
        self._pomodoro = pomodoro
        self.setFixedWidth(BAR_WIDTH)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._clock = QElapsedTimer()
        self._clock.start()
        self._pulse = QTimer(self)
        self._pulse.setInterval(40)
        self._pulse.timeout.connect(self.update)
        pomodoro.changed.connect(self._on_changed)
        self._on_changed()

    def _on_changed(self) -> None:
        if self._pomodoro.phase == WORK_DONE:
            if not self._pulse.isActive():
                self._clock.restart()
                self._pulse.start()
        else:
            self._pulse.stop()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        w, h = self.width(), self.height()
        pom = self._pomodoro
        p.fillRect(QRect(0, 0, w, h), QColor("#000000"))   # the part still to fill
        if pom.phase == WORK_DONE:
            # A slow breathe between dim and full green
            t = self._clock.elapsed() / 1000.0
            color = QColor(DONE_COLOR)
            color.setAlphaF(0.35 + 0.65 * (0.5 + 0.5 * math.cos(t * 2 * math.pi / 1.4)))
            p.fillRect(QRect(0, 0, w, h), color)
        elif pom.phase in (WORK, BREAK):
            color = QColor(WORK_COLOR if pom.phase == WORK else BREAK_COLOR)
            if pom.paused:
                color.setAlphaF(0.45)
            p.fillRect(QRectF(0, 0, w, h * pom.fraction()), color)
        p.end()


class PomodoroPopup(QFrame):
    """Opened by right-clicking the tomato: the period lengths and the controls."""

    def __init__(self, pomodoro: Pomodoro, parent=None):
        super().__init__(parent, Qt.WindowType.Popup)
        self._pomodoro = pomodoro
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(f"PomodoroPopup {{ background: {theme.bg};"
                           f" border: 1px solid {theme.border}; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 10)
        layout.setSpacing(6)

        title = QLabel("Pomodoro timer")
        title.setStyleSheet("font-weight: bold;")
        layout.addWidget(title)
        self._status = QLabel()
        self._status.setProperty("role", "muted")
        layout.addWidget(self._status)

        form = QFormLayout()
        form.setContentsMargins(0, 2, 0, 2)
        self._work = self._spin(1, 180, pomodoro.work_minutes(), "Length of a focus period")
        form.addRow("Focus", self._work)
        self._break = self._spin(1, 60, pomodoro.break_minutes(), "Length of the break after it")
        form.addRow("Break", self._break)
        layout.addLayout(form)

        row = QHBoxLayout()
        row.setSpacing(4)
        self._go = QPushButton()
        self._go.clicked.connect(pomodoro.click)
        row.addWidget(self._go)
        self._skip = QPushButton("Skip")
        self._skip.setToolTip("Focus: go straight to the break. Break: end it now")
        self._skip.clicked.connect(pomodoro.skip)
        row.addWidget(self._skip)
        self._stop = QPushButton("Stop")
        self._stop.setToolTip("Stop the timer and hide the bar")
        self._stop.clicked.connect(pomodoro.stop)
        row.addWidget(self._stop)
        layout.addLayout(row)

        pomodoro.changed.connect(self._on_changed)
        self._on_changed()

    def _spin(self, low: int, high: int, value: int, tip: str) -> QSpinBox:
        box = QSpinBox()
        box.setRange(low, high)
        box.setSuffix(" min")
        box.setValue(value)
        box.setToolTip(tip)
        box.valueChanged.connect(self._on_minutes)
        return box

    def _on_minutes(self) -> None:
        self._pomodoro.set_minutes(self._work.value(), self._break.value())

    def _on_changed(self) -> None:
        pom = self._pomodoro
        self._status.setText(pom.describe())
        if pom.phase == IDLE:
            self._go.setText("Start")
        elif pom.phase == WORK_DONE:
            self._go.setText("Start break")
        else:
            self._go.setText("Resume" if pom.paused else "Pause")
        self._skip.setEnabled(pom.active)
        self._stop.setEnabled(pom.active)

    def show_beside(self, anchor: QRect, edge: str) -> None:
        """Open beside anchor (a global rect, the ribbon's) on the side away from the
        screen edge, level with its top, kept on screen."""
        self.adjustSize()
        x = anchor.left() - self.width() if edge == "right" else anchor.right() + 1
        y = anchor.top()
        screen = self.screen().availableGeometry() if self.screen() else None
        if screen is not None:
            y = min(y, screen.bottom() - self.height())
        self.move(x, y)
        self.show()
