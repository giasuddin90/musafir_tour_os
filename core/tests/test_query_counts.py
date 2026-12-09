"""T156: list and detail pages run a fixed number of queries (no N+1) — Constitution VIII.

Each page is measured with a few rows and with many rows; the query count must not grow with the rows.
"""

import datetime as dt

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from core.constants import DataLevel, Module
from core.models import Country
from crm.models import Lead
from customers.tests.factories import CustomerFactory
from finance.models import ExpenseCategory
from finance.services import record_expense
from finance.tests.factories import MoneyAccountFactory
from knowledge.tests.factories import KnowledgeArticleFactory
from messaging.tests.factories import ChannelAccountFactory, ConversationFactory, InteractionFactory
from sales.tests.factories import make_invoice, ticket_line, visa_line
from vendors.tests.factories import VendorFactory

pytestmark = pytest.mark.django_db
ALL = [
    "crm.view_lead",
    "messaging.view_conversation",
    "messaging.add_interaction",
    "customers.view_customer",
    "sales.view_invoice",
    "sales.view_cost_price",
    "vendors.view_vendor",
    "finance.view_expense",
    "finance.view_profit_loss",
    "sales.add_invoice",
    "knowledge.view_knowledgearticle",
    "knowledge.change_knowledgearticle",
]


@pytest.fixture
def boss(make_user):
    levels = {m: DataLevel.COMPANY for m in Module.values}
    return make_user(perms=ALL, levels=levels, name="Boss")


def count(client, url):
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(url)
    assert response.status_code == 200, url
    return len(ctx.captured_queries)


def grow(n, boss, branch, vendor, account, category, channel):
    for i in range(n):
        customer = CustomerFactory(owner=boss, branch=branch)
        Lead.objects.create(
            customer=customer, source_id="PHONE", service="VISA", owner=boss, branch=branch
        )
        conv = ConversationFactory(channel_account=channel, customer=customer, branch=branch)
        InteractionFactory(conversation=conv, occurred_at=timezone.now() - dt.timedelta(minutes=i))
        make_invoice(customer, boss, [ticket_line(vendor), visa_line()])
        record_expense({"category": category, "amount": "100", "paid_from": account}, None, boss)
        article = KnowledgeArticleFactory(owner=boss)
        article.countries.set(Country.objects.filter(code__in=["SA", "TH"]))


URLS = [
    "/leads/",
    "/inbox/",
    "/api/inbox/",
    "/customers/",
    "/invoices/",
    "/accounts/expenses/",
    "/accounts/expense-report/",
    "/accounts/profit-loss/",
    "/vendors/",
    "/knowledge/",
]


def test_lists_do_not_grow_with_rows(client, boss, branch):
    vendor = VendorFactory()
    account = MoneyAccountFactory(kind="CASH")
    category = ExpenseCategory.objects.create(name="Utilities")
    channel = ChannelAccountFactory()
    client.force_login(boss)
    grow(2, boss, branch, vendor, account, category, channel)
    small = {url: count(client, url) for url in URLS}
    grow(6, boss, branch, vendor, account, category, channel)
    large = {url: count(client, url) for url in URLS}
    grown = {url: (small[url], large[url]) for url in URLS if large[url] > small[url]}
    assert grown == {}


def test_detail_pages_are_bounded(client, boss, branch, django_assert_max_num_queries):
    vendor = VendorFactory()
    customer = CustomerFactory(owner=boss, branch=branch)
    conv = ConversationFactory(customer=customer, branch=branch)
    for i in range(20):
        InteractionFactory(conversation=conv, occurred_at=timezone.now() - dt.timedelta(minutes=i))
    invoice = make_invoice(customer, boss, [ticket_line(vendor), visa_line(), visa_line("100")])
    client.force_login(boss)
    for url, limit in [
        (f"/customers/{customer.pk}/", 70),
        (f"/invoices/{invoice.pk}/", 70),
        (f"/inbox/{conv.pk}/", 45),
        (f"/api/inbox/{conv.pk}/messages/", 25),
        (f"/vendors/{vendor.pk}/", 60),
        (f"/knowledge/{KnowledgeArticleFactory().pk}/", 30),
    ]:
        with django_assert_max_num_queries(limit):
            assert client.get(url).status_code == 200
