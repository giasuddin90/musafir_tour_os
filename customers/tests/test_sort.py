"""Customer list sorting: recent activity by default, plus name and date-added choices."""

import datetime as dt

import pytest
from django.utils import timezone

from core.constants import DataLevel, Module
from customers.constants import CustomerSort
from customers.models import Customer
from customers.services import sort_customers
from customers.tests.factories import CustomerFactory, TravellerFactory
from messaging.tests.factories import ConversationFactory, InteractionFactory

pytestmark = pytest.mark.django_db


def _aged(name, days, **kwargs):
    """A customer created and last edited `days` ago."""
    customer = CustomerFactory(name=name, **kwargs)
    then = timezone.now() - dt.timedelta(days=days)
    Customer.objects.filter(pk=customer.pk).update(created_at=then, updated_at=then)
    return customer


def _names(sort):
    return [c.name for c in sort_customers(Customer.objects.all(), sort)]


def test_activity_puts_latest_message_first():
    _aged("Arif", 10)
    karim = _aged("Karim", 30)
    _aged("Zara", 5)
    InteractionFactory(conversation=ConversationFactory(customer=karim))
    assert _names(CustomerSort.ACTIVITY) == ["Karim", "Zara", "Arif"]


def test_activity_counts_related_records():
    old = _aged("Old", 40)
    _aged("Mid", 20)
    traveller = TravellerFactory(customer=old)
    assert traveller.updated_at > timezone.now() - dt.timedelta(minutes=1)
    assert _names(CustomerSort.ACTIVITY)[0] == "Old"


def test_activity_falls_back_to_last_edit():
    _aged("Arif", 10)
    _aged("Zara", 2)
    assert _names(CustomerSort.ACTIVITY) == ["Zara", "Arif"]


def test_name_and_date_choices():
    _aged("Babul", 3)
    _aged("Amina", 1)
    _aged("Chandni", 9)
    assert _names(CustomerSort.NAME) == ["Amina", "Babul", "Chandni"]
    assert _names(CustomerSort.NAME_DESC) == ["Chandni", "Babul", "Amina"]
    assert _names(CustomerSort.NEWEST) == ["Amina", "Babul", "Chandni"]
    assert _names(CustomerSort.OLDEST) == ["Chandni", "Babul", "Amina"]


def test_unknown_sort_uses_activity():
    _aged("Arif", 10)
    _aged("Zara", 2)
    assert _names("bogus") == ["Zara", "Arif"]


@pytest.fixture
def staff(make_user):
    return make_user(perms=["customers.view_customer"], levels={Module.CUSTOMERS: DataLevel.OWN})


def test_list_default_sort_is_activity(client, staff):
    _aged("Arif Hossain", 10, owner=staff)
    _aged("Zara Rahman", 1, owner=staff)
    client.force_login(staff)
    html = client.get("/customers/").content.decode()
    assert html.index("Zara Rahman") < html.index("Arif Hossain")
    assert 'name="sort"' in html
    # A visible Search button: phone keyboards may have no Enter key.
    assert 'class="btn btn-soft cust-pane__search-btn" type="submit"' in html


def test_list_sort_by_name_keeps_choice_in_links(client, staff):
    customer = _aged("Arif Hossain", 10, owner=staff)
    _aged("Zara Rahman", 1, owner=staff)
    client.force_login(staff)
    html = client.get("/customers/?sort=name").content.decode()
    assert html.index("Arif Hossain") < html.index("Zara Rahman")
    assert f"/customers/{customer.pk}/?sort=name" in html
    assert '<option value="name" selected>' in html
