"""
LeaveGrid — a leave year as dots: months along the top, days 1-31 down the side.

The year runs from the renewal date. When that is not the 1st, the renewal month
appears at both ends, split at the renewal day: the first column starts there and
the last column stops there, with the other leave year's days faded beyond a line.

Each dot carries its day of the month. Holidays are gold, bank holidays a darker
gold, part days a part-filled dot. Non-working days are greyed out, and today has
a red ring. Click dots to select them (Shift-click for a run, drag to sweep). While
picking days for a new holiday, only the dots `can_pick` allows can be chosen.
"""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Optional

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QSizePolicy, QToolTip, QWidget

from modeswitch import days, leave
from modeswitch.db.models import LeaveDay
from modeswitch.theme import current as theme, mix
from modeswitch.timeutil import contrasting_text

LEFT = 4       # room for today's ring
TOP = 40       # the year (first column and January), then the month
MIN_CELL_W = 26
MIN_CELL_H = 19   # the grid stretches taller than this to fill the page
TODAY_RING = "#e53935"
DIM = 0.35   # how strongly the month names not under the mouse show


def dot_path(centre: QPointF, radius: float) -> QPainterPath:
    path = QPainterPath()
    path.addEllipse(centre, radius, radius)
    return path


def fill_share(p: QPainter, path: QPainterPath, share: float, colour: QColor) -> None:
    """Fill the shape, or a share of it clockwise from 12 o'clock (a half day is the
    right half)."""
    if share >= 0.999:
        p.fillPath(path, colour)
        return
    p.save()
    p.setClipPath(path)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(colour)
    p.drawPie(path.boundingRect().adjusted(-2, -2, 2, 2), 90 * 16, -round(share * 360 * 16))
    p.restore()
    p.save()
    p.setPen(QPen(colour, 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    p.restore()


def draw_centred(p: QPainter, centre: QPointF, text: str, colour: QColor) -> None:
    """Text centred exactly on a point. Drawn as an outline rather than as hinted
    text, which snaps to whole pixels and lands up to a pixel or two off centre.
    Across, it is centred on the number's own ink; down, on the digits' height, so
    every number shares one baseline."""
    path = QPainterPath()
    path.addText(0, 0, p.font(), text)
    digits = QPainterPath()
    digits.addText(0, 0, p.font(), "0123456789")
    ink, tall = path.boundingRect(), digits.boundingRect()
    path.translate(centre.x() - ink.center().x(), centre.y() - tall.center().y())
    p.fillPath(path, colour)


class LeaveGrid(QWidget):
    selection_changed = pyqtSignal()
    activated = pyqtSignal(object)    # a dot was double-clicked: its date
    context_menu = pyqtSignal(object)  # a right-click: the global position
    hovered = pyqtSignal(object)       # the day under the mouse, or None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(TOP + 31 * MIN_CELL_H + 4)
        self.setMinimumWidth(LEFT * 2 + 13 * MIN_CELL_W)
        self.start = self.end = date.today()
        self.leave: dict[date, LeaveDay] = {}
        self.highlight: set[date] = set()   # a booking hovered in the bookings list
        self._hover: Optional[date] = None
        self._hover_col: Optional[int] = None   # the month under the mouse; the rest fade
        self.working: set[int] = set()
        self.selected: set[date] = set()
        self._anchor: Optional[date] = None
        self._sweep: Optional[bool] = None   # dragging: True selects, False clears
        self._columns: list[tuple[int, int]] = []
        self.can_pick = None     # while picking: date -> whether it can be chosen
        self.pick_colour = None  # while picking: the chosen days' background

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def set_year(self, start: date, end: date) -> None:
        if (start, end) != (self.start, self.end):
            self.selected.clear()
            self._anchor = None
        self.start, self.end = start, end
        self._columns = []
        y, m = start.year, start.month
        while (y, m) <= (end.year, end.month):
            self._columns.append((y, m))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        self.setMinimumWidth(LEFT * 2 + len(self._columns) * MIN_CELL_W)
        self.reload()

    def reload(self) -> None:
        from modeswitch.db import models
        # The faded days either side of a split are shown too
        first = date(self.start.year, self.start.month, 1)
        last = leave._on(self.end.year, self.end.month, 31)
        self.leave = {date.fromisoformat(e.date): e
                      for e in models.get_leave_between(first.isoformat(), last.isoformat())}
        self.working = set(models.get_day_list_setting("working_days"))
        self.selected = {d for d in self.selected if self.in_year(d)}
        self.update()
        self.selection_changed.emit()

    def in_year(self, d: date) -> bool:
        return self.start <= d <= self.end

    def selected_dates(self) -> list[date]:
        return sorted(self.selected)

    def clear_selection(self) -> None:
        self.selected.clear()
        self.update()
        self.selection_changed.emit()

    # ------------------------------------------------------------------
    # Geometry
    # ------------------------------------------------------------------
    def _cell(self) -> tuple[float, float]:
        return ((self.width() - 2 * LEFT) / max(1, len(self._columns)),
                (self.height() - TOP - 4) / 31)

    def _radius(self) -> float:
        """Dots scale with the cells, on a half pixel so they draw crisply. Small
        enough that today's ring stays clear of the dots above and below."""
        cw, rh = self._cell()
        return math.floor(min(rh * 0.45, cw * 0.4)) + 0.5

    def _rect(self, col: int, day: int) -> QRectF:
        """Cells start on whole pixels, so every dot sits the same way on the pixel
        grid whatever the column width."""
        cw, rh = self._cell()
        left = LEFT + round(col * cw)
        top = TOP + round((day - 1) * rh)
        return QRectF(left, top, LEFT + round((col + 1) * cw) - left,
                      TOP + round(day * rh) - top)

    def _date_at(self, pos: QPointF) -> Optional[date]:
        cw, rh = self._cell()
        col = int((pos.x() - LEFT) // cw)
        row = int((pos.y() - TOP) // rh)
        if pos.x() < LEFT or pos.y() < TOP or not 0 <= col < len(self._columns) or not 0 <= row < 31:
            return None
        y, m = self._columns[col]
        try:
            d = date(y, m, row + 1)
        except ValueError:
            return None
        return d if self.in_year(d) else None

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------
    def _month_font(self, width: float) -> QFont:
        """The largest font that fits every month name in a column."""
        font = QFont(self.font())
        font.setWeight(QFont.Weight.DemiBold)
        names = [date(2001, m, 1).strftime("%b").upper() for m in range(1, 13)]
        for size in range(18, 7, -1):
            font.setPixelSize(size)
            fm = QFontMetricsF(font)
            if max(fm.horizontalAdvance(n) for n in names) <= width - 4:
                break
        return font

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        cw, rh = self._cell()
        today = date.today()
        year_font = QFont(self.font())
        year_font.setPixelSize(10)
        month_font = self._month_font(cw)
        self._number_font = QFont(self.font())
        self._number_font.setPixelSize(max(9, round(self._radius() * 1.06)))

        for col, (y, m) in enumerate(self._columns):
            x = LEFT + col * cw
            # Only the header text fades, so the month under the mouse stands out
            p.save()
            if self._hover_col is not None and col != self._hover_col:
                p.setOpacity(DIM)
            if col == 0 or m == 1:
                p.setFont(year_font)
                p.setPen(theme.q("faint"))
                p.drawText(QRectF(x, 0, cw, 14), Qt.AlignmentFlag.AlignCenter, str(y))
            p.setFont(month_font)
            p.setPen(theme.q("text" if col == self._hover_col else "muted"))
            p.drawText(QRectF(x, 14, cw, TOP - 16), Qt.AlignmentFlag.AlignCenter,
                       date(y, m, 1).strftime("%b").upper())
            p.restore()
            p.setFont(self._number_font)
            for day in range(1, 32):
                try:
                    d = date(y, m, day)
                except ValueError:
                    continue
                self._paint_dot(p, self._rect(col, day), d, today)

        # The split at the renewal date
        p.setPen(QPen(theme.q("accent"), 2))
        nxt = self.end + timedelta(days=1)
        for col, (y, m) in enumerate(self._columns):
            for split in (self.start, nxt):
                if (y, m) == (split.year, split.month) and split.day > 1:
                    r = self._rect(col, split.day)
                    p.drawLine(QPointF(r.left() + 2, r.top()), QPointF(r.right() - 2, r.top()))
        p.end()

    def _paint_dot(self, p: QPainter, cell: QRectF, d: date, today: date) -> None:
        # On a pixel's middle, so the dot (an odd 17px across) lines up crisply
        centre = QPointF(math.floor(cell.center().x()) + 0.5, math.floor(cell.center().y()) + 0.5)
        is_today = d == today
        # Today's dot is drawn smaller so its ring stays clear of the dots around it
        full = self._radius()
        radius = full - 1.5 if is_today else full
        inside = self.in_year(d)
        working = d.isoweekday() in self.working
        entry = self.leave.get(d)
        p.save()
        if not inside:
            p.setOpacity(p.opacity() * 0.25)
        elif self.can_pick and not self.can_pick(d):
            p.setOpacity(p.opacity() * 0.45)   # picking: this one cannot be chosen

        if d in self.highlight:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.q("text", 90))
            p.drawRoundedRect(cell.adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        if d in self.selected:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self.pick_colour) if self.pick_colour else theme.q("accent", 140))
            p.drawRoundedRect(cell.adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)

        path = dot_path(centre, radius)
        base = theme.q("faint") if working else theme.q("grid")
        p.fillPath(path, base)
        text_on = base
        if entry:
            colour = QColor(leave.BANK_COLOR if entry.kind == leave.BANK else leave.HOLIDAY_COLOR)
            if not working:
                colour = QColor(mix(colour.name(), theme.grid, 0.5))
            if entry.full:
                fill_share(p, path, 1.0, colour)
                text_on = colour
            else:
                length = days.base_target_minutes(d) or 480
                fill_share(p, path, max(0.05, min(1.0, entry.minutes / length)), colour)
        number = QColor(contrasting_text(text_on.name())) if working or entry else theme.q("faint")
        draw_centred(p, centre, str(d.day), number)
        if is_today:
            p.setPen(QPen(QColor(TODAY_RING), 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(centre, full, full)
        p.restore()

    # ------------------------------------------------------------------
    # Mouse
    # ------------------------------------------------------------------
    def mousePressEvent(self, event):
        d = self._date_at(event.position())
        if event.button() == Qt.MouseButton.RightButton:
            if d and d not in self.selected:
                self.selected = {d}
                self._anchor = d
                self.update()
                self.selection_changed.emit()
            self.context_menu.emit(event.globalPosition().toPoint())
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if d is None:
            if not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.clear_selection()
            return
        if not self._pickable(d):
            return
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier and self._anchor:
            lo, hi = sorted((self._anchor, d))
            run = {lo + timedelta(days=i) for i in range((hi - lo).days + 1)}
            self.selected |= {x for x in run if self._pickable(x)
                              and (x.isoweekday() in self.working or x in self.leave)}
        else:
            self._sweep = d not in self.selected
            if self._sweep:
                self.selected.add(d)
            else:
                self.selected.discard(d)
            self._anchor = d
        self.update()
        self.selection_changed.emit()

    def mouseMoveEvent(self, event):
        d = self._date_at(event.position())
        if (self._sweep is not None and event.buttons() & Qt.MouseButton.LeftButton and d
                and self._pickable(d)):
            before = d in self.selected
            if self._sweep:
                self.selected.add(d)
            else:
                self.selected.discard(d)
            if before != (d in self.selected):
                self.update()
                self.selection_changed.emit()
        if d:
            QToolTip.showText(event.globalPosition().toPoint(), self._tip(d), self)
        else:
            QToolTip.hideText()
        self._set_hover(d)
        cw, _ = self._cell()
        col = int((event.position().x() - LEFT) // cw)
        self._set_hover_col(col if 0 <= col < len(self._columns) else None)

    def _set_hover_col(self, col: Optional[int]) -> None:
        if col != self._hover_col:
            self._hover_col = col
            self.update()

    def leaveEvent(self, event):
        self._set_hover(None)
        self._set_hover_col(None)
        super().leaveEvent(event)

    def _set_hover(self, d: Optional[date]) -> None:
        if d != self._hover:
            self._hover = d
            self.hovered.emit(d)

    def _pickable(self, d: date) -> bool:
        return self.can_pick is None or self.can_pick(d)

    def mouseReleaseEvent(self, event):
        self._sweep = None

    def mouseDoubleClickEvent(self, event):
        d = self._date_at(event.position())
        if d and self._pickable(d):
            self.selected.add(d)
            self.update()
            self.selection_changed.emit()
            self.activated.emit(d)

    def _tip(self, d: date) -> str:
        text = d.strftime("%A %d %B %Y")
        entry = self.leave.get(d)
        if entry:
            kind = "Bank holiday" if entry.kind == leave.BANK else "Holiday"
            text += f"\n{kind}, {leave.fmt_amount(entry)}"
        if d.isoweekday() not in self.working:
            text += "\nNot a working day"
        if d == date.today():
            text += "\nToday"
        return text
