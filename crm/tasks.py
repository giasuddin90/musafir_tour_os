"""CRM scheduled jobs (research R2): thin wrappers around services."""

from celery import shared_task

from core.features import when_on


@shared_task
@when_on("crm:lead-list")
def reassign_unanswered_leads() -> int:
    """Every 5 minutes."""
    from crm.services import reassign_unanswered_leads as run

    return run()


@shared_task
@when_on("crm:followup-list")
def send_follow_up_reminders() -> int:
    """Every 5 minutes."""
    from crm.services import send_follow_up_reminders as run

    return run()


@shared_task
@when_on("crm:followup-list")
def notify_overdue_follow_ups() -> int:
    """Every 5 minutes."""
    from crm.services import notify_overdue_follow_ups as run

    return run()
