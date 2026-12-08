"""
Leave: the leave year, what has been taken and booked, bonus days for booking
ahead, bank holidays, and the dates as text to share. No Qt in here.

Holidays and bank holidays are stored per day (models.LeaveDay). A day counts as
the share of that day's working length taken off: a full day is 1, 4h of an 8h
day is 0.5. Days off on non-working days count for nothing.
"""
from __future__ import annotations

import html
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

from modeswitch import days
from modeswitch.db import models
from modeswitch.db.models import LeaveDay

HOLIDAY, BANK = "holiday", "bank"
HOLIDAY_COLOR = "#ffd34d"   # the sun button's gold
BANK_COLOR = "#b8860b"      # a darker gold


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def renewal() -> tuple[int, int]:
    """(month, day) the leave year starts."""
    try:
        month, day = (int(x) for x in models.get_setting("leave_renewal", "01-01").split("-"))
        date(2001, month, day)
        return month, day
    except ValueError:
        return 1, 1


def entitlement() -> float:
    try:
        return float(models.get_setting("leave_entitlement", "25"))
    except ValueError:
        return 25.0


def bonus_limit() -> int:
    return models.get_int_setting("leave_bonus_limit", 4)


# ---------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------

def _on(year: int, month: int, day: int) -> date:
    """That date, or the last day of the month if it is short (29 Feb)."""
    while True:
        try:
            return date(year, month, day)
        except ValueError:
            day -= 1


def add_months(d: date, n: int) -> date:
    month = d.month - 1 + n
    return _on(d.year + month // 12, month % 12 + 1, d.day)


def leave_year(containing: date) -> tuple[date, date]:
    """First and last day of the leave year that date falls in."""
    month, day = renewal()
    start = _on(containing.year, month, day)
    if containing < start:
        start = _on(containing.year - 1, month, day)
    return start, _on(start.year + 1, month, day) - timedelta(days=1)


def year_label(start: date, end: date) -> str:
    if (start.month, start.day) == (1, 1):
        return str(start.year)
    return f"{start.year}/{str(end.year)[-2:]}"


def is_working_day(d: date) -> bool:
    return d.isoweekday() in models.get_day_list_setting("working_days")


def bonus_from(booked_on: date) -> date:
    """The first day a holiday booked that day can start on to earn a bonus day."""
    return add_months(booked_on, 1)


def earns_bonus(first_day: date, booked_on: date) -> bool:
    return first_day >= bonus_from(booked_on)


# ---------------------------------------------------------------------------
# Amounts
# ---------------------------------------------------------------------------

def fraction(leave: LeaveDay) -> float:
    """How much of a working day it takes off: 1 for a full day."""
    d = date.fromisoformat(leave.date)
    if not is_working_day(d):
        return 0.0
    if leave.full:
        return 1.0
    length = days.base_target_minutes(d)
    return min(1.0, leave.minutes / length) if length else 0.0


def fmt_days(n: float) -> str:
    """12, 12.5, 0.38"""
    text = f"{n:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def days_text(n: float) -> str:
    """1 day, 2.5 days"""
    text = fmt_days(n)
    return f"{text} day" if text == "1" else f"{text} days"


def fmt_amount(leave: LeaveDay) -> str:
    if leave.full:
        return "full day"
    h, m = divmod(leave.minutes, 60)
    return f"{h}h {m:02d}m" if m else f"{h}h"


@dataclass
class YearSummary:
    start: date
    end: date
    entitlement: float
    bonus_earned: int
    bonus_booked: int      # bookings ticked for a bonus, before the limit
    bonus_limit: int
    taken: float           # holidays up to and including today
    booked: float          # holidays after today
    bank: float            # bank holidays on working days (not out of the entitlement)
    bookings: list = field(default_factory=list)   # (booking, [LeaveDay]) earliest first

    @property
    def allowance(self) -> float:
        return self.entitlement + self.bonus_earned

    @property
    def left(self) -> float:
        return self.allowance - self.taken - self.booked


def summarise(start: date, end: date, today: Optional[date] = None) -> YearSummary:
    today = today or date.today()
    entries = models.get_leave_between(start.isoformat(), end.isoformat())
    bookings = models.get_bookings()
    taken = booked = bank = 0.0
    by_booking: dict[int, list[LeaveDay]] = {}
    for leave in entries:
        share = fraction(leave)
        if leave.kind == BANK:
            bank += share
        elif date.fromisoformat(leave.date) <= today:
            taken += share
        else:
            booked += share
        if leave.booking_id in bookings:
            by_booking.setdefault(leave.booking_id, []).append(leave)
    # A booking belongs to the leave year its first day falls in
    rows = [(bookings[bid], days_) for bid, days_ in by_booking.items()]
    rows.sort(key=lambda r: r[1][0].date)
    ticked = sum(1 for b, _ in rows if b.bonus)
    limit = bonus_limit()
    return YearSummary(start, end, entitlement(), min(limit, ticked), ticked, limit,
                       taken, booked, bank, rows)


# ---------------------------------------------------------------------------
# Bank holidays (England and Wales)
# ---------------------------------------------------------------------------

def _easter(year: int) -> date:
    """Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    return date(year, month, (h + l - 7 * m + 114) % 31 + 1)


def _first_monday(year: int, month: int) -> date:
    d = date(year, month, 1)
    return d + timedelta(days=(7 - d.weekday()) % 7)


def _last_monday(year: int, month: int) -> date:
    d = _on(year, month, 31)
    return d - timedelta(days=d.weekday())


def england_bank_holidays(year: int) -> list[date]:
    """The usual bank holidays in England and Wales, with weekend ones moved to the
    next weekday. One-off holidays (a coronation, a jubilee) are not included."""
    easter = _easter(year)
    out = []
    new_year = date(year, 1, 1)
    while new_year.weekday() >= 5:
        new_year += timedelta(days=1)
    out += [new_year, easter - timedelta(days=2), easter + timedelta(days=1),
            _first_monday(year, 5), _last_monday(year, 5), _last_monday(year, 8)]
    christmas, boxing = date(year, 12, 25), date(year, 12, 26)
    if christmas.weekday() == 5:      # Saturday: Mon 27 and Tue 28
        christmas, boxing = date(year, 12, 27), date(year, 12, 28)
    elif christmas.weekday() == 6:    # Sunday: Boxing Day Mon 26, Christmas Tue 27
        christmas = date(year, 12, 27)
    elif christmas.weekday() == 4:    # Friday: Boxing Day moves to Monday 28
        boxing = date(year, 12, 28)
    return sorted(out + [christmas, boxing])


def bank_holidays_between(start: date, end: date) -> list[date]:
    return [d for year in range(start.year, end.year + 1)
            for d in england_bank_holidays(year) if start <= d <= end]


# ---------------------------------------------------------------------------
# Sharing
# ---------------------------------------------------------------------------

@dataclass
class Span:
    first: date
    last: date
    kind: str
    amount: float           # working days off
    part: Optional[str]     # "4h" for a single part day

    def dates_text(self) -> str:
        if self.first == self.last:
            return self.first.strftime("%a %d %b %Y")
        if self.first.year == self.last.year:
            return f"{self.first.strftime('%a %d %b')} – {self.last.strftime('%a %d %b %Y')}"
        return f"{self.first.strftime('%a %d %b %Y')} – {self.last.strftime('%a %d %b %Y')}"

    def amount_text(self) -> str:
        if self.part:
            return self.part
        return days_text(self.amount)


def spans(entries: list[LeaveDay]) -> list[Span]:
    """Group days off into runs. Full days of the same kind join up when only
    non-working days or other days off lie between them; part days stand alone."""
    entries = sorted(entries, key=lambda e: e.date)
    off = {e.date for e in models.get_leave_between(entries[0].date, entries[-1].date)} \
        if entries else set()
    out: list[Span] = []
    for e in entries:
        d = date.fromisoformat(e.date)
        share = fraction(e)
        prev = out[-1] if out else None
        if prev and e.full and prev.part is None and prev.kind == e.kind:
            gap = prev.last + timedelta(days=1)
            while gap < d and (not is_working_day(gap) or gap.isoformat() in off):
                gap += timedelta(days=1)
            if gap == d:
                prev.last, prev.amount = d, prev.amount + share
                continue
        out.append(Span(d, d, e.kind, share, None if e.full else fmt_amount(e)))
    return out


VIEWS = [("booked", "As booked"), ("days", "Days"), ("blocks", "Blocks")]


@dataclass
class Row:
    """One line of the holiday list, in any of the three views."""
    text: str
    amount: float            # working days off
    kind: str
    dates: list[date]
    booking_id: Optional[int] = None

    def amount_text(self) -> str:
        return days_text(self.amount)


def rows(entries: list[LeaveDay], view: str) -> list[Row]:
    """The days off listed as booked (one line per booking), as single days, or in
    blocks of adjacent days (joined across weekends and other days off)."""
    entries = sorted(entries, key=lambda e: e.date)
    out: list[Row] = []
    if view == "days":
        for e in entries:
            d = date.fromisoformat(e.date)
            text = d.strftime("%a %d %b %Y") + ("" if e.full else f"  ({fmt_amount(e)})")
            out.append(Row(text, fraction(e), e.kind, [d], e.booking_id))
        return out
    if view == "blocks":
        for span in spans(entries):
            dates = [date.fromisoformat(e.date) for e in entries
                     if e.kind == span.kind and span.first <= date.fromisoformat(e.date) <= span.last]
            text = span.dates_text() + (f"  ({span.part})" if span.part else "")
            out.append(Row(text, span.amount, span.kind, dates))
        return out
    groups: dict = {}
    for e in entries:   # days with no booking (bank holidays) group by themselves
        groups.setdefault(e.booking_id or ("day", e.date), []).append(e)
    for key, group in groups.items():
        text = ", ".join(s.dates_text() + (f"  ({s.part})" if s.part else "")
                         for s in spans(group))
        out.append(Row(text, sum(fraction(e) for e in group), group[0].kind,
                       [date.fromisoformat(e.date) for e in group],
                       key if isinstance(key, int) else None))
    out.sort(key=lambda r: r.dates[0])
    return out


def share_text(entries: list[LeaveDay], title: str, view: str = "blocks") -> tuple[str, str]:
    """(plain text, HTML table) of those days, for pasting into Teams or an email,
    listed the same way as the holiday list's view."""
    lines_ = rows(entries, view)
    kinds = {r.kind for r in lines_}
    show_kind = len(kinds) > 1
    show_amount = view != "days"
    names = {HOLIDAY: "Holiday", BANK: "Bank holiday"}
    width = max((len(r.text) for r in lines_), default=0)
    amount_width = max((len(r.amount_text()) for r in lines_), default=0)
    lines = [title]
    for r in lines_:
        cols = [f"{r.text:<{width}}"]
        if show_amount:
            cols.append(f"{r.amount_text():<{amount_width}}")
        if show_kind:
            cols.append(names[r.kind])
        lines.append("   ".join(cols).rstrip())
    total = sum(r.amount for r in lines_ if r.kind == HOLIDAY)
    if HOLIDAY in kinds:
        lines.append(f"Total: {days_text(total)} holiday")

    cell = "padding:3px 10px;border:1px solid #bbb;"
    heads = (["Date" if view == "days" else "Dates"] + (["Days"] if show_amount else [])
             + (["Type"] if show_kind else []))
    head = "".join(f"<th style='{cell}text-align:left'>{h}</th>" for h in heads)
    body = ""
    for r in lines_:
        cols = ([r.text] + ([r.amount_text()] if show_amount else [])
                + ([names[r.kind]] if show_kind else []))
        body += "<tr>" + "".join(f"<td style='{cell}'>{html.escape(c)}</td>" for c in cols) + "</tr>"
    table = (f"<p><b>{html.escape(title)}</b></p>"
             f"<table style='border-collapse:collapse'><tr>{head}</tr>{body}</table>")
    if HOLIDAY in kinds:
        table += f"<p>Total: {days_text(total)} holiday</p>"
    return "\n".join(lines), table
