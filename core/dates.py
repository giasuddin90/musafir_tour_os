"""Date helpers (no extra dependency)."""

import calendar
import datetime as dt
from dataclasses import dataclass

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _


def add_months(day: dt.date, months: int) -> dt.date:
    """Same day `months` later (clamped to the month's last day)."""
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    return dt.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def month_bounds(day: dt.date) -> tuple[dt.date, dt.date]:
    """First and last day of `day`'s month."""
    return day.replace(day=1), day.replace(day=calendar.monthrange(day.year, day.month)[1])


def comparison_range(start: dt.date, end: dt.date) -> tuple[dt.date, dt.date]:
    """Previous calendar month for a whole month; otherwise the same number of days just before."""
    last_day = calendar.monthrange(start.year, start.month)[1]
    if start.day == 1 and end == start.replace(day=last_day):
        prev_end = start - dt.timedelta(days=1)
        return prev_end.replace(day=1), prev_end
    days = (end - start).days + 1
    prev_end = start - dt.timedelta(days=1)
    return prev_end - dt.timedelta(days=days - 1), prev_end


@dataclass(frozen=True)
class PeriodPreset:
    """A ready-made reporting period offered above the reports."""

    key: str
    label: str | Promise
    start: dt.date
    end: dt.date


def period_presets(today: dt.date) -> list[PeriodPreset]:
    """This month, last month, this quarter and this year, relative to `today`."""
    month_start = today.replace(day=1)
    month_end = month_start.replace(day=calendar.monthrange(today.year, today.month)[1])
    last_end = month_start - dt.timedelta(days=1)
    quarter_start = month_start.replace(month=(today.month - 1) // 3 * 3 + 1)
    quarter_last = add_months(quarter_start, 2)
    quarter_end = quarter_last.replace(
        day=calendar.monthrange(quarter_last.year, quarter_last.month)[1]
    )
    return [
        PeriodPreset("this_month", _("This month"), month_start, month_end),
        PeriodPreset("last_month", _("Last month"), last_end.replace(day=1), last_end),
        PeriodPreset("this_quarter", _("This quarter"), quarter_start, quarter_end),
        PeriodPreset(
            "this_year",
            _("This year"),
            today.replace(month=1, day=1),
            today.replace(month=12, day=31),
        ),
    ]
