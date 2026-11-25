"""T018: audit trail."""

import pytest
from django.db import DatabaseError, IntegrityError, transaction

from audit.models import AuditEntry
from audit.services import record
from customers.tests.factories import CustomerFactory, TravellerFactory

pytestmark = pytest.mark.django_db


def test_update_records_field_diff(make_user):
    from core.context import acting_as

    user = make_user()
    customer = CustomerFactory(primary_phone="01711000001")
    with acting_as(user, "10.0.0.1", "pytest"):
        customer.primary_phone = "01711000002"
        customer.save()
    entry = AuditEntry.objects.filter(action="UPDATE").latest("id")
    assert entry.actor == user
    assert entry.changes["primary_phone"] == ["+8801711000001", "+8801711000002"]
    assert entry.ip_address == "10.0.0.1"


def test_sensitive_values_are_masked():
    traveller = TravellerFactory(passport_number="EB1234567")
    from django.contrib.contenttypes.models import ContentType

    entry = AuditEntry.objects.get(
        content_type=ContentType.objects.get_for_model(traveller),
        object_id=str(traveller.pk),
        action="CREATE",
    )
    stored = entry.changes["passport_number"][1]
    assert "EB12345" not in stored
    assert stored.endswith("67")


def test_unchanged_save_writes_nothing():
    customer = CustomerFactory()
    count = AuditEntry.objects.count()
    customer.save()
    assert AuditEntry.objects.count() == count


def test_explicit_record(make_user):
    user = make_user()
    entry = record(user, "EXPORT", "Profit & loss CSV", {"start": "2026-11-01"})
    assert entry.action == "EXPORT"
    assert entry.object_repr == "Profit & loss CSV"


def test_sign_in_and_failure_are_audited(client, make_user):
    user = make_user()
    client.post("/auth/sign-in/", {"email": user.email, "password": "wrong"})
    client.post("/auth/sign-in/", {"email": user.email, "password": "Passw0rd!x"})
    actions = list(AuditEntry.objects.values_list("action", flat=True))
    assert "SIGN_IN_FAILED" in actions
    assert "SIGN_IN" in actions


def test_database_blocks_update_and_delete(make_user):
    entry = record(make_user(), "EXPORT", "x")
    with pytest.raises((DatabaseError, IntegrityError)):
        with transaction.atomic():
            AuditEntry.objects.filter(pk=entry.pk).update(action="DELETE")
    with pytest.raises((DatabaseError, IntegrityError)):
        with transaction.atomic():
            AuditEntry.objects.filter(pk=entry.pk).delete()
    assert AuditEntry.objects.filter(pk=entry.pk, action="EXPORT").exists()
