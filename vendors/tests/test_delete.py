"""Deleting a vendor: only one with no history (added by mistake); the rest are turned off."""

import datetime as dt

import pytest

from core.exceptions import DomainError
from finance.tests.factories import MoneyAccountFactory
from sales.tests.factories import ServiceItemFactory, make_invoice, ticket_line
from vendors import services
from vendors.models import Vendor, VendorOpeningBalance
from vendors.tests.factories import VendorFactory

pytestmark = pytest.mark.django_db
DELETER = ["vendors.view_vendor", "vendors.change_vendor", "vendors.delete_vendor"]


def test_vendor_without_history_can_be_deleted(make_user):
    user = make_user()
    vendor = VendorFactory()
    item = ServiceItemFactory(default_vendor=vendor)
    assert services.can_delete_vendor(vendor) is True
    services.delete_vendor(vendor, user)
    assert not Vendor.objects.filter(pk=vendor.pk).exists()
    assert Vendor.all_objects.get(pk=vendor.pk).deleted_at is not None
    item.refresh_from_db()
    assert item.default_vendor is None


def test_vendor_on_an_invoice_cannot_be_deleted(make_user, customer, seller):
    vendor = VendorFactory()
    make_invoice(customer, seller, [ticket_line(vendor)], confirm=False)
    assert services.can_delete_vendor(vendor) is False
    with pytest.raises(DomainError) as err:
        services.delete_vendor(vendor, make_user())
    assert err.value.code == "VENDOR_HAS_HISTORY"
    assert Vendor.objects.filter(pk=vendor.pk).exists()


def test_vendor_with_opening_balance_cannot_be_deleted(make_user):
    user = make_user()
    vendor = VendorFactory()
    VendorOpeningBalance.objects.create(
        vendor=vendor,
        direction="MUSAFIR_OWES",
        amount="1000",
        as_of_date=dt.date(2026, 10, 1),
        created_by=user,
    )
    assert services.can_delete_vendor(vendor) is False


def test_vendor_with_payment_cannot_be_deleted(make_user):
    user = make_user()
    vendor = VendorFactory()
    services.record_vendor_payment(
        vendor,
        {
            "amount": "500",
            "paid_on": dt.date(2026, 11, 1),
            "method": "BANK_TRANSFER",
            "paying_account": MoneyAccountFactory(kind="BANK"),
            "reference": "TT-1",
        },
        [],
        user,
    )
    assert services.can_delete_vendor(vendor) is False


def test_delete_view(client, make_user):
    vendor = VendorFactory()
    client.force_login(make_user(perms=DELETER))
    page = client.get(f"/vendors/{vendor.pk}/edit/").content.decode()
    assert f"/vendors/{vendor.pk}/delete/" in page
    response = client.post(f"/vendors/{vendor.pk}/delete/")
    assert response.status_code == 302 and response["Location"] == "/vendors/"
    assert not Vendor.objects.filter(pk=vendor.pk).exists()
    assert client.post(f"/vendors/{vendor.pk}/delete/").status_code == 404


def test_delete_view_refuses_vendor_with_history(client, make_user, customer, seller):
    vendor = VendorFactory()
    make_invoice(customer, seller, [ticket_line(vendor)])
    client.force_login(make_user(perms=DELETER))
    page = client.get(f"/vendors/{vendor.pk}/edit/").content.decode()
    assert f"/vendors/{vendor.pk}/delete/" not in page
    response = client.post(f"/vendors/{vendor.pk}/delete/", follow=True)
    assert response.redirect_chain[-1][0] == f"/vendors/{vendor.pk}/edit/"
    assert "turn off Active instead" in response.content.decode()
    assert Vendor.objects.filter(pk=vendor.pk).exists()


def test_delete_needs_permission(client, make_user):
    vendor = VendorFactory()
    client.force_login(make_user(perms=["vendors.view_vendor", "vendors.change_vendor"]))
    assert (
        f"/vendors/{vendor.pk}/delete/"
        not in client.get(f"/vendors/{vendor.pk}/edit/").content.decode()
    )
    assert client.post(f"/vendors/{vendor.pk}/delete/").status_code == 404
    assert client.get(f"/vendors/{vendor.pk}/delete/").status_code == 404
    assert Vendor.objects.filter(pk=vendor.pk).exists()
