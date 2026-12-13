"""Investments scheduled jobs."""

from celery import shared_task

from core.features import when_on


@shared_task
@when_on("investments:loan-list")
def alert_loan_dues() -> int:
    """Daily: loan instalments due within 3 days or overdue (FR-063)."""
    from investments.services import alert_loan_dues as run

    return run()
