"""T021: customer matching and duplicate flags."""

import pytest

from customers.models import Customer, DuplicateFlag
from customers.normalise import normalise_email, normalise_id, normalise_phone
from customers.services import ContactInfo, find_matches, get_or_create_from_contact
from customers.tests.factories import CustomerFactory, TravellerFactory


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("01711000000", "+8801711000000"),
        ("+880 1711-000000", "+8801711000000"),
        ("8801711000000", "+8801711000000"),
        ("+971 50 123 4567", "+971501234567"),
        ("", ""),
    ],
)
def test_phone_normalisation(raw, expected):
    assert normalise_phone(raw) == expected


def test_email_and_id_normalisation():
    assert normalise_email(" Rahim@Example.COM ") == "rahim@example.com"
    assert normalise_id(" eb 123-4567 ") == "EB1234567"


@pytest.mark.django_db
def test_single_match_links(branch):
    existing = CustomerFactory(primary_phone="01711000000", branch=branch)
    customer, created = get_or_create_from_contact(
        ContactInfo(phone="+8801711000000"), None, branch
    )
    assert not created and customer == existing


@pytest.mark.django_db
def test_empty_values_never_match(branch):
    CustomerFactory(primary_phone="", email="")
    assert not find_matches(phone="", email="").customer_ids


@pytest.mark.django_db
def test_conflict_flags_and_never_merges(branch):
    by_phone = CustomerFactory(primary_phone="01711000000", branch=branch)
    other = CustomerFactory(primary_phone="01811000000", branch=branch)
    TravellerFactory(customer=other, passport_number="EB7654321")
    customer, created = get_or_create_from_contact(
        ContactInfo(phone="01711000000", passport="eb 7654321"), None, branch
    )
    assert customer == by_phone and not created
    assert DuplicateFlag.objects.filter(status="OPEN", matched_on="PASSPORT").count() == 1
    assert Customer.objects.count() == 2


@pytest.mark.django_db
def test_no_match_creates_unassigned_customer(branch):
    customer, created = get_or_create_from_contact(
        ContactInfo(name="New Contact", phone="01911000000", whatsapp_id="8801911000000"),
        None,
        branch,
    )
    assert created and customer.owner is None
    assert customer.whatsapp_id == "8801911000000"
