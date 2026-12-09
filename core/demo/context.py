"""The demo run's shared state and its timeline of dated events."""

from __future__ import annotations

import datetime as dt
import heapq
import random
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from zoneinfo import ZoneInfo

import time_machine
from django.conf import settings

from core.context import acting_as

Action = Callable[[], object]


@dataclass(order=True)
class Event:
    """Something a staff member does at a given moment."""

    when: dt.datetime
    seq: int
    actor: Any = field(compare=False)
    action: Action = field(compare=False)


class Timeline:
    """Events run in date order with the clock moved to each event's moment.

    Moving the clock (rather than back-dating rows afterwards) means every service, audit entry,
    document number and `created_at` sees the event's own date. Events may schedule later events.
    """

    def __init__(self, start: dt.date, end: dt.date) -> None:
        """Accept events from the start of `start` to the end of `end` (Dhaka time)."""
        self.tz = ZoneInfo(settings.TIME_ZONE)
        self.start = dt.datetime.combine(start, dt.time.min, self.tz)
        self.end = dt.datetime.combine(end, dt.time(23, 59), self.tz)
        self._heap: list[Event] = []
        self._seq = 0
        self.now: dt.datetime | None = None

    def moment(self, day: dt.date, hour: int, minute: int = 0) -> dt.datetime:
        """A Dhaka wall-clock time on `day`."""
        return dt.datetime.combine(day, dt.time(hour, minute), self.tz)

    def at(self, when: dt.datetime, actor: Any, action: Action) -> bool:
        """Schedule `action`; events after the period are dropped (the story stops there)."""
        if when > self.end:
            return False
        if self.now is not None and when < self.now:
            when = self.now
        self._seq += 1
        heapq.heappush(self._heap, Event(max(when, self.start), self._seq, actor, action))
        return True

    def run(self) -> int:
        """Run every event in order; return how many ran."""
        done = 0
        while self._heap:
            event = heapq.heappop(self._heap)
            self.now = event.when
            with time_machine.travel(event.when, tick=False), acting_as(event.actor):
                event.action()
            done += 1
        return done


@dataclass
class DemoContext:
    """Everything the generators share: the random source, the demo company and the timeline."""

    rng: random.Random
    start: dt.date
    end: dt.date
    timeline: Timeline
    users: dict[str, Any]
    branches: dict[str, Any]
    accounts: dict[str, Any]
    categories: dict[str, Any]
    loss_reasons: list[Any]
    employees: list[Any]
    leave_types: dict[str, Any]
    weekend: set[int]
    vendors: dict[str, Any] = field(default_factory=dict)
    services: dict[str, Any] = field(default_factory=dict)
    sources: dict[str, Any] = field(default_factory=dict)
    campaign_tags: list[Any] = field(default_factory=list)
    customers: list[Any] = field(default_factory=list)
    counts: Counter[str] = field(default_factory=Counter)

    def is_workday(self, day: dt.date) -> bool:
        """Not a weekly day off (Friday by default)."""
        return day.weekday() not in self.weekend

    def workday_on_or_after(self, day: dt.date) -> dt.date:
        """`day`, or the next working day."""
        while not self.is_workday(day):
            day += dt.timedelta(days=1)
        return day

    def later(self, hours_low: float, hours_high: float) -> dt.datetime:
        """A moment between `hours_low` and `hours_high` from now, moved into office hours."""
        assert self.timeline.now is not None
        when = self.timeline.now + dt.timedelta(hours=self.rng.uniform(hours_low, hours_high))
        return self.office_hours(when)

    def office_hours(self, when: dt.datetime) -> dt.datetime:
        """Move a moment to a working day between 10:00 and 19:00."""
        when = when.astimezone(self.timeline.tz)
        day = when.date()
        if when.hour >= 19:
            day += dt.timedelta(days=1)
        day = self.workday_on_or_after(day)
        if day != when.date() or when.hour < 10:
            return self.timeline.moment(day, 10, self.rng.randint(0, 59))
        return when

    def account(self, method_key: str, branch: Any) -> Any:
        """The money account for a payment method key (`cash`, `bank`, `bkash`) and branch."""
        if method_key == "cash":
            return self.accounts[f"cash_{branch.code}"]
        return self.accounts[method_key]

    def reference(self, prefix: str) -> str:
        """A made-up transaction reference."""
        return f"{prefix}{self.rng.randrange(10**7, 10**8)}"
