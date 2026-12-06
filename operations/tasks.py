"""Operations scheduled jobs."""

from celery import shared_task


@shared_task
def escalate_overdue_tasks() -> int:
    """Every 15 minutes: overdue tasks go to the assignee's manager (US7-3)."""
    from operations.services import escalate_overdue_tasks as run

    return run()


@shared_task
def alert_ticket_time_limits() -> int:
    """Hourly: holds whose ticketing time limit is within 24 hours."""
    from operations.services import alert_time_limits

    return alert_time_limits()
