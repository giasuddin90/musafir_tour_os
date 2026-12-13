"""Lead list page: summary strip, removable filter chips and one primary action."""

import datetime as dt
import re

import pytest
from django.utils import timezone

from core.constants import DataLevel, Module
from crm.models import FollowUp, Lead

pytestmark = pytest.mark.django_db
PERMS = ["crm.view_lead", "crm.add_lead", "crm.change_lead"]


@pytest.fixture
def exec_(make_user):
    return make_user(perms=PERMS, levels={Module.CRM: DataLevel.COMPANY})


def make_lead(**extra):
    fields = {"contact_name": "Rahim", "source_id": "PHONE", "service": "VISA"}
    return Lead.objects.create(**{**fields, **extra})


def test_summary_counts_open_new_unassigned_and_overdue(client, exec_):
    old = make_lead(owner=exec_)
    Lead.objects.filter(pk=old.pk).update(created_at=timezone.now() - dt.timedelta(days=3))
    make_lead(owner=None, source_id="WHATSAPP")
    make_lead(owner=None, source_id="WHATSAPP", stage="WON")
    FollowUp.objects.create(
        lead=old, due_at=timezone.now() - dt.timedelta(hours=2), assigned_to=exec_
    )
    client.force_login(exec_)
    summary = client.get("/leads/").context["summary"]
    assert summary == {"open": 2, "new_today": 1, "unassigned": 1, "overdue": 1}


def test_summary_ignores_leads_outside_scope(client, make_user):
    own = make_user(perms=PERMS, levels={Module.CRM: DataLevel.OWN})
    make_lead(owner=make_user(name="Colleague"), source_id="WHATSAPP")
    client.force_login(own)
    assert client.get("/leads/").context["summary"]["open"] == 0


def test_active_filters_become_removable_chips(client, exec_):
    client.force_login(exec_)
    chips = client.get("/leads/?owner=none&service=VISA&score=HOT").context["active_filters"]
    labels = [label for label, _url in chips]
    assert labels == ["Visa", "Unassigned"]
    service_url = dict(chips)["Visa"]
    assert (
        "service=" not in service_url and "owner=none" in service_url and "score=HOT" in service_url
    )


def test_list_has_one_primary_button(client, exec_):
    make_lead(owner=exec_)
    client.force_login(exec_)
    html = client.get("/leads/").content.decode()
    assert len(re.findall(r'class="btn btn-primary', html)) == 1
