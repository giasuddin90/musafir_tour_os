"""Vendor scheduled jobs."""

from celery import shared_task


@shared_task
def alert_vendor_dues() -> int:
    """Daily (research R2)."""
    from vendors.services import alert_vendor_dues as run

    return run()
