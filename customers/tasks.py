"""Customer scheduled jobs."""

from celery import shared_task


@shared_task
def passport_expiry_alerts() -> int:
    """Daily 08:00 (research R2)."""
    from customers.services import passport_expiry_alerts as run

    return run()
