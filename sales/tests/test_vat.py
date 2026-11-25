"""T103: VAT on confirm, reissue and refund; toggling never changes confirmed invoices."""

from decimal import Decimal as D

import pytest

from company.models import CompanySettings
from company.services import clear_settings_cache
from sales.services import approve_refund, record_payment, reissue_line, request_refund
from sales.tests.factories import make_invoice, visa_line

pytestmark = pytest.mark.django_db


def set_vat(on):
    s = CompanySettings.load()
    s.vat_enabled = on
    s.vat_rate = D("15")
    s.save()
    clear_settings_cache()


def test_vat_flow(seller, approver, customer, cash):
    set_vat(True)
    inv = make_invoice(customer, seller, [visa_line("10000")])
    assert inv.totals.vat_amount == D("1500")
    reissue_line(
        inv.lines.get(), {"vendor_cost": "0", "customer_charge": "2000", "reason": "change"}, seller
    )
    assert inv.totals.vat_amount == D("1800") and inv.totals.total == D("13800")
    set_vat(False)
    other = make_invoice(customer, seller, [visa_line("10000")])
    assert other.totals.vat_amount == 0 and other.totals.total == D("10000")
    assert inv.totals.total == D("13800")
    record_payment(
        customer,
        {"amount": "13800", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "13800"}],
        seller,
    )
    [refund] = request_refund(
        [inv.lines.get()],
        {"reason": "x", "vendor_refund_amount": "0", "refund_charge": "1150"},
        seller,
    )
    approve_refund(refund, approver)
    refund.refresh_from_db()
    assert refund.vat_reversed + refund.revenue_reversed == D("12650")
    assert refund.vat_reversed == D("1650.00")
    assert inv.totals.vat_amount == D("150.00")
