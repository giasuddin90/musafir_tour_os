"""Sales scheduled jobs."""

from celery import shared_task

from core.features import when_on


@shared_task
@when_on("sales:invoice-list")
def notify_overdue_invoices() -> int:
    """Daily 07:30: tell invoice owners about overdue invoices (never the customer)."""
    from sales.services import notify_overdue_invoices as run

    return run()
