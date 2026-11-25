"""T085: customer opening balance."""

from decimal import Decimal

import pytest

from core.exceptions import DomainError
from customers.models import CustomerOpeningBalance
from customers.services import create_opening_balance
from customers.tests.factories import CustomerFactory

pytestmark = pytest.mark.django_db


def test_both_directions_and_one_per_customer(make_user):
    user = make_user()
    a, b = CustomerFactory(), CustomerFactory()
    create_opening_balance(a, "CUSTOMER_OWES", "15000", "2026-10-31", "old ticket", user)
    create_opening_balance(b, "MUSAFIR_OWES", Decimal("2000"), "2026-10-31", "", user)
    assert CustomerOpeningBalance.objects.get(customer=a).amount == Decimal("15000.00")
    with pytest.raises(DomainError):
        create_opening_balance(a, "CUSTOMER_OWES", "1", "2026-10-31", "", user)
    with pytest.raises(DomainError):
        create_opening_balance(CustomerFactory(), "CUSTOMER_OWES", "0", "2026-10-31", "", user)


def test_create_customer_with_opening_balance_and_profile(client, make_user):
    user = make_user(perms=["customers.add_customer", "customers.view_customer"])
    client.force_login(user)
    response = client.post(
        "/customers/new/",
        {
            "customer_type": "INDIVIDUAL",
            "name": "Old Client",
            "primary_phone": "01912000000",
            "country": "BD",
            "opening_direction": "CUSTOMER_OWES",
            "opening_amount": "12000",
            "opening_as_of": "2026-10-01",
            "opening_note": "From Excel",
        },
    )
    assert response.status_code == 302
    balance = CustomerOpeningBalance.objects.get()
    html = client.get(f"/customers/{balance.customer_id}/").content.decode()
    assert "৳12,000.00" in html
