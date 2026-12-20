"""Edge and refusal branches of the sales money services (100% branch coverage on money code)."""

import datetime as dt
from decimal import Decimal as D

import pytest

from core.exceptions import DomainError
from core.models import Notification
from sales import services as s
from sales.models import Invoice
from sales.tests.factories import make_invoice, ticket_line, visa_line

pytestmark = pytest.mark.django_db


def codes(fn, *a, **kw):
    with pytest.raises(DomainError) as err:
        fn(*a, **kw)
    return err.value.code


def test_as_date_and_due_date_helpers(seller, customer, abc):
    assert s.as_date(None) is None and s.as_date("2026-01-02") == dt.date(2026, 1, 2)
    assert codes(s.as_date, "not a date") == "VALIDATION_ERROR"
    abc.default_payment_days = 10
    abc.save()
    inv = make_invoice(
        customer,
        seller,
        [ticket_line(abc)],
        issue_date=dt.date(2026, 11, 1),
        due_date=dt.date(2026, 11, 1),
    )
    assert inv.lines.get().vendor_cost_due_date == dt.date(2026, 11, 11)
    no_days = make_invoice(
        customer,
        seller,
        [ticket_line(abc.__class__.objects.create(name="Z", vendor_type="HOTEL"))],
        issue_date=dt.date(2026, 11, 1),
        due_date=dt.date(2026, 11, 1),
    )
    assert no_days.lines.get().vendor_cost_due_date == dt.date(2026, 11, 1)
    direct = make_invoice(customer, seller, [visa_line()])
    assert s._vendor_due_date(direct.lines.get(), dt.date(2026, 11, 1)) is None


@pytest.mark.parametrize(
    ("days", "travel", "expected"),
    [
        # Ticket issued now for a flight months away: the payment terms decide, not the flight.
        (10, dt.date(2027, 2, 1), dt.date(2026, 11, 11)),
        # Hotel check-in before the terms run out: pay before the guest arrives.
        (10, dt.date(2026, 11, 5), dt.date(2026, 11, 5)),
        # No terms: the travel date, as before.
        (None, dt.date(2027, 2, 1), dt.date(2027, 2, 1)),
    ],
)
def test_vendor_due_date_is_the_earlier_of_terms_and_travel(
    seller, customer, abc, days, travel, expected
):
    abc.default_payment_days = days
    abc.save()
    inv = make_invoice(
        customer,
        seller,
        [ticket_line(abc, travel_date=travel)],
        issue_date=dt.date(2026, 11, 1),
        due_date=dt.date(2026, 11, 1),
    )
    assert inv.lines.get().vendor_cost_due_date == expected


def test_price_invoice_paths(seller, customer, make_user, time_machine):
    from company.models import CompanySettings
    from company.services import clear_settings_cache
    from customers.tests.factories import TravellerFactory

    time_machine.move_to("2026-11-24 10:00 +06:00")
    assert (
        codes(s.price_invoice, customer, [{"quantity": -1, "unit_price": "1"}], seller)
        == "VALIDATION_ERROR"
    )
    traveller = TravellerFactory(customer=customer, passport_expiry_date=dt.date(2027, 1, 1))
    cs = CompanySettings.load()
    cs.vat_enabled = True
    cs.save()
    clear_settings_cache()
    priced = s.price_invoice(
        customer,
        [
            {
                "quantity": 1,
                "unit_price": "1000",
                "discount": "0",
                "vendor_cost": "",
                "traveller_ids": [traveller.pk],
            }
        ],
        seller,
    )
    assert priced.vat_amount == D("150") and priced.lines[0].profit is None and priced.warnings
    assert s.price_invoice(None, [], seller).total == 0


def test_draft_rules(seller, customer):
    assert codes(s.save_draft, {"customer": customer, "lines": []}, seller) == "NO_LINES"
    bad = {
        "customer": customer,
        "lines": [visa_line()],
        "issue_date": "2026-11-10",
        "due_date": "2026-11-01",
    }
    assert codes(s.save_draft, bad, seller) == "VALIDATION_ERROR"
    missing = {"customer": customer, "lines": [{**visa_line(), "details_raw": {}}]}
    assert codes(s.save_draft, missing, seller) == "VALIDATION_ERROR"
    from customers.tests.factories import TravellerFactory

    t = TravellerFactory(customer=customer)
    draft = s.save_draft(
        {
            "customer": customer,
            "lines": [{**visa_line(), "travellers": [t]}],
            "instalments": [
                {"due_date": dt.date(2026, 12, 1), "amount": "3000"},
                {"due_date": dt.date(2026, 12, 2), "amount": ""},
            ],
        },
        seller,
    )
    assert list(draft.lines.get().travellers.all()) == [t] and draft.instalments.count() == 1
    line_id = draft.lines.get().pk
    again = s.save_draft(
        {
            "customer": customer,
            "lines": [{**visa_line(), "id": line_id, "service_type": None, "service_item": None}],
        },
        seller,
        draft,
    )
    assert again.lines.get().service_type == "OTHER"


def test_confirm_refusals(seller, customer):
    inv = make_invoice(customer, seller, [visa_line()])
    assert codes(s.confirm_invoice, inv, seller) == "NOT_DRAFT"
    empty = Invoice.objects.create(
        customer=customer,
        owner=seller,
        issue_date=dt.date.today(),
        due_date=dt.date.today(),
    )
    assert codes(s.confirm_invoice, empty, seller) == "NO_LINES"
    bad = s.save_draft(
        {
            "customer": customer,
            "lines": [visa_line()],
            "instalments": [{"due_date": dt.date.today(), "amount": "1"}],
        },
        seller,
    )
    assert codes(s.confirm_invoice, bad, seller) == "INSTALMENTS_MISMATCH"


def test_send_via_queues_share(seller, customer, django_capture_on_commit_callbacks, settings):
    from company.tests.factories import MessageTemplateFactory
    from messaging.models import OutboundMessage

    MessageTemplateFactory(
        key="INVOICE",
        channel="EMAIL",
        subject="Invoice {number}",
        body="Hi {customer_name}: {link}",
    )
    draft = s.save_draft({"customer": customer, "lines": [visa_line()]}, seller)
    with django_capture_on_commit_callbacks(execute=True):
        s.confirm_invoice(draft, seller, send_via=["EMAIL"])
    assert OutboundMessage.objects.get().channel == "EMAIL"


def test_vendor_cost_rules(seller, customer, abc, make_user):
    inv = make_invoice(customer, seller, [ticket_line(abc, cost=None)])
    line = inv.lines.get()
    assert codes(s.set_vendor_cost, line, abc, "1", "", None, make_user()) == "FORBIDDEN"
    assert codes(s.set_vendor_cost, line, None, "1", "", None, seller) == "VENDOR_REQUIRED"
    s.set_vendor_cost(line, abc, "70000", "ref", None, seller)
    viewer = make_user(perms=["sales.view_cost_price"])
    assert codes(s.set_vendor_cost, line, abc, "1", "", None, viewer) == "FORBIDDEN"
    s.cancel_invoice(inv, "x", {}, seller)
    assert codes(s.set_vendor_cost, line, abc, "1", "", None, seller) == "CANCELLED"


def test_payment_refusals_and_duplicates(seller, customer, cash, make_user):
    from customers.services import create_opening_balance
    from customers.tests.factories import CustomerFactory

    assert s.possible_duplicate_payments("CASH", "") == []
    inv = make_invoice(customer, seller, [visa_line("1000")])
    assert codes(s.record_payment, customer, {"amount": "0"}, [], seller) == "AMOUNT_INVALID"
    assert (
        codes(
            s.record_payment, customer, {"amount": "500", "method": "CUSTOMER_CREDIT"}, [], seller
        )
        == "CREDIT_TOO_LOW"
    )
    s.record_payment(
        customer, {"amount": "200", "method": "CASH", "receiving_account": cash}, [], seller
    )
    assert (
        codes(
            s.record_payment, customer, {"amount": "100", "method": "CUSTOMER_CREDIT"}, [], seller
        )
        == "ALLOCATION_REQUIRED"
    )
    other = CustomerFactory()
    foreign = make_invoice(other, seller, [visa_line("100")])
    assert (
        codes(
            s.record_payment,
            customer,
            {"amount": "100", "method": "CASH", "receiving_account": cash},
            [{"invoice": foreign, "amount": "100"}],
            seller,
        )
        == "ALLOCATION_INVALID"
    )
    s.record_payment(
        customer,
        {"amount": "10", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "0"}],
        seller,
    )
    musafir_owes = create_opening_balance(other, "MUSAFIR_OWES", "100", "2026-01-01", "", seller)
    assert (
        codes(
            s.record_payment,
            other,
            {"amount": "10", "method": "CASH", "receiving_account": cash},
            [{"opening_balance": musafir_owes, "amount": "10"}],
            seller,
        )
        == "ALLOCATION_TOO_HIGH"
    )


def test_reissue_refusals_and_preview(seller, approver, customer, abc, cash):
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    line = inv.lines.get()
    assert codes(s.reissue_line, line, {"reason": ""}, seller) == "REASON_REQUIRED"
    assert (
        codes(s.reissue_line, line, {"reason": "x", "customer_charge": "-1"}, seller)
        == "AMOUNT_INVALID"
    )
    assert (
        codes(s.reissue_line, line, {"reason": "x", "new_details": {"airline": ""}}, seller)
        == "VALIDATION_ERROR"
    )
    preview = s.reissue_preview(line, "5000", "6500")
    assert preview["vendor_balance_after"] == D("77000") and preview["status_after"] == "UNPAID"
    s.record_payment(
        customer,
        {"amount": "86500", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "80000"}],
        seller,
    )
    assert s.reissue_preview(line, "0", "0")["status_after"] == "PAID"
    assert s.reissue_preview(line, "0", "10")["status_after"] == "PARTIALLY_PAID"
    [refund] = s.request_refund(
        [line], {"reason": "x", "vendor_refund_amount": "0", "refund_charge": "0"}, seller
    )
    assert codes(s.reissue_line, line, {"reason": "x"}, seller) == "NOT_REISSUABLE"
    assert codes(s.refund_preview, line, "0", "0") == "REFUND_ALREADY_OPEN"
    assert codes(s.request_refund, [line], {"reason": ""}, seller) == "REASON_REQUIRED"


def test_refund_approval_refusals(seller, approver, customer, abc, make_user):
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    [refund] = s.request_refund(
        [inv.lines.get()],
        {"reason": "x", "vendor_refund_amount": "0", "refund_charge": "0"},
        seller,
    )
    assert codes(s.approve_refund, refund, make_user()) == "FORBIDDEN"
    assert codes(s.reject_refund, refund, "", make_user()) == "FORBIDDEN"
    s.reject_refund(refund, "no", approver)
    assert codes(s.approve_refund, refund, approver) == "NOT_REQUESTED"
    assert codes(s.reject_refund, refund, "", approver) == "NOT_REQUESTED"
    draft = make_invoice(customer, seller, [visa_line()], confirm=False)
    assert codes(s.request_refund, [draft.lines.get()], {"reason": "x"}, seller) == "NOT_REFUNDABLE"


def test_payout_and_credit_rules(seller, approver, customer, abc, cash):
    assert codes(s.pay_out_customer_refund, customer, "0", {}, seller) == "AMOUNT_INVALID"
    assert codes(s.pay_out_customer_refund, customer, "10", {}, seller) == "CREDIT_TOO_LOW"
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    s.record_payment(
        customer,
        {"amount": "80000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "80000"}],
        seller,
    )
    [refund] = s.request_refund(
        [inv.lines.get()],
        {"reason": "x", "vendor_refund_amount": "0", "refund_charge": "0"},
        seller,
    )
    s.approve_refund(refund, approver)
    s.keep_refund_as_credit(refund, seller)
    refund.refresh_from_db()
    assert refund.customer_settlement == "KEPT_AS_CREDIT"
    zero = make_invoice(customer, seller, [ticket_line(abc)])
    [r2] = s.request_refund(
        [zero.lines.get()],
        {"reason": "x", "vendor_refund_amount": "0", "refund_charge": "0"},
        seller,
    )
    s.approve_refund(r2, approver)
    r2.refresh_from_db()
    assert r2.customer_settlement == "KEPT_AS_CREDIT"
    general = s.pay_out_customer_refund(
        customer, "1000", {"method": "CASH", "paying_account": cash}, seller
    )
    assert general.refund is None


def test_vat_reversal_proportional(seller, approver, customer, cash):
    from company.models import CompanySettings
    from company.services import clear_settings_cache

    cs = CompanySettings.load()
    cs.vat_enabled = True
    cs.save()
    clear_settings_cache()
    inv = make_invoice(customer, seller, [visa_line("1000")])
    preview = s.refund_preview(inv.lines.get(), "0", "115")
    assert preview["vat_reversed"] == D("135.00") and preview["revenue_reversed"] == D("900.00")


def test_cancel_refusals(seller, customer, abc, make_user):
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    assert codes(s.cancel_invoice, inv, "x", {}, make_user()) == "FORBIDDEN"
    assert codes(s.cancel_invoice, inv, "", {}, seller) == "REASON_REQUIRED"
    assert (
        codes(s.cancel_invoice, inv, "x", {inv.lines.get().pk: "999999"}, seller)
        == "CHARGE_TOO_HIGH"
    )
    s.cancel_invoice(inv, "x", {str(inv.lines.get().pk): ""}, seller)
    assert codes(s.cancel_invoice, inv, "x", {}, seller) == "NOT_CANCELLABLE"


def test_overdue_notifications_and_lists(seller, customer, time_machine):
    time_machine.move_to("2026-11-24 10:00 +06:00")
    from crm.models import Lead

    lead = Lead.objects.create(customer=customer, source_id="PHONE", service="VISA", owner=seller)
    make_invoice(
        customer,
        seller,
        [visa_line()],
        issue_date=dt.date(2026, 11, 1),
        due_date=dt.date(2026, 11, 2),
        lead=lead,
    )
    assert s.notify_overdue_invoices() == 1 and s.notify_overdue_invoices() == 0
    assert Notification.objects.get(kind="INVOICE_OVERDUE").user == seller
    assert s.invoices_for_lead(lead, seller).count() == 1
    assert len(s.lines_for_customer(customer)) == 1
    cards = s.dashboard_counts(seller, dt.date(2026, 11, 24))
    assert cards[0]["value"] == 1


def test_share_tokens(seller, customer, cash):
    inv = make_invoice(customer, seller, [visa_line()])
    payment = s.record_payment(
        customer,
        {"amount": "3000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "3000"}],
        seller,
    )
    assert s.resolve_share_token("x", "t") is None
    assert s.resolve_share_token("i", "garbage") is None
    assert s.resolve_share_token("r", s.share_token("i", inv)) is None
    assert s.resolve_share_token("r", s.share_token("r", payment)) == payment
    assert "/s/r/" in s.share_link(payment)


def test_vendor_side_helpers(seller, approver, customer, abc, cash):
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    line = inv.lines.get()
    s.reissue_line(line, {"vendor_cost": "0", "customer_charge": "100", "reason": "x"}, seller)
    kinds = [r.kind for r in s.vendor_source_rows(abc)]
    assert "REISSUE" not in kinds
    assert codes(s.line_for_vendor_allocation, 999999, abc) == "LINE_INVALID"
    assert (
        codes(s.get_refund_for_settlement, "00000000-0000-0000-0000-000000000000") == "NOT_PENDING"
    )
    other = make_invoice(customer, seller, [ticket_line(abc, price="5000", cost="4000")])
    s.record_payment(
        customer,
        {"amount": "5000", "method": "CASH", "receiving_account": cash},
        [{"invoice": other, "amount": "5000"}],
        seller,
    )
    [refund] = s.request_refund(
        [other.lines.get()],
        {"reason": "x", "vendor_refund_amount": "4000", "refund_charge": "0"},
        seller,
    )
    s.approve_refund(refund, approver)
    assert all(i["line"].pk != other.lines.get().pk for i in s.vendor_cost_items(abc))
    assert s.pending_vendor_refunds().count() == 1


def test_figure_rows_all_kinds(seller, approver, customer, abc, cash, time_machine):
    time_machine.move_to("2026-11-20 10:00 +06:00")
    start, end = dt.date(2026, 11, 1), dt.date(2026, 11, 30)
    inv = make_invoice(
        customer,
        seller,
        [ticket_line(abc)],
        issue_date=dt.date(2026, 11, 2),
        due_date=dt.date(2026, 11, 2),
    )
    line = inv.lines.get()
    s.reissue_line(line, {"vendor_cost": "1000", "customer_charge": "2000", "reason": "x"}, seller)
    s.record_payment(
        customer,
        {"amount": "82000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "82000"}],
        seller,
    )
    [refund] = s.request_refund(
        [line], {"reason": "x", "vendor_refund_amount": "60000", "refund_charge": "10000"}, seller
    )
    s.approve_refund(refund, approver)
    cancelled = make_invoice(
        customer,
        seller,
        [ticket_line(abc, price="100", cost="50")],
        issue_date=dt.date(2026, 11, 3),
        due_date=dt.date(2026, 11, 3),
    )
    s.cancel_invoice(cancelled, "x", {cancelled.lines.get().pk: "20"}, seller)
    make_invoice(
        customer,
        seller,
        [ticket_line(abc, cost=None)],
        issue_date=dt.date(2026, 11, 4),
        due_date=dt.date(2026, 11, 4),
    )
    figures = s.sales_figures(start, end)
    assert sum(r.amount for r in s.sales_figure_rows("sales", None, start, end)) == sum(
        figures.sales.values()
    )
    assert sum(r.amount for r in s.sales_figure_rows("vendor_costs", None, start, end)) == sum(
        figures.vendor_costs.values()
    )
    assert len(s.sales_figure_rows("cost_missing", None, start, end)) == 1
    assert s.sales_figure_rows("sales", "VISA", start, end) == []
    assert s.sales_figure_rows("unknown", None, start, end) == []
    assert len(s.search_lines_for_expense(inv.number, seller)) == 1


def test_second_refund_after_first_line_refunded(seller, approver, customer, abc, cash):
    inv = make_invoice(customer, seller, [ticket_line(abc), visa_line()])
    s.record_payment(
        customer,
        {"amount": "83000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "83000"}],
        seller,
    )
    ticket, visa = inv.lines.get(service_type="AIR_TICKET"), inv.lines.get(service_type="VISA")
    [r1] = s.request_refund(
        [ticket], {"reason": "x", "vendor_refund_amount": "65000", "refund_charge": "10000"}, seller
    )
    s.approve_refund(r1, approver)
    preview = s.refund_preview(visa, "0", "500")
    assert preview["paid_for_line"] == D("3000") and preview["customer_refund"] == D("2500")


def test_set_vendor_cost_clears_notification(seller, customer, abc, make_user):
    make_user(perms=["sales.change_invoiceline"])
    inv = make_invoice(customer, seller, [ticket_line(abc, cost=None)])
    assert Notification.objects.filter(kind="VENDOR_COST_MISSING", is_read=False).exists()
    s.set_vendor_cost(inv.lines.get(), abc, "1000", "", None, seller)
    assert not Notification.objects.filter(kind="VENDOR_COST_MISSING", is_read=False).exists()


def test_price_line_without_passport_warning(seller, customer):
    from customers.tests.factories import TravellerFactory

    t = TravellerFactory(customer=customer, passport_expiry_date=dt.date(2040, 1, 1))
    assert (
        s.price_invoice(
            customer, [{"quantity": 1, "unit_price": "10", "traveller_ids": [t.pk]}], seller
        ).warnings
        == []
    )


def test_direct_refund_with_vendor_amount_refused(seller, customer):
    inv = make_invoice(customer, seller, [visa_line("3000")])
    line = inv.lines.get()
    line.vendor_cost = D("10")
    line.save()
    assert codes(s.refund_preview, line, "5", "0") == "VENDOR_REFUND_TOO_HIGH"


def test_last_sales_branches(seller, approver, customer, abc, cash, time_machine):
    time_machine.move_to("2026-11-20 10:00 +06:00")
    two = make_invoice(customer, seller, [ticket_line(abc, cost=None), ticket_line(abc, cost=None)])
    first = two.lines.order_by("position").first()
    s.set_vendor_cost(first, abc, "10", "", None, seller)
    assert (
        codes(
            s.record_payment,
            customer,
            {"amount": "10", "method": "CASH", "receiving_account": cash},
            [{"invoice": two, "amount": "20"}],
            seller,
        )
        == "ALLOCATION_TOO_HIGH"
    )
    direct = make_invoice(customer, seller, [visa_line()])
    assert "vendor_balance_after" not in s.reissue_preview(direct.lines.get(), "0", "100")
    cancelled = make_invoice(customer, seller, [ticket_line(abc, price="100", cost="50")])
    s.cancel_invoice(cancelled, "x", {cancelled.lines.get().pk: "20"}, seller)
    assert any(i["amount"] == D("20") for i in s.vendor_cost_items(abc))
    start, end = dt.date(2026, 11, 1), dt.date(2026, 11, 30)
    inv = make_invoice(
        customer,
        seller,
        [ticket_line(abc)],
        issue_date=dt.date(2026, 11, 2),
        due_date=dt.date(2026, 11, 2),
    )
    s.reissue_line(
        inv.lines.get(), {"vendor_cost": "1000", "customer_charge": "2000", "reason": "x"}, seller
    )
    s.record_payment(
        customer,
        {"amount": "82000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "82000"}],
        seller,
    )
    [refund] = s.request_refund(
        [inv.lines.get()],
        {"reason": "x", "vendor_refund_amount": "1000", "refund_charge": "0"},
        seller,
    )
    s.approve_refund(refund, approver)
    assert s.sales_figure_rows("vendor_costs", "VISA", start, end) == []


def test_lead_sales_by_owner_sums_confirmed_invoices_per_lead_owner(seller, customer, make_user):
    from core.constants import DataLevel, Module
    from crm.models import Lead

    other = make_user(name="Other")
    leads = [
        Lead.objects.create(
            customer=customer,
            source_id="PHONE",
            service=service,
            owner=owner,
        )
        for service, owner in (("VISA", seller), ("TOUR", seller), ("HOTEL", other))
    ]
    make_invoice(customer, seller, [visa_line("3000")], lead=leads[0])
    make_invoice(customer, seller, [visa_line("2000")], lead=leads[1])
    make_invoice(customer, seller, [visa_line("500")], lead=leads[2])
    make_invoice(customer, seller, [visa_line("9000")], lead=leads[0], confirm=False)
    make_invoice(customer, seller, [visa_line("7000")])  # not from a lead

    totals = s.lead_sales_by_owner(Lead.objects.filter(pk__in=[leads[0].pk, leads[1].pk]), seller)
    assert totals == {seller.pk: D("5000.00")}

    own_only = make_user(perms=["sales.view_invoice"], levels={Module.SALES: DataLevel.OWN})
    assert s.lead_sales_by_owner(Lead.objects.all(), own_only) == {}


def test_missing_details_message_reads_like_a_sentence(seller, customer):
    from sales.line_details import describe_errors, validate_details

    assert describe_errors(0, validate_details("VISA", {})[3]) == (
        "Item 1: enter the country and visa type."
    )
    hotel = validate_details("HOTEL", {"check_in": "2026-05-02", "check_out": "2026-05-01"})[3]
    assert describe_errors(2, hotel) == "Item 3: enter the hotel. Check-out must be after check-in."
    missing = {"customer": customer, "lines": [{**visa_line(), "details_raw": {}}]}
    with pytest.raises(DomainError) as err:
        s.save_draft(missing, seller)
    assert err.value.message == "Item 1: enter the country and visa type."


def test_single_line_message_has_no_item_number():
    from sales.line_details import describe_errors, validate_details

    assert describe_errors(None, validate_details("TOUR", {})[3]) == "Enter the package."


def test_only_wrong_dates_give_just_that_sentence():
    from sales.line_details import describe_errors, validate_details

    raw = {"hotel": "Hilton", "check_in": "2026-05-02", "check_out": "2026-05-01"}
    assert describe_errors(0, validate_details("HOTEL", raw)[3]) == (
        "Item 1: Check-out must be after check-in."
    )
