"""Balance invariants (SC-012): each customer's and vendor's balance equals the sum of its ledger rows."""

from decimal import Decimal


def assert_customer_invariant(customer):
    from sales.services import customer_balance, customer_ledger_rows

    rows = customer_ledger_rows(customer)
    assert customer_balance(customer) == sum((r.amount for r in rows), Decimal("0"))
    if rows:
        assert rows[-1].running == customer_balance(customer)


def assert_vendor_invariant(vendor):
    from vendors.services import vendor_balance, vendor_ledger_rows

    rows = vendor_ledger_rows(vendor)
    assert vendor_balance(vendor).owed == sum((r.amount for r in rows), Decimal("0"))
