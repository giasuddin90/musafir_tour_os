"""CRM scheduled jobs (research R2): thin wrappers around services."""

from celery import shared_task


@shared_task
def reassign_unanswered_leads() -> int:
    """Every 5 minutes."""
    from crm.services import reassign_unanswered_leads as run

    return run()


@shared_task
def send_follow_up_reminders() -> int:
    """Every 5 minutes."""
    from crm.services import send_follow_up_reminders as run

    return run()


@shared_task
def notify_overdue_follow_ups() -> int:
    """Every 5 minutes."""
    from crm.services import notify_overdue_follow_ups as run

    return run()
