"""T059: assignment rules and no-response reassignment."""

import datetime as dt

import pytest
from django.utils import timezone

from core.models import Notification
from crm.models import AssignmentRule, Lead
from crm.services import assign_lead, reassign_unanswered_leads

pytestmark = pytest.mark.django_db


@pytest.fixture
def execs(make_user):
    return [make_user(name=f"Exec {i}") for i in range(3)]


def visa_lead(source="WHATSAPP"):
    return Lead.objects.create(source_id=source, service="VISA", contact_name="x")


def test_round_robin_rotates(execs):
    rule = AssignmentRule.objects.create(
        name="Visa", priority=1, service="VISA", strategy="ROUND_ROBIN"
    )
    rule.pool.set(execs)
    owners = [assign_lead(visa_lead()).owner for _ in range(4)]
    assert owners == [execs[0], execs[1], execs[2], execs[0]]
    assert Notification.objects.filter(kind="LEAD_ASSIGNED", user=execs[1]).count() == 1


def test_priority_and_service_match(execs):
    low = AssignmentRule.objects.create(name="Any", priority=50, strategy="FIXED_USER")
    low.pool.set([execs[2]])
    hotel = AssignmentRule.objects.create(
        name="Hotel", priority=1, service="HOTEL", strategy="FIXED_USER"
    )
    hotel.pool.set([execs[0]])
    assert assign_lead(visa_lead()).owner == execs[2]


def test_manual_strategy_leaves_auto_lead_unassigned_and_notifies_pickup(make_user):
    picker = make_user(perms=["messaging.view_unassigned_conversation"])
    AssignmentRule.objects.create(name="Manual", priority=1, strategy="MANUAL")
    lead = assign_lead(visa_lead())
    assert lead.owner is None
    assert Notification.objects.filter(user=picker, kind="UNASSIGNED_LEAD").exists()


def test_reassign_after_response_minutes(execs, time_machine):
    rule = AssignmentRule.objects.create(
        name="Visa", priority=1, service="VISA", strategy="ROUND_ROBIN", response_minutes=30
    )
    rule.pool.set(execs)
    time_machine.move_to(dt.datetime(2026, 11, 24, 17, 50, tzinfo=timezone.get_current_timezone()))
    lead = assign_lead(visa_lead())
    assert lead.owner == execs[0]
    time_machine.move_to(dt.datetime(2026, 11, 24, 18, 10, tzinfo=timezone.get_current_timezone()))
    assert reassign_unanswered_leads() == 0  # only 20 minutes passed
    time_machine.move_to(dt.datetime(2026, 11, 24, 18, 25, tzinfo=timezone.get_current_timezone()))
    assert reassign_unanswered_leads() == 1
    lead.refresh_from_db()
    assert lead.owner == execs[1]
    assert Notification.objects.filter(kind="LEAD_REASSIGNED", user=execs[0]).exists()
    assert Notification.objects.filter(kind="LEAD_REASSIGNED", user=execs[1]).exists()
    assert lead.stage_changes.filter(reason="REASSIGNED").exists()


def test_responded_leads_are_not_reassigned(execs, time_machine):
    rule = AssignmentRule.objects.create(
        name="Visa", priority=1, service="VISA", strategy="ROUND_ROBIN", response_minutes=30
    )
    rule.pool.set(execs)
    lead = assign_lead(visa_lead())
    Lead.objects.filter(pk=lead.pk).update(first_response_at=timezone.now())
    time_machine.move_to(timezone.now() + dt.timedelta(hours=3))
    assert reassign_unanswered_leads() == 0
