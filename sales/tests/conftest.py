"""Shared sales fixtures: a seller who sees cost, demo customer and vendor."""

import pytest

from core.constants import DataLevel, Module

SELLER_PERMS = [
    "sales.view_invoice",
    "sales.add_invoice",
    "sales.change_invoice",
    "sales.delete_invoice",
    "sales.view_payment",
    "sales.add_payment",
    "sales.view_linerefund",
    "sales.request_refund",
    "sales.reissue_invoiceline",
    "sales.view_cost_price",
    "sales.cancel_invoice",
    "sales.add_customerrefundpayout",
    "sales.change_invoiceline",
    "customers.view_customer",
]


@pytest.fixture
def seller(make_user):
    return make_user(
        perms=SELLER_PERMS,
        levels={Module.SALES: DataLevel.COMPANY, Module.CUSTOMERS: DataLevel.COMPANY},
        name="Seller",
    )


@pytest.fixture
def approver(make_user):
    return make_user(
        perms=SELLER_PERMS + ["sales.approve_refund"],
        levels={Module.SALES: DataLevel.COMPANY},
        name="Accounts",
    )


@pytest.fixture
def customer(branch, seller):
    from customers.tests.factories import CustomerFactory

    return CustomerFactory(
        name="Rahman Family", branch=branch, owner=seller, email="rahman@example.com"
    )


@pytest.fixture
def abc(db):
    from vendors.tests.factories import VendorFactory

    return VendorFactory(name="ABC Consolidator", vendor_type="CONSOLIDATOR")


@pytest.fixture
def cash(db):
    from sales.tests.factories import cash_account

    return cash_account()


@pytest.fixture
def bkash(db):
    from sales.tests.factories import bkash_account

    return bkash_account()
