"""T098: confirm_invoice — the worked example."""

from decimal import Decimal as D

import pytest

from audit.models import AuditEntry
from core.exceptions import DomainError
from core.models import Notification
from crm.models import Lead
from sales.services import confirm_invoice, save_draft
from sales.tests.factories import make_invoice, ticket_line, visa_line

pytestmark = pytest.mark.django_db


def test_worked_example(seller, customer, abc):
    inv = make_invoice(customer, seller, [ticket_line(abc), visa_line()])
    assert inv.number.startswith("INV-DHK-") and inv.state == "CONFIRMED"
    assert inv.totals.total == D("83000")
    profits = sorted(line.amounts.profit for line in inv.lines.all())
    assert profits == [D("3000"), D("8000")]
    assert AuditEntry.objects.filter(action="CONFIRM").exists()


def test_vat_snapshot_and_lead_won(seller, customer, abc, make_user):
    from company.models import CompanySettings

    settings = CompanySettings.load()
    settings.vat_enabled = True
    settings.save()
    from company.services import clear_settings_cache

    clear_settings_cache()
    lead = Lead.objects.create(
        customer=customer, source_id="PHONE", service="VISA", owner=seller, branch=customer.branch
    )
    inv = make_invoice(customer, seller, [visa_line("10000")], lead=lead)
    assert inv.vat_applies and inv.vat_rate_snapshot == D("15.00")
    assert inv.totals.vat_amount == D("1500.00") and inv.totals.total == D("11500.00")
    lead.refresh_from_db()
    assert lead.stage == "WON"


def test_vendor_cost_missing_notifies(seller, customer, abc, make_user):
    vendor_manager = make_user(perms=["sales.change_invoiceline"])
    inv = make_invoice(customer, seller, [ticket_line(abc, cost=None)])
    assert inv.lines.get().vendor_cost_missing
    assert Notification.objects.filter(user=vendor_manager, kind="VENDOR_COST_MISSING").exists()


def test_save_and_send_needs_contact(seller, branch, abc):
    from customers.tests.factories import CustomerFactory

    nobody = CustomerFactory(primary_phone="", email="", branch=branch)
    draft = save_draft({"customer": nobody, "lines": [visa_line()]}, seller)
    with pytest.raises(DomainError) as err:
        confirm_invoice(draft, seller, send_via=["EMAIL"])
    assert err.value.code == "CUSTOMER_CONTACT_MISSING"


def test_discount_over_limit(make_user, customer):
    exec_ = make_user(perms=["sales.add_invoice"], discount_limit="5")
    with pytest.raises(DomainError) as err:
        save_draft({"customer": customer, "lines": [visa_line("10000", discount=D("1000"))]}, exec_)
    assert err.value.code == "DISCOUNT_OVER_LIMIT"
    save_draft({"customer": customer, "lines": [visa_line("10000", discount=D("500"))]}, exec_)


def test_save_and_receive_payment_in_one_step(seller, customer, abc, cash):
    draft = save_draft({"customer": customer, "lines": [ticket_line(abc), visa_line()]}, seller)
    inv, payment = confirm_invoice(
        draft, seller, payment={"amount": "83000", "method": "CASH", "receiving_account": cash}
    )
    assert inv.totals.status == "PAID"
    assert payment.number.startswith("RCP-DHK-")


def test_seller_without_cost_permission_leaves_cost_missing(make_user, customer, abc):
    exec_ = make_user(perms=["sales.add_invoice"])
    inv = make_invoice(customer, exec_, [ticket_line(abc)])
    assert inv.lines.get().vendor_cost is None
