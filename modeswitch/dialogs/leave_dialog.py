"""
Leave page — opened with the Leave button under the review panel's project table.

Left:  the leave year as dots (LeaveGrid), with buttons to add a holiday or bank
       holiday to the selected dots, set part days, remove, and copy the dates.
Right: renewal date, entitlement and bonus limit; what has been taken, booked and
       is left; the bonus-day calculator; and the bookings, each with its bonus tick.
"""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Optional

from PyQt6.QtCore import QDate, QEvent, QMimeData, QPointF, Qt, QTimer
from PyQt6.QtGui import QAction, QColor, QCursor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QMenu, QMessageBox,
    QPushButton, QRadioButton, QSpinBox, QTableWidget, QTableWidgetItem, QToolButton,
    QToolTip, QVBoxLayout, QWidget,
)

from modeswitch import days, leave
from modeswitch.db import models
from modeswitch.theme import current as theme
PALE_GOLD = "#fff0b3"   # a free day in the allowance graphic
LIST_ROW_H = 24          # rows of the holiday list (Qt's usual is 30)
STRIKE = "#7a7a7a"      # the line through a day taken

from modeswitch.widgets.leave_grid import LeaveGrid, TODAY_RING, dot_path, fill_share


def _qdate(d: date) -> QDate:
    return QDate(d.year, d.month, d.day)


def _pydate(q: QDate) -> date:
    return date(q.year(), q.month(), q.day())


def _range_text(dates: list[date]) -> str:
    if not dates:
        return ""
    if len(dates) == 1:
        return dates[0].strftime("%a %d %b %Y")
    return f"{dates[0].strftime('%a %d %b')} – {dates[-1].strftime('%a %d %b %Y')}"


class _Swatch(QWidget):
    """A legend dot."""

    def __init__(self, colour: str, ring: bool = False, half: bool = False, parent=None):
        super().__init__(parent)
        self.setFixedSize(14, 14)
        self._colour, self._ring, self._half = colour, ring, half

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.q("faint"))
        p.drawEllipse(2, 2, 10, 10)
        if self._ring:
            p.setPen(QColor(self._colour))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(1, 1, 12, 12)
        else:
            p.setBrush(QColor(self._colour))
            if self._half:
                p.drawPie(2, 2, 10, 10, 90 * 16, -180 * 16)
            else:
                p.drawEllipse(2, 2, 10, 10)
        p.end()


class _AmountRow(QWidget):
    """Full day, or a number of hours off each day."""

    def __init__(self, minutes: Optional[int] = None, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.full = QRadioButton("Full day")
        self.part = QRadioButton("Part day:")
        self.hours = QDoubleSpinBox()
        self.hours.setRange(0.25, 12)
        self.hours.setSingleStep(0.25)
        self.hours.setDecimals(2)
        self.hours.setSuffix(" h")
        self.hours.setToolTip("Hours off each day. Type a number or use the mouse wheel")
        half = days.base_target_minutes(None) / 60 / 2
        self.hours.setValue(minutes / 60 if minutes else half)
        row.addWidget(self.full)
        row.addWidget(self.part)
        row.addWidget(self.hours)
        row.addStretch()
        (self.full if minutes is None else self.part).setChecked(True)
        self.hours.setEnabled(minutes is not None)
        self.part.toggled.connect(self.hours.setEnabled)

    def minutes(self) -> Optional[int]:
        return None if self.full.isChecked() else round(self.hours.value() * 60)


class AddHolidayDialog(QDialog):
    """Opened before the days are chosen, beside the leave page rather than over it.
    The days are picked on the leave page's dots and listed here as they change;
    for a holiday it also asks how much of each day, when it was booked, and whether
    booking ahead earns a bonus day."""

    def __init__(self, kind: str, summary: leave.YearSummary, parent=None):
        super().__init__(parent)
        self.kind = kind
        holiday = kind == leave.HOLIDAY
        self.setWindowTitle("Add holiday" if holiday else "Add bank holiday")
        self.setModal(False)
        self.setMinimumWidth(380)
        self.dates: list[date] = []
        self._summary = summary
        self._bonus_touched = False
        form = QFormLayout(self)

        intro = QLabel("Click the days on the leave page: Shift-click for a run, drag to"
                       " sweep, click again to drop one.")
        intro.setWordWrap(True)
        intro.setProperty("role", "muted")
        form.addRow(intro)
        self._days_label = QLabel()
        self._days_label.setWordWrap(True)
        form.addRow("Days", self._days_label)

        self.amount = self.booked_on = self.bonus = self.hint = None
        if holiday:
            self.amount = _AmountRow()
            form.addRow("Each day", self.amount)

            self.booked_on = QDateEdit(_qdate(date.today()))
            self.booked_on.setDisplayFormat("ddd dd MMM yyyy")
            self.booked_on.setCalendarPopup(True)
            self.booked_on.setToolTip("When the holiday was booked. Back-dated holidays can"
                                      " be given the day they were really booked")
            self.booked_on.dateChanged.connect(self._update_bonus)
            form.addRow("Booked on", self.booked_on)

            self.bonus = QCheckBox("Booked a month or more ahead: earns a bonus day")
            self.bonus.setToolTip("Ticked by itself when the first day is at least a month"
                                  " after booking. Change it if it should be different")
            self.bonus.clicked.connect(self._on_bonus_clicked)
            form.addRow("", self.bonus)
            self.hint = QLabel()
            self.hint.setProperty("role", "muted")
            self.hint.setWordWrap(True)
            form.addRow("", self.hint)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        self._ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self._ok.setText(self.windowTitle())
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.set_dates([])

    def set_dates(self, dates: list[date]) -> None:
        self.dates = dates
        n = len(dates)
        noun = "working day" if self.kind == leave.HOLIDAY else "day"
        self._days_label.setText(f"{_range_text(dates)}  ({n} {noun}{'s' * (n != 1)})"
                                 if dates else "None chosen yet")
        self._ok.setEnabled(bool(dates))
        if self.bonus:
            self._update_bonus()
        self.adjustSize()   # the hint can wrap onto another line

    def _on_bonus_clicked(self) -> None:
        self._bonus_touched = True
        self._update_bonus()

    def _update_bonus(self) -> None:
        booked = _pydate(self.booked_on.date())
        rule = f"A bonus needs it to start on or after {leave.bonus_from(booked):%a %d %b %Y}."
        if not self.dates:
            if not self._bonus_touched:
                self.bonus.setChecked(False)
            self.hint.setText(rule)
            return
        first = self.dates[0]
        if not self._bonus_touched:
            self.bonus.setChecked(leave.earns_bonus(first, booked))
        ahead = (first - booked).days
        when = (f"The first day is {ahead} days after booking. " if ahead >= 0
                else "The first day is before the booking date. ")
        s = self._summary
        if self.bonus.isChecked() and s.bonus_booked >= s.bonus_limit:
            rule += (f" You already have {s.bonus_limit} of {s.bonus_limit} bonus days"
                     " this leave year, so this one adds nothing.")
        else:
            rule += f" Bonus days this leave year: {s.bonus_earned} of {s.bonus_limit}."
        self.hint.setText(when + rule)

    def values(self) -> tuple[Optional[int], str, bool]:
        return (self.amount.minutes(), _pydate(self.booked_on.date()).isoformat(),
                self.bonus.isChecked())


class EditDialog(QDialog):
    """Edit days already off: full day or hours, and for holidays, when the booking
    was made and whether it earns a bonus day. Booking details apply to the whole
    booking, not only the chosen days."""

    def __init__(self, dates: list[date], off: dict[date, "models.LeaveDay"],
                 bookings: dict[int, "models.LeaveBooking"], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit")
        self.setMinimumWidth(380)
        form = QFormLayout(self)
        n = len(dates)
        form.addRow("Days", QLabel(f"{_range_text(dates)}  ({n} day{'s' * (n != 1)})"))

        minutes = {off[d].minutes for d in dates}
        self.amount = _AmountRow(next(iter(minutes)))
        form.addRow("Each day", self.amount)
        if len(minutes) > 1:
            mixed = QLabel("These days differ; what is chosen here applies to all of them.")
            mixed.setProperty("role", "muted")
            mixed.setWordWrap(True)
            form.addRow("", mixed)

        # The bookings the chosen holidays belong to
        ids = sorted({off[d].booking_id for d in dates if off[d].booking_id in bookings},
                     key=lambda b: bookings[b].booked_on)
        self.booking_ids = ids
        self.booked_on = self.bonus = None
        if ids:
            whole = sorted(d for d, e in off.items() if e.booking_id in ids)
            first = whole[0]
            if len(ids) == 1:
                booking = bookings[ids[0]]
                label = QLabel(f"{_range_text(whole)}  ({len(whole)} day{'s' * (len(whole) != 1)})")
                label.setWordWrap(True)
                form.addRow("Booking", label)
                self.booked_on = QDateEdit(_qdate(date.fromisoformat(booking.booked_on)))
                self.booked_on.setDisplayFormat("ddd dd MMM yyyy")
                self.booked_on.setCalendarPopup(True)
                self.booked_on.setToolTip("When the holiday was booked")
                form.addRow("Booked on", self.booked_on)
            else:
                label = QLabel(f"{len(ids)} bookings")
                form.addRow("Booking", label)
            self.bonus = QCheckBox("Earns a bonus day")
            self.bonus.setToolTip("Tick if booking this holiday earns one of the year's bonus"
                                  " days. This changes the whole booking")
            ticks = {bookings[b].bonus for b in ids}
            if len(ticks) > 1:
                self.bonus.setTristate(True)
                self.bonus.setCheckState(Qt.CheckState.PartiallyChecked)
            else:
                self.bonus.setChecked(ticks.pop())
            self.bonus.stateChanged.connect(lambda _: self.bonus.setTristate(False))
            form.addRow("", self.bonus)
            self.hint = QLabel()
            self.hint.setProperty("role", "muted")
            self.hint.setWordWrap(True)
            form.addRow("", self.hint)
            self._first = first
            if self.booked_on:
                self.booked_on.dateChanged.connect(self._update_hint)
            self._update_hint()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _update_hint(self) -> None:
        if self.booked_on:
            booked = _pydate(self.booked_on.date())
            ahead = (self._first - booked).days
            earns = leave.earns_bonus(self._first, booked)
            self.hint.setText(
                f"Booked {ahead} days before the first day, so by the rule it"
                f" {'earns' if earns else 'does not earn'} a bonus day. The tick decides.")
        else:
            self.hint.setText("Ticking or unticking changes every booking these days are in.")

    def bonus_choice(self) -> Optional[bool]:
        """True or False to set, None to leave as it is (mixed and untouched)."""
        if not self.bonus or self.bonus.checkState() == Qt.CheckState.PartiallyChecked:
            return None
        return self.bonus.isChecked()


class AllowanceDialog(QDialog):
    """Renewal date, entitlement and bonus limit. Saved as they change."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Allowance")
        form = QFormLayout(self)
        month, day = leave.renewal()
        self.renewal = QDateEdit(QDate(2001, month, day))
        self.renewal.setDisplayFormat("d MMMM")
        self.renewal.setToolTip("The day the leave year starts again each year")
        form.addRow("Renews on", self.renewal)
        self.entitlement = QSpinBox()
        self.entitlement.setRange(0, 100)
        self.entitlement.setSuffix(" days")
        self.entitlement.setToolTip("Holiday days a year, before bonus days")
        self.entitlement.setValue(round(leave.entitlement()))
        form.addRow("Entitlement", self.entitlement)
        self.limit = QSpinBox()
        self.limit.setRange(0, 30)
        self.limit.setSuffix(" days")
        self.limit.setToolTip("The most bonus days a leave year can earn")
        self.limit.setValue(leave.bonus_limit())
        form.addRow("Bonus limit", self.limit)
        self.renewal.dateChanged.connect(self._save)
        self.entitlement.valueChanged.connect(self._save)
        self.limit.valueChanged.connect(self._save)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.accept)
        form.addRow(close)

    def _save(self, *_) -> None:
        q = self.renewal.date()
        models.set_setting("leave_renewal", f"{q.month():02d}-{q.day():02d}")
        models.set_setting("leave_entitlement", str(self.entitlement.value()))
        models.set_setting("leave_bonus_limit", str(self.limit.value()))


class AllowanceGraphic(QWidget):
    """The year's allowance as dots, four to a row: one per day of entitlement, then
    a row for the bonus days, dashed until earned. Days are filled in
    order: pale yellow is free, bright yellow booked, and a diagonal line through
    one means taken. Bonus days not yet earned are dashed outlines."""

    PER_ROW, SIZE, GAP = 4, 13, 4

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tip = ""
        self._slots: list[tuple[bool, float, float, float, bool]] = []
        self.setFixedSize(self.PER_ROW * (self.SIZE + self.GAP), self.SIZE)

    def set_summary(self, s: leave.YearSummary) -> None:
        """Each slot: (bonus, size, taken, booked, earned), shares of one day."""
        slots = []
        whole = int(s.entitlement)
        sizes = [1.0] * whole + ([s.entitlement - whole] if s.entitlement > whole else [])
        slots += [(False, size, True) for size in sizes]
        slots += [(True, 1.0, k < s.bonus_earned) for k in range(s.bonus_limit)]
        self._entitlement_count = len(sizes)
        taken, booked = s.taken, s.booked
        self._slots = []
        for bonus, size, earned in slots:
            room = size if earned else 0.0
            t = min(room, taken)
            taken -= t
            b = min(room - t, booked)
            booked -= b
            self._slots.append((bonus, size, t, b, earned))
        rows = -(-self._entitlement_count // self.PER_ROW) + -(-s.bonus_limit // self.PER_ROW)
        step = self.SIZE + self.GAP
        self.setFixedSize(self.PER_ROW * step, rows * step + 4)
        fd = leave.fmt_days
        self.tip = (f"{fd(s.taken + s.booked)} booked ({fd(s.taken)} taken), {fd(s.left)}"
                    f" remaining of {fd(s.allowance)}. Pale yellow is free, bright yellow"
                    " booked, struck through taken. The bottom row is bonus days, dashed"
                    " until earned.")
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        step = self.SIZE + self.GAP
        free = QColor(PALE_GOLD)
        booked_colour = QColor(leave.HOLIDAY_COLOR)
        y0 = 0.0
        for i, (bonus, size, taken, booked, earned) in enumerate(self._slots):
            k = i if not bonus else i - self._entitlement_count
            if bonus and k == 0:
                y0 = (-(-self._entitlement_count // self.PER_ROW)) * step + 4
            centre = QPointF((k % self.PER_ROW) * step + step / 2,
                             y0 + (k // self.PER_ROW) * step + step / 2)
            path = dot_path(centre, self.SIZE / 2)
            if not earned:
                pen = QPen(theme.q("faint"), 1.2, Qt.PenStyle.DashLine)
                pen.setDashPattern([2.0, 2.0])
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path)
                continue
            fill_share(p, path, size, free)
            if taken + booked > 0:
                fill_share(p, path, taken + booked, booked_colour)
            if taken > 0:
                self._strike(p, path, taken)
        p.end()

    @staticmethod
    def _strike(p: QPainter, path: QPainterPath, share: float) -> None:
        """A diagonal line through the taken share of a day."""
        box = path.boundingRect()
        p.save()
        clip = QPainterPath()
        if share >= 0.999:
            clip = path
        else:
            clip.moveTo(box.center())
            clip.arcTo(box.adjusted(-2, -2, 2, 2), 90, -share * 360)
            clip.closeSubpath()
            clip = clip.intersected(path)
        p.setClipPath(clip)
        p.setPen(QPen(QColor(STRIKE), 1.6))
        p.drawLine(QPointF(box.left(), box.bottom()), QPointF(box.right(), box.top()))
        p.restore()


class LeaveDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ModeSwitch - Leave")
        self.changed = False
        self._picker: Optional[AddHolidayDialog] = None   # open while days are picked
        self.start, self.end = leave.leave_year(date.today())
        self._summary: Optional[leave.YearSummary] = None
        self._build_ui()
        self._show_year()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QHBoxLayout(self)

        left = QVBoxLayout()
        nav = QHBoxLayout()
        prev = QToolButton()
        prev.setText("◀")
        prev.setFixedSize(26, 24)
        prev.setToolTip("The leave year before")
        prev.clicked.connect(lambda: self._step_year(-1))
        nxt = QToolButton()
        nxt.setText("▶")
        nxt.setFixedSize(26, 24)
        nxt.setToolTip("The leave year after")
        nxt.clicked.connect(lambda: self._step_year(1))
        self._year_label = QLabel()
        self._year_label.setStyleSheet("font-size: 14px; font-weight: 600;")
        this_year = QPushButton("This year")
        this_year.setToolTip("Back to the leave year today is in")
        this_year.clicked.connect(self._this_year)
        nav.addWidget(prev)
        nav.addWidget(self._year_label)
        nav.addWidget(nxt)
        nav.addSpacing(8)
        nav.addWidget(this_year)
        nav.addStretch()
        left.addLayout(nav)
        legend = QHBoxLayout()
        for colour, text, ring, half in (
                (leave.HOLIDAY_COLOR, "Holiday", False, False),
                (leave.HOLIDAY_COLOR, "Part day", False, True),
                (leave.BANK_COLOR, "Bank holiday", False, False),
                (TODAY_RING, "Today", True, False)):
            legend.addWidget(_Swatch(colour, ring, half))
            label = QLabel(text)
            label.setProperty("role", "muted")
            legend.addWidget(label)
            legend.addSpacing(6)
        legend.addStretch()
        left.addLayout(legend)

        self.grid = LeaveGrid()
        self.grid.selection_changed.connect(self._update_buttons)
        self.grid.activated.connect(lambda _: self._default_action())
        self.grid.context_menu.connect(self._show_menu)
        self.grid.hovered.connect(self._on_grid_hovered)
        left.addWidget(self.grid, stretch=1)


        actions = QHBoxLayout()
        self._add_btn = QPushButton("Add holiday…")
        self._add_btn.setToolTip("Book a holiday, then click its days on the dots")
        self._add_btn.clicked.connect(self._add_holiday)
        self._bank_btn = QPushButton("Add bank holiday…")
        self._bank_btn.setToolTip("Add bank holidays, then click their days on the dots")
        self._bank_btn.clicked.connect(self._add_bank)
        self._time_btn = QPushButton("Edit…")
        self._time_btn.setToolTip("Change the chosen days off: full day or hours, when the"
                                  " holiday was booked, and whether it earns a bonus day")
        self._time_btn.clicked.connect(self._edit)
        self._remove_btn = QPushButton("Remove")
        self._remove_btn.setToolTip("Make the chosen days working days again")
        self._remove_btn.clicked.connect(self._remove)
        fill = QPushButton("Fill bank holidays")
        fill.setToolTip("Add the usual England and Wales bank holidays for this leave"
                        " year. One-off holidays have to be added by hand")
        fill.clicked.connect(self._fill_bank)
        copy = QToolButton()
        copy.setText("Copy ▾")
        copy.setToolTip("Copy the dates as text and a table, to paste into Teams or an email."
                        " Laid out as the holiday list is: as booked, days or blocks")
        copy.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        copy.setStyleSheet("QToolButton { padding: 5px 10px; }"
                           " QToolButton::menu-indicator { image: none; }")
        menu = QMenu(copy)
        for text, which in (("Upcoming holidays", "upcoming"),
                            ("Holidays this leave year", "year"),
                            ("Chosen days", "selected")):
            act = QAction(text, menu)
            act.triggered.connect(lambda _, w=which: self._copy(w))
            menu.addAction(act)
        copy.setMenu(menu)
        for b in (self._add_btn, self._bank_btn, self._time_btn, self._remove_btn):
            actions.addWidget(b)
        actions.addStretch()
        left.addLayout(actions)
        more = QHBoxLayout()
        self._fill_btn, self._copy_btn = fill, copy
        allowance = QPushButton("Allowance…")
        allowance.setToolTip("Renewal date, entitlement and bonus limit")
        allowance.clicked.connect(self._open_allowance)
        more.addWidget(allowance)
        more.addWidget(fill)
        more.addWidget(copy)
        more.addStretch()
        left.addLayout(more)
        root.addLayout(left, stretch=1)

        right = QVBoxLayout()
        right.addWidget(self._build_summary_group())
        right.addWidget(self._build_bookings_group(), stretch=1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        view_label = QLabel("View")
        view_label.setProperty("role", "muted")
        row.addWidget(view_label)
        row.addWidget(self._view_toggle)
        row.addStretch()
        row.addWidget(close)
        right.addLayout(row)
        holder = QWidget()
        holder.setLayout(right)
        holder.setFixedWidth(360)
        right.setContentsMargins(0, 0, 0, 0)
        root.addWidget(holder)

    def _build_summary_group(self) -> QGroupBox:
        group = QGroupBox("Summary")
        row = QHBoxLayout(group)
        form = QFormLayout()
        self._sum_labels = {}
        for key, text, tip in (
                ("allowance", "Total allowance", "Entitlement plus bonus days earned"),
                ("bonus", "Bonus days earned", "Bonus days earned this leave year, of the"
                                               " most it can earn"),
                ("booked", "Booked", "All holiday booked this leave year, taken or still"
                                     " to come"),
                ("taken", "Taken", "Holiday up to and including today"),
                ("left", "Remaining", "Total allowance less everything booked")):
            label = QLabel()
            label.setToolTip(tip)
            name = QLabel(text)
            name.setToolTip(tip)
            name.setProperty("role", "muted")
            form.addRow(name, label)
            self._sum_labels[key] = label
        self._sum_labels["left"].setStyleSheet("font-size: 14px; font-weight: 600;")
        row.addLayout(form, stretch=1)
        self._graphic = AllowanceGraphic()
        row.addWidget(self._graphic, alignment=Qt.AlignmentFlag.AlignVCenter)
        return group

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def _open_allowance(self) -> None:
        before = leave.renewal()
        AllowanceDialog(self).exec()
        self.changed = True
        if leave.renewal() != before:
            self._this_year()
        else:
            self._refresh()

    # ------------------------------------------------------------------
    # Year
    # ------------------------------------------------------------------
    def _this_year(self) -> None:
        self.start, self.end = leave.leave_year(date.today())
        self._show_year()

    def _step_year(self, n: int) -> None:
        pivot = self.end + timedelta(days=1) if n > 0 else self.start - timedelta(days=1)
        self.start, self.end = leave.leave_year(pivot)
        self._show_year()

    def _show_year(self) -> None:
        self._year_label.setText(
            f"Leave year {leave.year_label(self.start, self.end)}   "
            f"<span style='color:{theme.muted}; font-weight: normal; font-size: 12px'>"
            f"{self.start.strftime('%d %b %Y')} – {self.end.strftime('%d %b %Y')}</span>")
        self.grid.set_year(self.start, self.end)
        self._refresh()

    def _refresh(self) -> None:
        self.grid.reload()
        s = self._summary = leave.summarise(self.start, self.end)
        bonus = f"  ({leave.fmt_days(s.entitlement)} + {s.bonus_earned} bonus)" \
            if s.bonus_earned else ""
        self._sum_labels["allowance"].setText(leave.days_text(s.allowance) + bonus)
        self._sum_labels["bonus"].setText(f"{s.bonus_earned} / {s.bonus_limit}")
        self._sum_labels["booked"].setText(leave.days_text(s.taken + s.booked))
        self._sum_labels["taken"].setText(leave.days_text(s.taken))
        colour = theme.debit if s.left < 0 else theme.text
        self._sum_labels["left"].setText(
            f"<span style='color:{colour}'>{leave.days_text(s.left)}</span>")
        self._graphic.set_summary(s)
        bonus_tip = self._bonus_tip()
        self._graphic.setToolTip(self._graphic.tip + "\n\n" + bonus_tip)
        self._fill_bookings()
        self._update_buttons()

    def _bonus_tip(self) -> str:
        s = self._summary
        today = date.today()
        text = (f"Bonus days: {s.bonus_earned} of {s.bonus_limit} earned this leave year. A"
                " holiday booked a month or more ahead earns one. Booked today, it would"
                f" need to start on or after {leave.bonus_from(today):%a %d %b %Y}.")
        if s.bonus_booked >= s.bonus_limit:
            text += " This leave year already has all its bonus days."
        return text

    def _build_bookings_group(self) -> QGroupBox:
        group = QGroupBox("Holidays")
        vbox = QVBoxLayout(group)

        # How the list is grouped: as booked, single days, or blocks of adjacent days
        # Built here, shown at the bottom of the page beside Close
        self._view_toggle = QWidget()
        toggle = QHBoxLayout(self._view_toggle)
        toggle.setContentsMargins(0, 0, 0, 0)
        toggle.setSpacing(0)
        self._view_buttons = QButtonGroup(self)
        self._view_buttons.setExclusive(True)
        chosen = models.get_setting("leave_view", "booked")
        tips = {"booked": "One line per booking, with its bonus tick. Empty lines at the"
                          " bottom: one for each day left to book",
                "days": "One line per day off",
                "blocks": "Days next to each other joined into one line, across weekends"
                          " and bank holidays"}
        for n, (key, label) in enumerate(leave.VIEWS):
            b = QToolButton()
            b.setText(label)
            b.setCheckable(True)
            b.setChecked(key == chosen)
            b.setToolTip(tips[key] + ". Copy uses the same layout")
            radius = ("border-top-left-radius: 4px; border-bottom-left-radius: 4px;" if n == 0
                      else "border-top-right-radius: 4px; border-bottom-right-radius: 4px;"
                      if n == len(leave.VIEWS) - 1 else "")
            b.setStyleSheet(f"QToolButton {{ padding: 3px 10px; border-radius: 0; {radius} }}"
                            f" QToolButton:checked {{ background: {theme.accent};"
                            f" color: white; border-color: {theme.accent}; }}")
            b.setProperty("view", key)
            self._view_buttons.addButton(b)
            toggle.addWidget(b)
        self._view_buttons.buttonClicked.connect(self._on_view_chosen)

        self._bookings = QTableWidget()
        self._bookings.setColumnCount(4)
        self._bookings.verticalHeader().setVisible(False)
        self._bookings.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        # No scrolling: the list is as tall as the longest it can be (the Days view
        # of a full allowance), with shorter rows so the page does not grow much
        self._bookings.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._bookings.verticalHeader().setMinimumSectionSize(LIST_ROW_H)
        self._bookings.verticalHeader().setDefaultSectionSize(LIST_ROW_H)
        header = self._bookings.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._bookings.setColumnWidth(1, 44)
        self._bookings.setColumnWidth(2, 46)
        self._bookings.setColumnWidth(3, 30)
        self._bookings.itemChanged.connect(self._on_booking_item_changed)
        # Hovering a line lights up its days on the calendar, and the other way round
        self._bookings.setMouseTracking(True)
        self._bookings.cellEntered.connect(self._on_booking_hovered)
        self._bookings.viewport().installEventFilter(self)
        self._hot_rows: set[int] = set()
        vbox.addWidget(self._bookings, stretch=1)
        return group

    def _view(self) -> str:
        b = self._view_buttons.checkedButton()
        return b.property("view") if b else "booked"

    def _on_view_chosen(self, button) -> None:
        models.set_setting("leave_view", button.property("view"))
        self._fill_bookings()

    def _fill_bookings(self) -> None:
        view = self._view()
        t = self._bookings
        t.blockSignals(True)
        t.setRowCount(0)
        self._hot_rows = set()
        heads = {"booked": ["Booking", "Days", "Bonus", ""],
                 "days": ["Day", "", "", ""],
                 "blocks": ["Dates", "Days", "", ""]}[view]
        t.setHorizontalHeaderLabels(heads)
        t.setColumnHidden(1, view == "days")    # every line is one day
        t.setColumnHidden(2, view != "booked")  # the bonus belongs to a booking
        if view == "booked":
            t.horizontalHeaderItem(2).setToolTip(
                "Ticked: this booking earns a bonus day. Ticked by itself when booked a"
                " month or more ahead; change it here if needed.\n\n" + self._bonus_tip())

        entries = [e for e in models.get_leave_between(self.start.isoformat(), self.end.isoformat())
                   if e.kind == leave.HOLIDAY]
        bookings = models.get_bookings()
        for line in leave.rows(entries, view):
            row = t.rowCount()
            t.insertRow(row)
            item = QTableWidgetItem(line.text)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            item.setData(Qt.ItemDataRole.UserRole, line.booking_id)
            item.setData(Qt.ItemDataRole.UserRole + 1, line.dates)
            booking = bookings.get(line.booking_id)
            tip = line.text
            if booking:
                tip += f"\nBooked on {date.fromisoformat(booking.booked_on):%a %d %b %Y}"
            item.setToolTip(tip)
            t.setItem(row, 0, item)
            amount = QTableWidgetItem(leave.fmt_days(line.amount))
            amount.setFlags(Qt.ItemFlag.ItemIsEnabled)
            amount.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            t.setItem(row, 1, amount)
            tick = QTableWidgetItem()
            if view == "booked" and booking:
                tick.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                tick.setCheckState(Qt.CheckState.Checked if booking.bonus
                                   else Qt.CheckState.Unchecked)
                ahead = (line.dates[0] - date.fromisoformat(booking.booked_on)).days
                tick.setToolTip(f"Booked {ahead} days ahead")
            else:
                tick.setFlags(Qt.ItemFlag.ItemIsEnabled)
            t.setItem(row, 2, tick)
            delete = QPushButton("✕")
            delete.setStyleSheet("QPushButton:hover { color: #a01010; }")
            if view == "booked" and booking:
                delete.setToolTip("Cancel this holiday")
                delete.clicked.connect(lambda _, b=booking, d=line.dates: self._delete_booking(b, d))
            else:
                delete.setToolTip("Cancel these days" if len(line.dates) > 1 else "Cancel this day")
                delete.clicked.connect(lambda _, d=line.dates: self._delete_days(d))
            t.setCellWidget(row, 3, delete)

        if view == "booked":
            # One empty line for each day still to book
            for _ in range(math.ceil(max(0.0, self._summary.left) - 1e-9)):
                row = t.rowCount()
                t.insertRow(row)
                for col in range(3):
                    blank = QTableWidgetItem()
                    blank.setFlags(Qt.ItemFlag.NoItemFlags)
                    t.setItem(row, col, blank)
        t.blockSignals(False)
        self._size_list()
        self._on_grid_hovered(self.grid._hover)

    def _size_list(self) -> None:
        """Tall enough for a whole allowance listed day by day (entitlement plus the
        most bonus days), or for every line if there are somehow more."""
        s, t = self._summary, self._bookings
        lines = max(math.ceil(s.entitlement) + s.bonus_limit, t.rowCount(), 1)
        t.setFixedHeight(t.horizontalHeader().sizeHint().height() + lines * LIST_ROW_H
                         + 2 * t.frameWidth())

    def _on_booking_hovered(self, row: int, _col: int) -> None:
        item = self._bookings.item(row, 0)
        self._highlight(set(item.data(Qt.ItemDataRole.UserRole + 1) or []) if item else set())

    def _highlight(self, dates: set) -> None:
        if dates != self.grid.highlight:
            self.grid.highlight = dates
            self.grid.update()

    def _on_grid_hovered(self, d) -> None:
        """Light up the lines in the list that hold the day under the mouse."""
        t = self._bookings
        rows = set()
        if d is not None:
            for row in range(t.rowCount()):
                item = t.item(row, 0)
                if item and d in (item.data(Qt.ItemDataRole.UserRole + 1) or []):
                    rows.add(row)
        if rows == self._hot_rows:
            return
        t.blockSignals(True)   # a colour change would otherwise read as a ticked box
        for row in self._hot_rows | rows:
            for col in range(3):
                item = t.item(row, col)
                if item:
                    item.setData(Qt.ItemDataRole.BackgroundRole,
                                 theme.q("text", 45) if row in rows else None)
        t.blockSignals(False)
        self._hot_rows = rows
        if rows:
            t.scrollToItem(t.item(min(rows), 0))

    def eventFilter(self, obj, event):
        if obj is self._bookings.viewport() and event.type() == QEvent.Type.Leave:
            self._highlight(set())
        return super().eventFilter(obj, event)

    def _on_booking_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() != 2 or self._view() != "booked":
            return
        booking_id = self._bookings.item(item.row(), 0).data(Qt.ItemDataRole.UserRole)
        if booking_id is None:
            return
        models.set_booking_bonus(booking_id, item.checkState() == Qt.CheckState.Checked)
        self._mark_changed(refresh=False)
        QTimer.singleShot(0, self._refresh)   # once the table has finished with the click

    def _delete_booking(self, booking, dates: list[date]) -> None:
        if QMessageBox.question(
                self, "Cancel holiday",
                f"Cancel the holiday on {_range_text(dates)}?\n"
                "Those days become working days again.") != QMessageBox.StandardButton.Yes:
            return
        models.delete_booking(booking.id)
        self._mark_changed()

    def _delete_days(self, dates: list[date]) -> None:
        n = len(dates)
        if QMessageBox.question(
                self, "Cancel holiday",
                f"Cancel the holiday on {_range_text(dates)} ({n} day{'s' * (n != 1)})?\n"
                "Those days become working days again.") != QMessageBox.StandardButton.Yes:
            return
        models.remove_leave([d.isoformat() for d in dates])
        self._mark_changed()

    # ------------------------------------------------------------------
    # Acting on the chosen dots
    # ------------------------------------------------------------------
    def _chosen(self) -> tuple[list[date], list[date], list[date]]:
        """(all chosen, free working days, days already off)"""
        chosen = self.grid.selected_dates()
        off = [d for d in chosen if d in self.grid.leave]
        free = [d for d in chosen if d not in self.grid.leave and leave.is_working_day(d)]
        return chosen, free, off

    def _update_buttons(self) -> None:
        if self._picker:
            self._picker.set_dates(self.grid.selected_dates())
            for b in (self._add_btn, self._bank_btn, self._time_btn, self._remove_btn,
                      self._fill_btn):
                b.setEnabled(False)
            return
        _, _, off = self._chosen()
        self._add_btn.setEnabled(True)
        self._bank_btn.setEnabled(True)
        self._fill_btn.setEnabled(True)
        self._time_btn.setEnabled(bool(off))
        self._remove_btn.setEnabled(bool(off))

    def _default_action(self) -> None:
        """Double-click a day already off to edit it. Never adds a day off."""
        if self._picker:
            return
        _, _, off = self._chosen()
        if off:
            self._edit()

    def _show_menu(self, pos) -> None:
        if self._picker:
            return
        menu = QMenu(self)
        for button in (self._time_btn, self._remove_btn):
            act = menu.addAction(button.text())
            act.setEnabled(button.isEnabled())
            act.triggered.connect(button.click)
        menu.addSeparator()
        menu.addAction("Copy chosen days").triggered.connect(lambda: self._copy("selected"))
        menu.addAction("Clear choice").triggered.connect(self.grid.clear_selection)
        menu.exec(pos)

    # ------------------------------------------------------------------
    # Adding: the panel opens first, beside this page, then the days are picked
    # ------------------------------------------------------------------
    def _add_holiday(self) -> None:
        self._start_picking(leave.HOLIDAY)

    def _add_bank(self) -> None:
        self._start_picking(leave.BANK)

    def _start_picking(self, kind: str) -> None:
        if self._picker:
            self._picker.raise_()
            return
        if kind == leave.HOLIDAY:
            # Working days with nothing off yet
            self.grid.can_pick = lambda d: (d not in self.grid.leave
                                            and leave.is_working_day(d))
        else:
            self.grid.can_pick = lambda d: (d not in self.grid.leave
                                            or self.grid.leave[d].kind != leave.BANK)
        self._picker = AddHolidayDialog(kind, self._summary, self)
        self._picker.accepted.connect(self._finish_picking)
        self._picker.finished.connect(self._end_picking)
        self.grid.pick_colour = leave.HOLIDAY_COLOR if kind == leave.HOLIDAY else leave.BANK_COLOR
        self.grid.clear_selection()
        self._picker.adjustSize()
        self._place_beside(self._picker)
        self._picker.show()
        self._update_buttons()

    def _place_beside(self, panel: QDialog) -> None:
        """To the right of this page if there is room, else to the left, so the dots
        stay in view."""
        me = self.frameGeometry()
        screen = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        w, h = panel.width(), panel.height()
        if me.right() + 8 + w <= screen.right():
            x = me.right() + 8
        elif me.left() - 8 - w >= screen.left():
            x = me.left() - 8 - w
        else:
            x = screen.right() - w
        y = max(screen.top(), min(me.top(), screen.bottom() - h))
        panel.move(x, y)

    def _finish_picking(self) -> None:
        panel = self._picker
        dates = [d.isoformat() for d in panel.dates]
        if panel.kind == leave.HOLIDAY:
            minutes, booked_on, bonus = panel.values()
            models.add_holiday(dates, minutes, booked_on, bonus)
        else:
            booked = [d for d in panel.dates
                      if d in self.grid.leave and self.grid.leave[d].kind == leave.HOLIDAY]
            if booked and QMessageBox.question(
                    self, "Bank holiday",
                    f"{len(booked)} of these days are booked as holiday. Make them bank"
                    " holidays instead?") != QMessageBox.StandardButton.Yes:
                dates = [d.isoformat() for d in panel.dates if d not in booked]
            models.add_bank_holidays(dates)
        self.changed = True

    def _end_picking(self) -> None:
        self._picker.deleteLater()
        self._picker = None
        self.grid.can_pick = None
        self.grid.pick_colour = None
        self.grid.clear_selection()
        self._refresh()

    def _edit(self) -> None:
        _, _, off = self._chosen()
        if not off:
            return
        dialog = EditDialog(off, self.grid.leave, models.get_bookings(), self)
        if not dialog.exec():
            return
        models.set_leave_minutes([d.isoformat() for d in off], dialog.amount.minutes())
        bonus = dialog.bonus_choice()
        for booking_id in dialog.booking_ids:
            if bonus is not None:
                models.set_booking_bonus(booking_id, bonus)
            if dialog.booked_on:
                models.set_booking_booked_on(booking_id,
                                             _pydate(dialog.booked_on.date()).isoformat())
        self._mark_changed()

    def _remove(self) -> None:
        _, _, off = self._chosen()
        if not off:
            return
        if QMessageBox.question(
                self, "Remove",
                f"Make {len(off)} day{'s' * (len(off) != 1)} off ({_range_text(off)})"
                " working days again?") != QMessageBox.StandardButton.Yes:
            return
        models.remove_leave([d.isoformat() for d in off])
        self.grid.clear_selection()
        self._mark_changed()

    def _fill_bank(self) -> None:
        found = leave.bank_holidays_between(self.start, self.end)
        new = [d for d in found if d not in self.grid.leave]
        if not new:
            QMessageBox.information(self, "Bank holidays",
                                    "This leave year already has all the usual bank holidays.")
            return
        listing = "\n".join(d.strftime("%a %d %b %Y") for d in new)
        if QMessageBox.question(
                self, "Bank holidays",
                f"Add these England and Wales bank holidays?\n\n{listing}"
        ) != QMessageBox.StandardButton.Yes:
            return
        models.add_bank_holidays([d.isoformat() for d in new])
        self._mark_changed()

    def _mark_changed(self, refresh: bool = True) -> None:
        self.changed = True
        if refresh:
            self._refresh()

    # ------------------------------------------------------------------
    # Copy
    # ------------------------------------------------------------------
    def _copy(self, which: str) -> None:
        entries = models.get_leave_between(self.start.isoformat(), self.end.isoformat())
        label = leave.year_label(self.start, self.end)
        if which == "upcoming":
            today = date.today().isoformat()
            entries = [e for e in entries if e.kind == leave.HOLIDAY and e.date >= today]
            title = "Upcoming holiday"
        elif which == "selected":
            chosen = {d.isoformat() for d in self.grid.selected_dates()}
            entries = [e for e in entries if e.date in chosen]
            title = "Holiday"
        else:
            entries = [e for e in entries if e.kind == leave.HOLIDAY]
            title = f"Holiday {label}"
        if not entries:
            QMessageBox.information(self, "Copy", "There are no days off to copy.")
            return
        text, table = leave.share_text(entries, title, self._view())
        mime = QMimeData()
        mime.setText(text)
        mime.setHtml(table)
        QApplication.clipboard().setMimeData(mime)
        self._flash_copied()

    def _flash_copied(self) -> None:
        QToolTip.showText(QCursor.pos(), "Copied: paste into Teams or an email", self)
