"""T086: merge and duplicate resolution."""

import pytest

from crm.models import Lead
from customers.models import Customer, DuplicateFlag
from customers.services import merge_customers
from customers.tests.factories import CustomerFactory, TravellerFactory
from messaging.tests.factories import ConversationFactory, InteractionFactory

pytestmark = pytest.mark.django_db


def test_merge_moves_everything(make_user, branch):
    user = make_user()
    survivor = CustomerFactory(branch=branch)
    dup = CustomerFactory(branch=branch, email="dup@example.com")
    TravellerFactory(customer=dup)
    Lead.objects.create(customer=dup, source_id="PHONE", service="VISA", owner=user, branch=branch)
    conv = ConversationFactory(customer=dup)
    InteractionFactory(conversation=conv)
    merge_customers(survivor, dup, user)
    assert survivor.travellers.count() == 1
    assert Lead.objects.get().customer == survivor
    conv.refresh_from_db()
    assert conv.customer == survivor
    assert not Customer.objects.filter(pk=dup.pk).exists()
    gone = Customer.all_objects.get(pk=dup.pk)
    assert gone.merged_into == survivor
    survivor.refresh_from_db()
    assert survivor.email == "dup@example.com"


def test_flags_resolve(client, make_user, branch):
    user = make_user(perms=["customers.merge_customer", "customers.view_customer"])
    a, b = CustomerFactory(branch=branch), CustomerFactory(branch=branch)
    flag = DuplicateFlag.objects.create(customer_a=a, customer_b=b, matched_on="PHONE")
    client.force_login(user)
    assert client.get("/customers/duplicates/").status_code == 200
    client.post(f"/customers/duplicates/{flag.pk}/not-duplicate/")
    flag.refresh_from_db()
    assert flag.status == "NOT_DUPLICATE"
    flag2 = DuplicateFlag.objects.create(customer_a=a, customer_b=b, matched_on="EMAIL")
    client.post(f"/customers/duplicates/{flag2.pk}/merge/", {"keep": str(a.pk)})
    flag2.refresh_from_db()
    assert flag2.status == "MERGED"
    assert not Customer.objects.filter(pk=b.pk).exists()
