"""Lead detail page: one primary action, next-stage move, lost flow and follow-up order."""

import datetime as dt
import re

import pytest
from django.utils import timezone

from core.constants import DataLevel, Module
from crm.models import FollowUp, Lead, LossReason
from crm.views import next_stage, other_stages

pytestmark = pytest.mark.django_db
PERMS = [
    "crm.view_lead",
    "crm.change_lead",
    "crm.view_followup",
    "crm.add_followup",
    "crm.change_followup",
]


@pytest.fixture
def exec_(make_user):
    return make_user(perms=PERMS, levels={Module.CRM: DataLevel.OWN})


def make_lead(owner, branch, **extra):
    fields = {
        "contact_name": "Rahim",
        "source_id": "PHONE",
        "service": "VISA",
        "owner": owner,
        "branch": branch,
    }
    return Lead.objects.create(**{**fields, **extra})


@pytest.mark.parametrize(
    "stage,expected",
    [("NEW", "CONTACTED"), ("OFFER_SENT", "FOLLOW_UP"), ("FOLLOW_UP", "WON"), ("WON", None)],
)
def test_next_stage_walks_the_pipeline(exec_, branch, stage, expected):
    lead = make_lead(exec_, branch, stage=stage)
    found = next_stage(lead)
    assert (found.value if found else None) == expected


def test_next_stage_is_none_for_lost():
    assert next_stage(Lead(stage="LOST")) is None


def test_other_stages_skip_current_and_lost(exec_, branch):
    values = [value for value, _label in other_stages(make_lead(exec_, branch, stage="QUALIFIED"))]
    assert "QUALIFIED" not in values and "LOST" not in values
    assert values[0] == "NEW" and values[-1] == "WON"


def test_open_lead_has_one_primary_move_button(client, exec_, branch):
    lead = make_lead(exec_, branch, stage="NEW")
    LossReason.objects.create(name="Price")
    client.force_login(exec_)
    html = client.get(f"/leads/{lead.pk}/").content.decode()
    assert len(re.findall(r'class="btn btn-primary', html)) == 1
    assert "Move to Contacted" in html
    assert f'action="/leads/{lead.pk}/lose/"' in html and "Price" in html


def test_closed_lead_offers_reopen_not_move(client, make_user, branch):
    manager = make_user(perms=[*PERMS, "crm.reopen_lead"], levels={Module.CRM: DataLevel.OWN})
    lead = make_lead(manager, branch, stage="WON")
    client.force_login(manager)
    html = client.get(f"/leads/{lead.pk}/").content.decode()
    assert "Move to" not in html and f'action="/leads/{lead.pk}/reopen/"' in html


def test_old_lead_shows_created_date_without_ago(client, exec_, branch):
    lead = make_lead(exec_, branch)
    Lead.objects.filter(pk=lead.pk).update(created_at=timezone.now() - dt.timedelta(days=30))
    client.force_login(exec_)
    html = client.get(f"/leads/{lead.pk}/").content.decode()
    assert " ago" not in html


def test_pending_follow_ups_come_first(client, exec_, branch):
    lead = make_lead(exec_, branch)
    now = timezone.now()
    FollowUp.objects.create(
        lead=lead,
        due_at=now - dt.timedelta(days=2),
        note="Called back",
        status="DONE",
        assigned_to=exec_,
    )
    FollowUp.objects.create(
        lead=lead, due_at=now + dt.timedelta(days=1), note="Send visa list", assigned_to=exec_
    )
    client.force_login(exec_)
    html = client.get(f"/leads/{lead.pk}/").content.decode()
    assert html.index("Send visa list") < html.index("Called back")
    assert "lead-next" in html
