"""Birthday and anniversary greetings to consenting customers (FR-028). No other automatic reminders."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone

from company.constants import TemplateKey
from messaging.constants import Purpose


def _occasion(day: dt.date, minute: int = 0) -> dt.datetime:
    """09:00 for birthdays, 09:01 for anniversaries: one occasion key per greeting."""
    return timezone.make_aware(dt.datetime(day.year, day.month, day.day, 9, minute))


def customers_with_occasion(field: str, today: dt.date) -> Any:
    """Customers whose `field` (date_of_birth / anniversary) falls on today's month and day."""
    from customers.models import Customer

    qs = Customer.objects.filter(
        **{f"{field}__month": today.month, f"{field}__day": today.day}, merged_into__isnull=True
    )
    return qs.exclude(customer_type="CORPORATE")


def send_occasion_greetings(today: dt.date | None = None) -> int:
    """Queue one greeting per customer and occasion; consent and the 24-hour rules apply."""
    from messaging.services import send_to_customer

    today = today or timezone.localdate()
    sent = 0
    from messaging.models import OutboundMessage

    for minute, (field, key) in enumerate(
        (("date_of_birth", TemplateKey.BIRTHDAY), ("anniversary", TemplateKey.ANNIVERSARY))
    ):
        occasion = _occasion(today, minute)
        for customer in customers_with_occasion(field, today):
            if OutboundMessage.objects.filter(customer=customer, scheduled_for=occasion).exists():
                continue
            try:
                with transaction.atomic():
                    outbound = send_to_customer(
                        customer,
                        key,
                        {"customer_name": customer.name},
                        customer,
                        purpose=Purpose.GREETING,
                        scheduled_for=occasion,
                    )
            except IntegrityError:
                continue  # already greeted for this occasion
            except Exception:  # missing template etc.: skip this customer, keep going
                continue
            if outbound.status in ("QUEUED", "SENT"):
                sent += 1
    return sent
