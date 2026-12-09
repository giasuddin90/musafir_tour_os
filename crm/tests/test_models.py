"""T058: lead stage rules and constraints."""

import pytest
from django.db import IntegrityError, transaction

from core.exceptions import DomainError
from crm.models import Lead, LossReason
from crm.services import move_stage
from customers.tests.factories import CustomerFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def lead(make_user, branch):
    owner = make_user(perms=["crm.change_lead"])
    return Lead.objects.create(
        contact_name="Rahim",
        source_id="PHONE",
        service="VISA",
        owner=owner,
        branch=branch,
        customer=CustomerFactory(branch=branch),
    )


def test_open_stages_move_freely(lead):
    move_stage(lead, "QUALIFIED", lead.owner)
    move_stage(lead, "CONTACTED", lead.owner)
    lead.refresh_from_db()
    assert lead.stage == "CONTACTED"
    assert lead.first_response_at is not None


def test_lost_needs_reason(lead):
    with pytest.raises(DomainError) as err:
        move_stage(lead, "LOST", lead.owner)
    assert err.value.code == "LOSS_REASON_REQUIRED"
    move_stage(lead, "LOST", lead.owner, LossReason.objects.create(name="Price"))
    lead.refresh_from_db()
    assert lead.stage == "LOST" and lead.closed_at is not None


def test_reopen_needs_permission(lead, make_user):
    move_stage(lead, "WON", lead.owner)
    with pytest.raises(DomainError) as err:
        move_stage(lead, "CONTACTED", lead.owner)
    assert err.value.code == "REOPEN_NOT_ALLOWED"
    manager = make_user(perms=["crm.reopen_lead", "crm.change_lead"])
    move_stage(lead, "CONTACTED", manager)
    lead.refresh_from_db()
    assert lead.stage == "CONTACTED" and lead.closed_at is None


def test_won_to_lost_is_invalid(lead):
    move_stage(lead, "WON", lead.owner)
    with pytest.raises(DomainError) as err:
        move_stage(lead, "LOST", lead.owner, LossReason.objects.create(name="X"))
    assert err.value.code == "INVALID_TRANSITION"


def test_one_open_lead_per_customer_and_service(lead):
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Lead.objects.create(
                source_id="PHONE",
                service="VISA",
                owner=lead.owner,
                branch=lead.branch,
                customer=lead.customer,
            )
    Lead.objects.create(
        source_id="PHONE",
        service="HOTEL",
        owner=lead.owner,
        branch=lead.branch,
        customer=lead.customer,
    )


def test_owner_may_be_null_only_for_auto_sources(branch):
    Lead.objects.create(source_id="WHATSAPP", service="VISA", branch=branch)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Lead.objects.create(source_id="PHONE", service="VISA", branch=branch)


def test_stage_changes_are_recorded(lead):
    move_stage(lead, "QUALIFIED", lead.owner)
    change = lead.stage_changes.first()
    assert (change.from_stage, change.to_stage) == ("NEW", "QUALIFIED")
