"""Customer demo data."""

from __future__ import annotations

import datetime as dt
from typing import Any

from company.models import Branch
from customers.models import Customer, Traveller
from users.models import User


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Demo customer Rahman Family with two travellers."""
    if not context["demo"] or Customer.all_objects.filter(name="Rahman Family").exists():
        return
    owner = User.objects.filter(email="exec1@musafir.test").first()
    family = Customer.objects.create(
        customer_type="FAMILY",
        name="Rahman Family",
        primary_phone="01712345678",
        email="rahman.family@example.com",
        owner=owner,
        branch=Branch.objects.get(code="DHK"),
        city="Dhaka",
    )
    Traveller.objects.create(
        customer=family,
        full_name="Abdur Rahman",
        gender="M",
        relation="SELF",
        passport_number="EB1234567",
        passport_expiry_date=dt.date.today() + dt.timedelta(days=150),
        date_of_birth=dt.date(1980, 3, 14),
    )
    Traveller.objects.create(
        customer=family,
        full_name="Salma Rahman",
        gender="F",
        relation="SPOUSE",
        passport_number="EB7654321",
        passport_expiry_date=dt.date.today() + dt.timedelta(days=900),
        date_of_birth=dt.date(1984, 7, 2),
    )
    stdout.write("Demo customer Rahman Family ready.")
