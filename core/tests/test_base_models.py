"""T013: base models."""

import uuid

import pytest

from customers.models import Customer
from customers.tests.factories import CustomerFactory

pytestmark = pytest.mark.django_db


def test_timestamps_are_set():
    customer = CustomerFactory()
    assert customer.created_at is not None
    assert customer.updated_at is not None


def test_uuid_primary_key():
    customer = CustomerFactory()
    assert isinstance(customer.pk, uuid.UUID)


def test_soft_delete_hides_from_default_manager_and_restore(make_user):
    user = make_user()
    customer = CustomerFactory()
    customer.soft_delete(user)
    assert not Customer.objects.filter(pk=customer.pk).exists()
    assert Customer.all_objects.filter(pk=customer.pk).exists()
    assert customer.is_deleted
    customer.restore()
    assert Customer.objects.filter(pk=customer.pk).exists()


def test_hard_delete_is_refused():
    customer = CustomerFactory()
    with pytest.raises(PermissionError):
        customer.delete()
