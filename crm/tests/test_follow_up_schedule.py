"""Scheduling a follow-up from the lead page, closing it, and how both show in the activity."""

import datetime as dt

import pytest
from django.utils import timezone

from core.constants import DataLevel, Module
from core.exceptions import DomainError
from crm import services
from crm.forms import FollowUpForm
from crm.models import FollowUp, Lead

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
    return make_user(perms=PERMS, levels={Module.CRM: DataLevel.OWN}, name="Sadia Rahman")


@pytest.fixture
def lead(exec_, branch):
    return Lead.objects.create(
        contact_name="Rahim", source_id="PHONE", service="VISA", owner=exec_, branch=branch
    )


def in_days(days):
    return timezone.localdate() + dt.timedelta(days=days)


def schedule(lead, user, days=2, time=dt.time(11, 0), **extra):
    due_at = timezone.make_aware(dt.datetime.combine(in_days(days), time))
    return services.create_follow_up(
        {"lead": lead, "due_at": due_at, "channel": "CALL", **extra}, user
    )


def activity_card(html):
    """The Activity card of the lead page."""
    return html.split('id="activity"', 1)[1].split("</section>", 1)[0]


def schedule_menu(html):
    """The Schedule popover of the lead page's Follow-ups card."""
    return html.split('class="mf-menu lead-card-add"', 1)[1].split("</details>", 1)[0]


# --------------------------------------------------------------------------- form


def test_form_joins_date_and_time_in_dhaka():
    day = in_days(3)
    form = FollowUpForm({"due_date": day.isoformat(), "due_time": "15:30", "channel": "CALL"})
    assert form.is_valid(), form.errors
    due_at = form.cleaned_data["due_at"]
    assert timezone.localtime(due_at).replace(tzinfo=None) == dt.datetime.combine(
        day, dt.time(15, 30)
    )
    assert timezone.localtime(due_at).tzinfo.key == "Asia/Dhaka"


def test_form_refuses_a_time_that_has_passed():
    form = FollowUpForm(
        {"due_date": in_days(-1).isoformat(), "due_time": "11:00", "channel": "CALL"}
    )
    assert not form.is_valid()
    assert form.errors["due_time"] == ["Choose a time later than now."]


def test_form_starts_tomorrow_at_eleven_and_offers_quick_dates():
    form = FollowUpForm()
    assert form["due_date"].value() == in_days(1)
    assert form["due_time"].value() == "11:00"
    assert form.fields["due_date"].widget.attrs["min"] == timezone.localdate().isoformat()
    assert [day for _label, day in form.quick_dates] == [
        in_days(0),
        in_days(1),
        in_days(3),
        in_days(7),
    ]


def test_time_choices_are_half_hours_from_seven_to_eleven_at_night():
    values = [value for value, _label in FollowUpForm().fields["due_time"].widget.choices]
    assert values[0] == "07:00" and values[1] == "07:30" and values[-1] == "23:00"
    assert len(values) == 33


# --------------------------------------------------------------------------- services


def test_create_records_who_scheduled_it(exec_, lead):
    follow_up = schedule(lead, exec_)
    assert follow_up.created_by == exec_ and follow_up.completed_by is None


def test_done_records_who_closed_it_and_when(exec_, lead, make_user):
    follow_up = schedule(lead, exec_)
    colleague = make_user(perms=PERMS, levels={Module.CRM: DataLevel.OWN})
    services.complete_follow_up(follow_up, "Will pay on Sunday.", colleague)
    follow_up.refresh_from_db()
    assert follow_up.status == "DONE" and follow_up.outcome == "Will pay on Sunday."
    assert follow_up.completed_by == colleague and follow_up.completed_at is not None


def test_cancel_closes_it_with_the_reason(exec_, lead):
    follow_up = schedule(lead, exec_)
    services.cancel_follow_up(follow_up, "Booked with another agency.", exec_)
    follow_up.refresh_from_db()
    assert follow_up.status == "CANCELLED" and follow_up.outcome == "Booked with another agency."
    assert follow_up.completed_by == exec_ and follow_up.completed_at is not None


@pytest.mark.parametrize("close", [services.complete_follow_up, services.cancel_follow_up])
def test_a_closed_follow_up_cannot_be_closed_again(exec_, lead, close):
    follow_up = schedule(lead, exec_)
    services.complete_follow_up(follow_up, "", exec_)
    with pytest.raises(DomainError) as err:
        close(follow_up, "again", exec_)
    assert err.value.code == "FOLLOW_UP_CLOSED"


# --------------------------------------------------------------------------- views


def test_schedule_from_the_lead_page(client, exec_, lead):
    client.force_login(exec_)
    day = in_days(2)
    response = client.post(
        "/follow-ups/new/",
        {
            "lead": lead.pk,
            "assigned_to": exec_.pk,
            "due_date": day.isoformat(),
            "due_time": "16:00",
            "channel": "WHATSAPP",
            "note": "Send the Umrah price for 2",
        },
    )
    assert response.status_code == 302 and response.url == f"/leads/{lead.pk}/"
    follow_up = lead.follow_ups.get()
    assert timezone.localtime(follow_up.due_at).date() == day
    assert follow_up.channel == "WHATSAPP" and follow_up.created_by == exec_


def test_schedule_in_the_past_shows_the_form_again(client, exec_, lead):
    client.force_login(exec_)
    response = client.post(
        "/follow-ups/new/",
        {"lead": lead.pk, "due_date": in_days(-1).isoformat(), "due_time": "10:00"},
    )
    assert response.status_code == 200
    assert "Choose a time later than now." in response.content.decode()
    assert not lead.follow_ups.exists()


def test_cancel_view(client, exec_, lead):
    follow_up = schedule(lead, exec_)
    client.force_login(exec_)
    response = client.post(
        f"/follow-ups/{follow_up.pk}/cancel/",
        {"outcome": "Not travelling now.", "next": f"/leads/{lead.pk}/"},
    )
    assert response.status_code == 302 and response.url == f"/leads/{lead.pk}/"
    follow_up.refresh_from_db()
    assert follow_up.status == "CANCELLED" and follow_up.outcome == "Not travelling now."


def test_closing_twice_says_so(client, exec_, lead):
    follow_up = schedule(lead, exec_)
    client.force_login(exec_)
    client.post(f"/follow-ups/{follow_up.pk}/done/", {"outcome": "Spoke"})
    response = client.post(f"/follow-ups/{follow_up.pk}/cancel/", follow=True)
    assert "This follow-up is already closed." in response.content.decode()
    follow_up.refresh_from_db()
    assert follow_up.status == "DONE"


def test_cancel_needs_permission_and_scope(client, exec_, lead, make_user):
    follow_up = schedule(lead, exec_)
    viewer = make_user(perms=["crm.view_lead"], levels={Module.CRM: DataLevel.COMPANY})
    client.force_login(viewer)
    assert client.post(f"/follow-ups/{follow_up.pk}/cancel/").status_code == 404
    stranger = make_user(perms=PERMS, levels={Module.CRM: DataLevel.OWN})
    client.force_login(stranger)
    assert client.post(f"/follow-ups/{follow_up.pk}/cancel/").status_code == 404
    follow_up.refresh_from_db()
    assert follow_up.status == "PENDING"


def test_schedule_popover_uses_a_date_and_a_time_list(client, exec_, lead):
    client.force_login(exec_)
    menu = schedule_menu(client.get(f"/leads/{lead.pk}/").content.decode())
    assert 'type="datetime-local"' not in menu
    assert 'type="date" name="due_date"' in menu and '<select name="due_time"' in menu
    assert 'data-module="followup-when"' in menu
    assert menu.count('class="mf-seg__item followup-when__day"') == 4
    assert 'type="radio" name="channel"' in menu
    assert "btn-soft-primary" in menu and "btn-primary" not in menu


def test_done_popover_can_also_cancel(client, exec_, lead):
    follow_up = schedule(lead, exec_)
    client.force_login(exec_)
    html = client.get(f"/leads/{lead.pk}/").content.decode()
    assert f'formaction="/follow-ups/{follow_up.pk}/cancel/"' in html


# --------------------------------------------------------------------------- activity log


def test_activity_shows_who_scheduled_a_follow_up(client, exec_, lead):
    schedule(lead, exec_, days=2, time=dt.time(16, 30), note="Send the visa checklist")
    client.force_login(exec_)
    card = activity_card(client.get(f"/leads/{lead.pk}/").content.decode())
    when = (in_days(2)).strftime("%a %-d %b") + ", 16:30"
    assert "Scheduled a follow-up" in card and when in card
    assert "Send the visa checklist" in card and "Sadia Rahman" in card


def test_activity_shows_done_and_cancelled_follow_ups(client, exec_, lead):
    done = schedule(lead, exec_)
    services.complete_follow_up(done, "Will pay on Sunday.", exec_)
    cancelled = schedule(lead, exec_, days=4)
    services.cancel_follow_up(cancelled, "Changed plans.", exec_)
    client.force_login(exec_)
    card = activity_card(client.get(f"/leads/{lead.pk}/").content.decode())
    assert "Follow-up done" in card and "Will pay on Sunday." in card
    assert "Follow-up cancelled" in card and "Changed plans." in card
    # Each follow-up shows once when scheduled and once when closed.
    assert card.count("Scheduled a follow-up") == 2


def test_activity_puts_the_newest_follow_up_event_first(client, exec_, lead):
    follow_up = schedule(lead, exec_)
    FollowUp.objects.filter(pk=follow_up.pk).update(
        created_at=timezone.now() - dt.timedelta(days=1)
    )
    follow_up.refresh_from_db()
    services.complete_follow_up(follow_up, "Spoke", exec_)
    client.force_login(exec_)
    card = activity_card(client.get(f"/leads/{lead.pk}/").content.decode())
    assert card.index("Follow-up done") < card.index("Scheduled a follow-up")


def test_lead_list_panel_shows_follow_up_events(client, exec_, lead):
    follow_up = schedule(lead, exec_, days=2, time=dt.time(16, 30))
    services.complete_follow_up(follow_up, "", exec_)
    client.force_login(exec_)
    html = client.get(f"/leads/?lead={lead.pk}").content.decode()
    assert "Follow-up scheduled for " + in_days(2).strftime("%-d %b") + ", 16:30" in html
    assert "Follow-up done" in html
