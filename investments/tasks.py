"""Investments scheduled jobs."""

from celery import shared_task


@shared_task
def alert_loan_dues() -> int:
    """Daily: loan instalments due within 3 days or overdue (FR-063)."""
    from investments.services import alert_loan_dues as run

    return run()
