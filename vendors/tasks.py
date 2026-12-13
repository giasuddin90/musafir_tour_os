"""Vendor scheduled jobs."""

from celery import shared_task

from core.features import when_on


@shared_task
@when_on("vendors:dues")
def alert_vendor_dues() -> int:
    """Daily (research R2)."""
    from vendors.services import alert_vendor_dues as run

    return run()
