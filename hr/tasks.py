"""HR background jobs: turning device punches into attendance days, and offline-device alerts."""

from __future__ import annotations

import datetime as dt

from celery import shared_task


@shared_task
def rebuild_attendance_days(days: list[list[str]]) -> int:
    """Rebuild `[[employee code, "YYYY-MM-DD"], …]` from stored punches.

    Safe to run twice: each day is worked out again from all its punches.
    """
    from hr.services import rebuild_attendance_from_punches

    pairs = [(code, dt.date.fromisoformat(day)) for code, day in days]
    return rebuild_attendance_from_punches(pairs)


@shared_task
def alert_silent_devices() -> int:
    """Hourly in office hours: devices that stopped calling in."""
    from hr.services import alert_silent_devices as run

    return run()
