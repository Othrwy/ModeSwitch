"""
Small checkable buttons with a painted icon, in the same style as HouseButton:
  • SandwichButton — the day has a lunch break
  • BriefcaseButton — the day counts as at least a full day (travel, a works do)
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, QPointF, QRectF
from PyQt6.QtGui import QColor, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QToolButton

from modeswitch.theme import current as theme


def off_bg() -> QColor:
    return theme.q("surface")


def off_fg() -> QColor:
    return theme.q("faint")


class _IconButton(QToolButton):
    ON_BG = QColor("#3a3a3a")
    TIP_ON = TIP_OFF = ""

    def __init__(self, parent=None, size: int = 24):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggled.connect(self._update_tooltip)
        self._update_tooltip(False)

    def _update_tooltip(self, checked: bool) -> None:
        self.setToolTip(self.TIP_ON if checked else self.TIP_OFF)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.ON_BG if self.isChecked() else off_bg())
        p.drawRoundedRect(QRectF(0, 0, w, h), 4, 4)
        self.paint_icon(p, w, h, self.isChecked())
        p.end()

    def paint_icon(self, p: QPainter, w: int, h: int, on: bool) -> None:
        raise NotImplementedError


class SandwichButton(_IconButton):
    ON_BG = QColor("#5a3d1e")
    TIP_ON = TIP_OFF = "Lunch Toggle"

    def paint_icon(self, p, w, h, on):
        # A sandwich wedge: the top slice seen as a triangle, then the layers from
        # the side: crust, lettuce, a sliver of filling with tomato, bottom slice.
        def c(on_colour, off_factor=100):
            return QColor(on_colour) if on else off_fg().lighter(off_factor)
        bread = c("#f9c17a", 120)
        crust = c("#a8754e", 90)
        lettuce = c("#9bd13c", 105)
        filling = c("#f4efe4", 130)
        tomato = c("#e8322b", 80)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bread)        # top slice
        p.drawPolygon(QPolygonF([QPointF(w * 0.14, h * 0.47), QPointF(w * 0.63, h * 0.14),
                                 QPointF(w * 0.84, h * 0.47)]))
        p.setBrush(crust)        # top crust
        p.drawRoundedRect(QRectF(w * 0.12, h * 0.44, w * 0.76, h * 0.11), h * 0.05, h * 0.05)
        p.setBrush(filling)
        p.drawRect(QRectF(w * 0.15, h * 0.58, w * 0.55, h * 0.06))
        p.setBrush(lettuce)
        p.drawRoundedRect(QRectF(w * 0.11, h * 0.54, w * 0.70, h * 0.06), h * 0.03, h * 0.03)
        p.setBrush(tomato)
        p.drawRoundedRect(QRectF(w * 0.52, h * 0.56, w * 0.36, h * 0.12), h * 0.06, h * 0.06)
        p.setBrush(crust)        # bottom slice
        p.drawRoundedRect(QRectF(w * 0.14, h * 0.66, w * 0.72, h * 0.12), h * 0.05, h * 0.05)


class BriefcaseButton(_IconButton):
    ON_BG = QColor("#4a3320")
    TIP_ON = ("Full day (travel or a works do): counts as at least a full day, "
              "so time stuck travelling never puts you in debit. Click to make it a normal day")
    TIP_OFF = ("Count as a full day: for work travel or a works do. The day counts as at "
               "least its full length; real work past that still earns credit")

    def paint_icon(self, p, w, h, on):
        leather = QColor("#c8874a") if on else off_fg()
        trim = QColor("#7a4b24") if on else off_fg().darker(130)
        clasp = QColor("#ffd34d") if on else off_fg().lighter(130)
        # Handle: an open loop above the case
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(trim, max(1.2, w / 13)))
        p.drawRoundedRect(QRectF(w * 0.37, h * 0.20, w * 0.26, h * 0.17), w * 0.05, w * 0.05)
        # Body
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(leather)
        p.drawRoundedRect(QRectF(w * 0.14, h * 0.32, w * 0.72, h * 0.48), w * 0.08, w * 0.08)
        # Seam across the middle, and the clasp on it
        p.setBrush(trim)
        p.drawRect(QRectF(w * 0.14, h * 0.50, w * 0.72, max(1.0, h * 0.05)))
        p.setBrush(clasp)
        p.drawRoundedRect(QRectF(w * 0.44, h * 0.46, w * 0.12, h * 0.13), w * 0.02, w * 0.02)
