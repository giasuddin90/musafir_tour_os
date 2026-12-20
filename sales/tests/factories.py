"""Sales test helpers: build invoices through the real services."""

from decimal import Decimal

import factory

from finance.tests.factories import MoneyAccountFactory
from sales.models import ServiceItem
from sales.services import confirm_invoice, save_draft


class ServiceItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ServiceItem
        django_get_or_create = ("name",)

    name = factory.Sequence(lambda n: f"Service {n}")
    service_type = "OTHER"


def ticket_line(vendor, price="80000", cost="72000", **extra):
    line = {
        "service_type": "AIR_TICKET",
        "description": "Air ticket DAC-JED",
        "quantity": 1,
        "unit_price": Decimal(price),
        "discount": Decimal("0"),
        "vendor": vendor,
        "vendor_cost": Decimal(cost) if cost is not None else None,
        "details_raw": {
            "airline": "Saudia",
            "route": "DAC-JED-DAC",
            "pnr": "ABC123",
            "ticket_no": "0651234567890",
        },
    }
    line.update(extra)
    return line


def visa_line(price="3000", **extra):
    line = {
        "service_type": "VISA",
        "description": "Visa processing fee",
        "quantity": 1,
        "unit_price": Decimal(price),
        "discount": Decimal("0"),
        "details_raw": {"country": "Saudi Arabia", "visa_type": "Umrah"},
    }
    line.update(extra)
    return line


def make_invoice(customer, user, lines, confirm=True, **kwargs):
    invoice = save_draft(
        {
            "customer": customer,
            "lines": lines,
            **{
                k: v
                for k, v in kwargs.items()
                if k in ("issue_date", "due_date", "lead", "instalments", "notes")
            },
        },
        user,
    )
    if confirm:
        invoice, _ = confirm_invoice(invoice, user)
    return invoice


def cash_account():
    return MoneyAccountFactory(kind="CASH", name="Cash – Dhaka office")


def bkash_account():
    return MoneyAccountFactory(kind="BKASH", name="bKash merchant")
