"""T139: expenses."""

import datetime as dt
from decimal import Decimal as D

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from audit.models import AuditEntry
from core.exceptions import DomainError
from finance.models import Expense
from finance.services import delete_expense, record_expense, restore_expense, update_expense
from sales.tests.factories import make_invoice, visa_line

pytestmark = pytest.mark.django_db


def test_record_number_and_rules(accountant, cats, bank):
    e = record_expense(
        {
            "spent_on": timezone.localdate(),
            "category": cats["Office rent"],
            "amount": "6000",
            "paid_from": bank,
            "payee": "Rahim Properties",
        },
        None,
        accountant,
    )
    assert e.number.startswith(f"EXP-{timezone.localdate().year}-")
    cats["Other"].is_active = False
    cats["Other"].save()
    with pytest.raises(DomainError):
        record_expense(
            {"category": cats["Other"], "amount": "1", "paid_from": bank}, None, accountant
        )
    from finance.tests.factories import MoneyAccountFactory

    closed_cash = MoneyAccountFactory(kind="CASH", is_active=False)
    with pytest.raises(DomainError):
        record_expense(
            {"category": cats["Utilities"], "amount": "1", "paid_from": closed_cash},
            None,
            accountant,
        )
    with pytest.raises(DomainError):
        record_expense(
            {
                "spent_on": timezone.localdate() + dt.timedelta(days=1),
                "category": cats["Utilities"],
                "amount": "1",
                "paid_from": bank,
            },
            None,
            accountant,
        )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Expense.objects.filter(pk=e.pk).update(amount=0)


def test_linked_line_must_be_confirmed_and_in_scope(
    accountant, cats, bank, seller, customer, make_user
):
    draft = make_invoice(customer, seller, [visa_line()], confirm=False)
    with pytest.raises(DomainError) as err:
        record_expense(
            {
                "category": cats["Booking-related costs"],
                "amount": "500",
                "paid_from": bank,
                "invoice_line": draft.lines.get().pk,
            },
            None,
            accountant,
        )
    assert err.value.code == "LINE_NOT_LINKABLE"
    inv = make_invoice(customer, seller, [visa_line()])
    outsider = make_user(perms=["finance.add_expense"])
    with pytest.raises(DomainError):
        record_expense(
            {
                "category": cats["Booking-related costs"],
                "amount": "500",
                "paid_from": bank,
                "invoice_line": inv.lines.get().pk,
            },
            None,
            outsider,
        )
    e = record_expense(
        {
            "category": cats["Booking-related costs"],
            "amount": "500",
            "paid_from": bank,
            "invoice_line": inv.lines.get().pk,
        },
        None,
        accountant,
    )
    assert e.invoice_line == inv.lines.get()


def test_edit_delete_restore_are_audited(accountant, cats, bank):
    e = record_expense(
        {"category": cats["Internet & phone"], "amount": "1500", "paid_from": bank},
        None,
        accountant,
    )
    update_expense(e, {"amount": "2000"}, accountant)
    delete_expense(e, accountant)
    assert not Expense.objects.filter(pk=e.pk).exists()
    restore_expense(Expense.all_objects.get(pk=e.pk), accountant)
    actions = list(AuditEntry.objects.filter(object_id=str(e.pk)).values_list("action", flat=True))
    assert {"CREATE", "UPDATE", "DELETE", "RESTORE"} <= set(actions)
    update = AuditEntry.objects.get(object_id=str(e.pk), action="UPDATE")
    assert update.changes["amount"] == ["1500.00", "2000.00"]
    assert Expense.objects.get(pk=e.pk).amount == D("2000")
