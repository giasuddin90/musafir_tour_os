"""Changing a pending follow-up: new time, channel, note or assignee."""

import datetime as dt

import pytest
from django.urls import reverse
from django.utils import timezone

from core.constants import DataLevel, Module
from core.exceptions import DomainError
from crm import services
from crm.forms import FollowUpForm
from crm.models import Lead

pytestmark = pytest.mark.django_db
PERMS = ["crm.view_lead", "crm.view_followup", "crm.add_followup", "crm.change_followup"]


@pytest.fixture
def exec_(make_user):
    return make_user(perms=PERMS, levels={Module.CRM: DataLevel.OWN}, name="Sadia Rahman")


@pytest.fixture
def lead(exec_, branch):
    return Lead.objects.create(
        contact_name="Rahim", source_id="PHONE", service="VISA", owner=exec_, branch=branch
    )


def at(days, time=dt.time(11, 0)):
    return timezone.make_aware(
        dt.datetime.combine(timezone.localdate() + dt.timedelta(days=days), time)
    )


@pytest.fixture
def follow_up(lead, exec_):
    return services.create_follow_up({"lead": lead, "due_at": at(2), "note": "Price"}, exec_)


def edit_url(follow_up, next_url=""):
    url = reverse("crm:followup-edit", args=[follow_up.pk])
    return f"{url}?next={next_url}" if next_url else url


def post_data(days=5, time="16:30", **extra):
    day = timezone.localdate() + dt.timedelta(days=days)
    return {"due_date": day.isoformat(), "due_time": time, "channel": "WHATSAPP", **extra}


# --------------------------------------------------------------------------- service


def test_reschedule_changes_time_channel_and_note(follow_up, exec_):
    follow_up.reminded_at = timezone.now()
    follow_up.save()
    services.reschedule_follow_up(
        follow_up, {"due_at": at(4), "channel": "WHATSAPP", "note": "Send visa list"}, exec_
    )
    follow_up.refresh_from_db()
    assert follow_up.due_at == at(4) and follow_up.channel == "WHATSAPP"
    assert follow_up.note == "Send visa list" and follow_up.status == "PENDING"
    # A new time means a new reminder.
    assert follow_up.reminded_at is None


def test_reschedule_keeps_the_reminder_when_the_time_is_unchanged(follow_up, exec_):
    sent = timezone.now()
    follow_up.reminded_at = sent
    follow_up.save()
    services.reschedule_follow_up(follow_up, {"due_at": follow_up.due_at, "note": "x"}, exec_)
    follow_up.refresh_from_db()
    assert follow_up.reminded_at == sent


def test_reschedule_keeps_the_assignee_when_none_is_chosen(follow_up, exec_, make_user):
    other = make_user(perms=PERMS)
    services.reschedule_follow_up(follow_up, {"due_at": at(3), "assigned_to": other}, exec_)
    follow_up.refresh_from_db()
    assert follow_up.assigned_to == other
    services.reschedule_follow_up(follow_up, {"due_at": at(3), "assigned_to": None}, exec_)
    follow_up.refresh_from_db()
    assert follow_up.assigned_to == other


def test_a_closed_follow_up_cannot_be_changed(follow_up, exec_):
    services.complete_follow_up(follow_up, "", exec_)
    with pytest.raises(DomainError) as err:
        services.reschedule_follow_up(follow_up, {"due_at": at(3)}, exec_)
    assert err.value.code == "FOLLOW_UP_CLOSED"


# --------------------------------------------------------------------------- form


def test_form_for_a_follow_up_starts_at_its_own_time(follow_up):
    form = FollowUpForm(instance=follow_up)
    assert form["due_date"].value() == timezone.localdate() + dt.timedelta(days=2)
    assert form["due_time"].value() == "11:00"


def test_form_keeps_a_time_that_is_not_on_the_half_hour(lead, exec_):
    odd = services.create_follow_up({"lead": lead, "due_at": at(2, dt.time(10, 15))}, exec_)
    form = FollowUpForm(instance=odd)
    values = [value for value, _label in form.fields["due_time"].widget.choices]
    assert form["due_time"].value() == "10:15" and "10:15" in values
    assert values == sorted(values)


# --------------------------------------------------------------------------- views


def test_edit_page_shows_the_follow_up(client, exec_, follow_up):
    client.force_login(exec_)
    response = client.get(edit_url(follow_up))
    assert response.status_code == 200
    assert "crm/followup_form.html" in [t.name for t in response.templates]
    html = response.content.decode()
    assert "Change follow-up" in html and "Save changes" in html and "Rahim" in html


def test_edit_saves_and_goes_back_to_next(client, exec_, follow_up, lead):
    client.force_login(exec_)
    back = reverse("crm:lead-detail", args=[lead.pk])
    response = client.post(edit_url(follow_up), post_data(next=back))
    assert response.status_code == 302 and response["Location"] == back
    follow_up.refresh_from_db()
    assert timezone.localtime(follow_up.due_at).time() == dt.time(16, 30)
    assert follow_up.channel == "WHATSAPP"


def test_edit_without_next_goes_to_the_lead(client, exec_, follow_up, lead):
    client.force_login(exec_)
    response = client.post(edit_url(follow_up), post_data())
    assert response["Location"] == reverse("crm:lead-detail", args=[lead.pk])


def test_edit_refuses_a_past_time(client, exec_, follow_up):
    client.force_login(exec_)
    response = client.post(edit_url(follow_up), post_data(days=-1))
    assert response.status_code == 200
    assert "Choose a time later than now." in response.content.decode()


def test_closed_follow_up_goes_back_with_a_message(client, exec_, follow_up, lead):
    services.cancel_follow_up(follow_up, "", exec_)
    client.force_login(exec_)
    response = client.get(edit_url(follow_up), follow=True)
    assert "This follow-up is already closed." in response.content.decode()
    follow_up.refresh_from_db()
    assert follow_up.status == "CANCELLED"


def test_edit_needs_change_permission(client, make_user, follow_up):
    viewer = make_user(perms=["crm.view_lead", "crm.view_followup"])
    client.force_login(viewer)
    assert client.get(edit_url(follow_up)).status_code == 404


def test_edit_is_scoped_to_the_data_level(client, make_user, follow_up):
    other = make_user(perms=PERMS, levels={Module.CRM: DataLevel.OWN})
    client.force_login(other)
    assert client.get(edit_url(follow_up)).status_code == 404
    assert client.post(edit_url(follow_up), post_data()).status_code == 404


def test_pending_row_on_the_lead_page_links_to_edit(client, exec_, follow_up, lead):
    client.force_login(exec_)
    html = client.get(reverse("crm:lead-detail", args=[lead.pk])).content.decode()
    assert reverse("crm:followup-edit", args=[follow_up.pk]) in html


def test_closed_row_has_no_edit_link(client, exec_, follow_up, lead):
    services.complete_follow_up(follow_up, "", exec_)
    client.force_login(exec_)
    html = client.get(reverse("crm:lead-detail", args=[lead.pk])).content.decode()
    assert reverse("crm:followup-edit", args=[follow_up.pk]) not in html
