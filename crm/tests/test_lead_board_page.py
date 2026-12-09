"""Lead board: stage bar, overdue follow-up marker and the no-JavaScript move control."""

import datetime as dt

import pytest
from django.utils import timezone

from core.constants import DataLevel, Module
from crm.models import FollowUp, Lead

pytestmark = pytest.mark.django_db
PERMS = ["crm.view_lead", "crm.change_lead"]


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


def board_leads(response):
    return {
        lead.contact_name: lead
        for _s, _l, leads, _t in response.context["columns"]
        for lead in leads
    }


def test_cards_know_about_overdue_follow_ups(client, exec_, branch):
    late = make_lead(exec_, branch, contact_name="Late")
    soon = make_lead(exec_, branch, contact_name="Soon")
    make_lead(exec_, branch, contact_name="None")
    now = timezone.now()
    FollowUp.objects.create(lead=late, due_at=now - dt.timedelta(hours=3), assigned_to=exec_)
    FollowUp.objects.create(lead=soon, due_at=now + dt.timedelta(hours=3), assigned_to=exec_)
    FollowUp.objects.create(
        lead=soon, due_at=now - dt.timedelta(days=2), assigned_to=exec_, status="DONE"
    )
    client.force_login(exec_)
    response = client.get("/leads/board/")
    leads = board_leads(response)
    assert leads["Late"].has_overdue_follow_up
    assert not leads["Soon"].has_overdue_follow_up and not leads["None"].has_overdue_follow_up
    assert response.content.decode().count("kanban__overdue") == 1


def test_board_has_stage_bar_and_move_control(client, exec_, branch):
    lead = make_lead(exec_, branch)
    client.force_login(exec_)
    html = client.get("/leads/board/").content.decode()
    assert 'href="#col-NEW"' in html and 'href="#col-LOST"' in html
    assert f'action="/leads/{lead.pk}/stage/"' in html
