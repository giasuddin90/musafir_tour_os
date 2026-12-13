"""Customer scheduled jobs."""

from celery import shared_task

from core.features import when_on


@shared_task
@when_on("customers:list")
def passport_expiry_alerts() -> int:
    """Daily 08:00 (research R2)."""
    from customers.services import passport_expiry_alerts as run

    return run()
