"""Which services each vendor supplied (vendor directory and vendor page)."""

import pytest

from sales.services import vendor_services
from sales.tests.factories import make_invoice, ticket_line

pytestmark = pytest.mark.django_db


def test_vendor_services_counts_confirmed_invoices_only(seller, customer, abc):
    first = make_invoice(customer, seller, [ticket_line(abc), ticket_line(abc)])
    make_invoice(customer, seller, [ticket_line(abc)])
    make_invoice(customer, seller, [ticket_line(abc)], confirm=False)
    result = vendor_services([abc.pk])
    assert list(result) == [abc.pk]
    (air,) = result[abc.pk]
    assert air["service_type"] == "AIR_TICKET" and str(air["label"]) == "Air ticket"
    assert air["invoices"] == 2 and air["last_used"] == first.issue_date
    assert vendor_services([]) == {}
