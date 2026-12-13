"""Manual lead activity: staff log a call, meeting or note on a lead (prototype lead log)."""

import datetime as dt

import pytest
from django.utils import timezone

from core.constants import DataLevel, Module
from core.exceptions import DomainError
from crm import services
from crm.models import Lead, LeadStageChange
from customers.tests.factories import CustomerFactory
from messaging.models import Interaction

pytestmark = pytest.mark.django_db
PERMS = ["crm.view_lead", "crm.change_lead", "messaging.add_interaction"]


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


def activity_card(html):
    """The Activity card of the lead page."""
    return html.split('id="activity"', 1)[1].split("</section>", 1)[0]


def notes_card(html):
    """The Notes card of the lead page."""
    return html.split('id="notes"', 1)[1].split("</section>", 1)[0]


# --------------------------------------------------------------------------- service


def test_log_activity_records_a_call_on_the_lead_and_its_customer(exec_, branch):
    customer = CustomerFactory()
    lead = make_lead(exec_, branch, customer=customer)
    entry = services.log_activity(lead, "CALL", "  Talked with the lead.  ", exec_)
    assert entry.lead == lead and entry.customer == customer
    assert entry.channel == "CALL" and entry.direction == "OUTBOUND"
    assert entry.author == exec_ and entry.body == "Talked with the lead."
    assert entry.conversation is None


def test_call_and_meeting_count_as_first_response_but_a_note_does_not(exec_, branch):
    lead = make_lead(exec_, branch)
    services.log_activity(lead, "NOTE", "Lead is taking time to decide.", exec_)
    lead.refresh_from_db()
    assert lead.first_response_at is None
    services.log_activity(lead, "MEETING", "Met the lead at the office.", exec_)
    lead.refresh_from_db()
    assert lead.first_response_at is not None
    assert Interaction.objects.get(channel="MEETING").direction == "INTERNAL"


def test_log_activity_works_for_a_lead_without_a_customer(exec_, branch):
    lead = make_lead(exec_, branch)
    entry = services.log_activity(lead, "NOTE", "Asked for hotel options.", exec_)
    assert entry.customer is None and entry.lead == lead


@pytest.mark.parametrize(
    "kind,text,code", [("NOTE", "   ", "EMPTY_NOTE"), ("WHATSAPP", "Hi", "INVALID_ACTIVITY")]
)
def test_log_activity_refuses_empty_text_and_other_kinds(exec_, branch, kind, text, code):
    lead = make_lead(exec_, branch)
    with pytest.raises(DomainError) as err:
        services.log_activity(lead, kind, text, exec_)
    assert err.value.code == code
    assert not Interaction.objects.exists()


# --------------------------------------------------------------------------- view


def test_staff_add_a_note_from_the_lead_page(client, exec_, branch):
    lead = make_lead(exec_, branch)
    client.force_login(exec_)
    response = client.post(
        f"/leads/{lead.pk}/notes/", {"kind": "NOTE", "text": "Lead is taking time to decide."}
    )
    assert response.status_code == 302
    assert response["Location"] == f"/leads/{lead.pk}/#notes"
    entry = Interaction.objects.get()
    assert entry.lead == lead and entry.channel == "NOTE" and entry.author == exec_


def test_empty_note_is_refused_with_a_message(client, exec_, branch):
    lead = make_lead(exec_, branch)
    client.force_login(exec_)
    response = client.post(f"/leads/{lead.pk}/notes/", {"kind": "NOTE", "text": " "}, follow=True)
    assert "Write what happened, then save." in response.content.decode()
    assert not Interaction.objects.exists()


def test_adding_activity_needs_the_interaction_permission(client, make_user, branch):
    user = make_user(perms=["crm.view_lead"], levels={Module.CRM: DataLevel.OWN})
    lead = make_lead(user, branch)
    client.force_login(user)
    response = client.post(f"/leads/{lead.pk}/notes/", {"kind": "NOTE", "text": "Hi"})
    assert response.status_code == 404
    # The lead page shows no composer, and no button to open one, to a user who cannot save.
    html = client.get(f"/leads/{lead.pk}/").content.decode()
    assert f'action="/leads/{lead.pk}/notes/"' not in html
    assert "Add note" not in html


def test_cannot_add_activity_to_a_lead_outside_scope(client, exec_, make_user, branch):
    other = make_user(perms=PERMS, levels={Module.CRM: DataLevel.OWN})
    lead = make_lead(other, branch)
    client.force_login(exec_)
    response = client.post(f"/leads/{lead.pk}/notes/", {"kind": "NOTE", "text": "Hi"})
    assert response.status_code == 404
    assert not Interaction.objects.exists()


# --------------------------------------------------------------------------- lead page


def test_lead_page_keeps_notes_apart_from_activity(client, exec_, branch):
    lead = make_lead(exec_, branch)
    change = LeadStageChange.objects.create(lead=lead, from_stage="NEW", to_stage="CONTACTED")
    LeadStageChange.objects.filter(pk=change.pk).update(
        created_at=timezone.now() - dt.timedelta(hours=2)
    )
    services.log_activity(lead, "NOTE", "Lead is taking time to decide.", exec_)
    services.log_activity(lead, "MEETING", "Met the lead, shared two hotel options.", exec_)
    client.force_login(exec_)
    html = client.get(f"/leads/{lead.pk}/").content.decode()
    notes = notes_card(html)
    assert ">Important notes</h2>" in notes
    assert f'action="/leads/{lead.pk}/notes/"' in notes
    # Newest first, with the type and who wrote it.
    assert notes.index("Met the lead") < notes.index("Lead is taking time")
    assert "bi-calendar-event" in notes and str(exec_) in notes
    assert "Moved from" not in notes
    # Activity holds only what the system recorded: no composer, no hand-written entries.
    activity = activity_card(html)
    assert "Moved from" in activity
    assert "Met the lead" not in activity and "Lead is taking time" not in activity
    assert "<form" not in activity
    # Logged entries are not chat messages, so the conversation thread leaves them out.
    conversation = html.split('id="tl-title"', 1)[1].split("</section>", 1)[0]
    assert "Met the lead" not in conversation


def test_note_composer_opens_from_the_add_note_button(client, exec_, branch):
    lead = make_lead(exec_, branch)
    client.force_login(exec_)
    notes = notes_card(client.get(f"/leads/{lead.pk}/").content.decode())
    # Closed by default: the header's Add note button opens the composer as a dropdown, like
    # Schedule on Follow-ups. A <details> menu, so it also works without JavaScript.
    head = notes.split("</header>", 1)[0]
    assert '<details class="mf-menu lead-card-add" data-module="menu">' in head
    assert '<summary class="btn btn-soft-primary btn-sm">' in head
    assert "Add note</summary>" in head
    assert f'action="/leads/{lead.pk}/notes/"' in head and ">Save note</button>" in head
    # Only the list sits in the card body.
    assert "<form" not in notes.split("</header>", 1)[1]


def test_notes_card_has_an_empty_state(client, exec_, branch):
    lead = make_lead(exec_, branch)
    client.force_login(exec_)
    notes = notes_card(client.get(f"/leads/{lead.pk}/").content.decode())
    assert "No notes yet." in notes


def test_panel_lists_notes_with_the_rest_of_the_activity(client, exec_, branch):
    lead = make_lead(exec_, branch)
    LeadStageChange.objects.create(lead=lead, from_stage="NEW", to_stage="CONTACTED")
    services.log_activity(lead, "CALL", "Talked with the lead.", exec_)
    client.force_login(exec_)
    html = client.get(f"/leads/?lead={lead.pk}").content.decode()
    panel = html.split('class="lead-panel"', 1)[1].split("</aside>", 1)[0]
    activity = panel.split('class="lead-panel__activity"', 1)[1]
    assert "Talked with the lead." in activity and "Call" in activity
    assert "Moved to Contacted" in activity
    # The panel is a quick look: one list of the newest entries, not split like the lead page.
    assert "lead-panel__notes" not in panel


# --------------------------------------------------------------------------- lead page layout


def page_columns(html):
    """The lead page's main (left) and side (right) columns."""
    main, side = html.split('class="mf-split__side lead-side"', 1)
    return main.split('class="mf-split__main lead-main"', 1)[1], side


def test_lead_page_puts_activity_on_the_right_under_sales(client, make_user, branch):
    user = make_user(
        perms=[*PERMS, "sales.view_invoice"],
        levels={Module.CRM: DataLevel.OWN, Module.SALES: DataLevel.OWN},
    )
    lead = make_lead(user, branch, customer=CustomerFactory())
    client.force_login(user)
    main, side = page_columns(client.get(f"/leads/{lead.pk}/").content.decode())
    # Left: follow-ups, then notes, then the conversation.
    assert (
        main.index('id="fu-title"') < main.index('id="notes-title"') < main.index('id="tl-title"')
    )
    assert 'id="activity"' not in main
    # Right: the activity sits under the sales card.
    assert 'id="lead-sales-title"' in side
    assert side.index('id="lead-sales-title"') < side.index('id="activity"')


def test_activity_card_starts_collapsed_behind_view_more(client, exec_, branch):
    lead = make_lead(exec_, branch)
    client.force_login(exec_)
    card = activity_card(client.get(f"/leads/{lead.pk}/").content.decode())
    # JavaScript clamps the list and shows the button only when the list is taller than the
    # clamp; without it the whole list shows and the button stays hidden.
    assert 'data-module="show-more"' in card
    assert 'id="activity-list"' in card
    assert '<div class="mf-clamp__foot" hidden>' in card
    assert 'aria-controls="activity-list" aria-expanded="false"' in card
    assert ">View more</span>" in card
