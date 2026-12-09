"""Follow-ups page: day buckets, summary counts and the done list."""

import datetime as dt

import pytest
import time_machine

from core.constants import DataLevel, Module
from crm.models import FollowUp, Lead
from crm.views import followup_bucket

pytestmark = pytest.mark.django_db
PERMS = ["crm.view_followup", "crm.change_followup", "crm.view_lead"]
DHAKA = dt.timezone(dt.timedelta(hours=6))
# Tuesday 9 Dec 2026, 10:00 in Dhaka.
NOW = dt.datetime(2026, 12, 9, 10, 0, tzinfo=DHAKA)


@pytest.fixture
def exec_(make_user):
    return make_user(perms=PERMS, levels={Module.CRM: DataLevel.OWN})


@pytest.mark.parametrize(
    ("due", "bucket"),
    [
        (dt.datetime(2026, 12, 8, 18, 0, tzinfo=DHAKA), "overdue"),
        (dt.datetime(2026, 12, 9, 9, 59, tzinfo=DHAKA), "overdue"),
        (dt.datetime(2026, 12, 9, 23, 0, tzinfo=DHAKA), "today"),
        (dt.datetime(2026, 12, 10, 0, 30, tzinfo=DHAKA), "tomorrow"),
        (dt.datetime(2026, 12, 15, 12, 0, tzinfo=DHAKA), "week"),
        (dt.datetime(2026, 12, 16, 12, 0, tzinfo=DHAKA), "later"),
    ],
)
def test_followup_bucket(due, bucket):
    assert followup_bucket(due, NOW) == bucket


def make_follow_up(user, branch, due, **extra):
    lead = Lead.objects.create(
        contact_name="Rahim", source_id="PHONE", service="VISA", owner=user, branch=branch
    )
    return FollowUp.objects.create(lead=lead, due_at=due, assigned_to=user, **extra)


@time_machine.travel(NOW, tick=False)
def test_page_groups_pending_by_day_and_counts(client, exec_, branch):
    make_follow_up(exec_, branch, NOW - dt.timedelta(hours=2))
    make_follow_up(exec_, branch, NOW + dt.timedelta(hours=3))
    make_follow_up(exec_, branch, NOW + dt.timedelta(days=3))
    make_follow_up(
        exec_, branch, NOW - dt.timedelta(days=1), status="DONE", completed_at=NOW, outcome="Paid"
    )
    client.force_login(exec_)
    response = client.get("/follow-ups/")
    assert response.context["summary"] == {"overdue": 1, "today": 1, "week": 1, "done_today": 1}
    html = response.content.decode()
    assert html.index("Overdue") < html.index("Today") < html.index("This week")
    assert "Paid" not in html


@time_machine.travel(NOW, tick=False)
def test_done_tab_lists_latest_first_with_outcome(client, exec_, branch):
    old = make_follow_up(
        exec_, branch, NOW, status="DONE", completed_at=NOW - dt.timedelta(days=2), outcome="Old"
    )
    new = make_follow_up(
        exec_, branch, NOW, status="DONE", completed_at=NOW - dt.timedelta(hours=1), outcome="New"
    )
    client.force_login(exec_)
    response = client.get("/follow-ups/?status=DONE")
    assert list(response.context["page_obj"]) == [new, old]
    assert "New" in response.content.decode()


def test_page_has_no_primary_button_and_404_without_permission(client, exec_, make_user):
    client.force_login(exec_)
    assert client.get("/follow-ups/").content.decode().count("btn-primary") <= 1
    client.force_login(make_user(perms=[]))
    assert client.get("/follow-ups/").status_code == 404
