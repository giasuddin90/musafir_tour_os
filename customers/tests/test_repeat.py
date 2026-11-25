"""T106: repeat-service list (FR-029)."""

import datetime as dt

import pytest

from core.constants import DataLevel, Module
from customers.services import due_for_repeat, record_consent
from customers.tests.factories import CustomerFactory
from sales.services import approve_refund, repeat_candidates, request_refund
from sales.tests.factories import make_invoice

pytestmark = pytest.mark.django_db


def umrah(day):
    return {
        "service_type": "HAJJ_UMRAH",
        "description": "Umrah package",
        "quantity": 1,
        "unit_price": "185000",
        "discount": "0",
        "travel_date": day,
        "details_raw": {"package": "14 days"},
    }


@pytest.fixture
def people(make_user):
    perms = [
        "customers.view_customer",
        "sales.add_invoice",
        "sales.view_invoice",
        "sales.request_refund",
        "crm.add_followup",
    ]
    manager = make_user(
        perms=perms + ["sales.approve_refund"],
        levels={Module.SALES: DataLevel.TEAM, Module.CUSTOMERS: DataLevel.TEAM},
        name="Mgr",
    )
    exec_ = make_user(
        perms=perms,
        levels={Module.SALES: DataLevel.OWN, Module.CUSTOMERS: DataLevel.OWN},
        reports_to=manager,
        name="Exec",
    )
    return manager, exec_


def test_listing_rules(people, branch, django_assert_max_num_queries):
    manager, exec_ = people
    march = dt.date(2025, 3, 1)
    rahman = CustomerFactory(name="Rahman Family", owner=exec_, branch=branch)
    record_consent(rahman, "WHATSAPP", "GRANTED", "FORM")
    make_invoice(rahman, exec_, [umrah(dt.date(2025, 3, 5))])
    make_invoice(rahman, exec_, [umrah(dt.date(2025, 3, 20))])
    managers = CustomerFactory(name="Manager Client", owner=manager, branch=branch)
    make_invoice(managers, manager, [umrah(dt.date(2025, 3, 10))])
    refunded = CustomerFactory(name="Refunded", owner=exec_, branch=branch)
    inv = make_invoice(refunded, exec_, [umrah(dt.date(2025, 3, 11))])
    [refund] = request_refund(
        [inv.lines.get()], {"reason": "x", "vendor_refund_amount": "0", "refund_charge": "0"}, exec_
    )
    approve_refund(refund, manager)
    make_invoice(CustomerFactory(owner=exec_, branch=branch), exec_, [umrah(dt.date(2025, 4, 1))])

    rows = list(repeat_candidates("HAJJ_UMRAH", march, manager))
    assert {r.invoice.customer.name for r in rows} == {"Rahman Family", "Manager Client"}
    latest = next(r for r in rows if r.invoice.customer == rahman)
    assert latest.travel_date == dt.date(2025, 3, 20)
    assert {r.invoice.customer.name for r in repeat_candidates("HAJJ_UMRAH", march, exec_)} == {
        "Rahman Family"
    }
    with django_assert_max_num_queries(8):
        result = due_for_repeat("HAJJ_UMRAH", march, manager)
        _ = [(r["owner"], r["consent"]) for r in result]
    rahman_row = next(r for r in result if r["customer"] == rahman)
    assert rahman_row["consent"] == {"WHATSAPP": "GRANTED"}


def test_view_defaults_to_same_month_last_year(client, people, time_machine):
    manager, _ = people
    time_machine.move_to("2026-03-15 10:00 +06:00")
    client.force_login(manager)
    response = client.get("/customers/repeat/")
    assert response.status_code == 200 and response.context["month"] == dt.date(2025, 3, 1)
