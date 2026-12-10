"""Lead list panel, score buttons and stage pills (prototype CRM-01 layout)."""

import pytest

from core.constants import DataLevel, Module
from core.templatetags.core_tags import channel_icon, initials, short_age
from crm.models import Lead, LeadStageChange, LossReason
from crm.views import stage_steps
from customers.tests.factories import CustomerFactory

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


def test_list_shows_selected_lead_panel_with_score_tabs(client, exec_, branch):
    first = make_lead(exec_, branch, score="HOT")
    second = make_lead(exec_, branch, contact_name="Karim", service="TOUR", score="COLD")
    client.force_login(exec_)
    html = client.get(f"/leads/?lead={first.pk}").content.decode()
    assert ">Lead score</span>" in html and "set manually" not in html
    # The panel only shows the score; it is changed on the lead page.
    assert "/score/set/" not in html
    assert '<span class="kanban__dot kanban__dot--hot" aria-hidden="true"></span>Hot' in html
    assert 'Hot <span class="mf-seg__count">1</span>' in html
    assert second.display_name in html
    # A bad or unknown ?lead= falls back to the first row instead of failing.
    assert client.get("/leads/?lead=not-a-uuid").status_code == 200


def test_score_buttons_set_score_and_ignore_outside_next(client, exec_, branch):
    lead = make_lead(exec_, branch)
    client.force_login(exec_)
    response = client.post(
        f"/leads/{lead.pk}/score/set/", {"score": "WARM", "next": "/leads/?lead=1"}
    )
    assert response.status_code == 302 and response["Location"] == "/leads/?lead=1"
    lead.refresh_from_db()
    assert lead.score == "WARM"
    response = client.post(
        f"/leads/{lead.pk}/score/set/", {"score": "HOT", "next": "https://evil.example/"}
    )
    assert response["Location"] == f"/leads/{lead.pk}/"


def test_stage_steps_mark_progress_and_lost(exec_, branch):
    lead = make_lead(exec_, branch, stage="QUALIFIED")
    states = {s["value"]: s["state"] for s in stage_steps(lead)}
    assert states["NEW"] == "done" and states["QUALIFIED"] == "current"
    assert states["WON"] == "todo" and "LOST" not in states
    lead.stage = "LOST"
    steps = stage_steps(lead)
    assert steps[-1] == {"value": "LOST", "label": "Lost", "state": "current"}


def test_template_helpers():
    assert initials("Nasima Akter") == "NA"
    assert initials("+880 1755-319087") == "#"
    assert channel_icon("WHATSAPP") == "whatsapp" and channel_icon("???") == "chat-dots"
    assert short_age(None) == ""


def test_list_rows_are_compact_and_panel_swaps_in_place(client, exec_, branch):
    lead = make_lead(exec_, branch, score="WARM", destination="Sri Lanka")
    client.force_login(exec_)
    html = client.get(f"/leads/?lead={lead.pk}").content.decode()
    # The lead-split module swaps the panel in place, so the list keeps its scroll position.
    assert 'data-module="lead-split"' in html
    assert f'data-lead="{lead.pk}"' in html
    assert f'data-lead-panel="{lead.pk}"' in html
    # Rows show name, score, service and age only; stage and source live in the panel.
    assert "lead-row__side" not in html
    assert "Visa · Sri Lanka" in html
    # Open lead sits in the panel header as a tinted button, not at the bottom of the panel.
    head = html.split('class="lead-panel__head"', 1)[1].split("</header>", 1)[0]
    assert f'class="btn btn-soft-primary lead-panel__open" href="/leads/{lead.pk}/"' in head
    # No customer yet, so no Create invoice.
    assert "Create invoice" not in html


def test_create_invoice_sits_in_the_panel_header(client, make_user, branch):
    user = make_user(
        perms=[*PERMS, "sales.add_invoice"],
        levels={Module.CRM: DataLevel.OWN, Module.SALES: DataLevel.OWN},
    )
    lead = make_lead(user, branch, customer=CustomerFactory())
    client.force_login(user)
    html = client.get(f"/leads/?lead={lead.pk}").content.decode()
    head = html.split('class="lead-panel__head"', 1)[1].split("</header>", 1)[0]
    assert f'href="/invoices/new/?lead={lead.pk}"' in head
    # Create invoice comes before Open lead, and there is no footer under the panel anymore.
    assert head.index("Create invoice") < head.index("Open lead")
    assert "mf-pane__foot crm-split__actions" not in html


def panel_html(client, lead):
    """The selected lead's side panel from the lead list."""
    html = client.get(f"/leads/?lead={lead.pk}").content.decode()
    return html.split('class="lead-panel"', 1)[1].split("</aside>", 1)[0]


def test_panel_is_read_only_with_the_current_stage(client, exec_, branch):
    lead = make_lead(exec_, branch, stage="QUALIFIED", destination="Sri Lanka")
    client.force_login(exec_)
    panel = panel_html(client, lead)
    # Only the current stage, as a light chip with the board's stage dot, not every stage.
    assert "lead-pipeline" not in panel and "mf-steps__item" not in panel
    assert (
        '<span class="kanban__dot kanban__dot--qualified" aria-hidden="true"></span>Qualified'
        in panel
    )
    assert "Step " not in panel
    assert "Requirement collected" not in panel
    # Nothing is edited here: no forms, and an unscored lead says so in a grey badge.
    assert "<form" not in panel and "lead-score-seg" not in panel
    assert '<span class="kanban__dot" aria-hidden="true"></span>Not scored' in panel
    # The facts name the destination.
    assert "<dt>Destination</dt><dd>Sri Lanka</dd>" in panel
    assert "Requirement</dt>" not in panel


def test_panel_groups_status_then_facts_beside_activity(client, exec_, branch):
    lead = make_lead(exec_, branch, score="HOT")
    client.force_login(exec_)
    panel = panel_html(client, lead)
    # Stage and score form one group above the details.
    status = panel.split('class="mf-section lead-panel__status"', 1)[1].split("</section>", 1)[0]
    assert ">Stage</span>" in status and ">Lead score</span>" in status
    # The details sit in one column and the activity in the other, inside one section.
    body = panel.split('class="mf-section lead-panel__body"', 1)[1]
    facts, activity = body.split('class="lead-panel__activity"', 1)
    assert "<dt>Service line</dt>" in facts and "Activity</" not in facts
    assert ">Activity</h3>" in activity and "<dt>" not in activity
    # Each entry's time sits right under its text, not across the panel.
    assert 'class="lead-activity__time"' in activity or "Nothing yet." in activity


def test_panel_keeps_three_activities_and_links_to_the_rest(client, exec_, branch):
    lead = make_lead(exec_, branch)
    client.force_login(exec_)
    for _ in range(3):
        LeadStageChange.objects.create(lead=lead, from_stage="NEW", to_stage="CONTACTED")
    panel = panel_html(client, lead)
    assert panel.count('class="mf-dots__item"') == 3
    assert "View all activity" not in panel
    LeadStageChange.objects.create(lead=lead, from_stage="CONTACTED", to_stage="QUALIFIED")
    # An owner-only change is not activity, so it must not hide that more exist.
    LeadStageChange.objects.create(lead=lead, from_stage="QUALIFIED", to_stage="QUALIFIED")
    panel = panel_html(client, lead)
    # The card stays the same size however long the history gets.
    assert panel.count('class="mf-dots__item"') == 3 and "Moved to Qualified" in panel
    assert f'href="/leads/{lead.pk}/#activity">View all activity</a>' in panel


def test_lead_page_has_the_activity_anchor(client, exec_, branch):
    lead = make_lead(exec_, branch)
    client.force_login(exec_)
    html = client.get(f"/leads/{lead.pk}/").content.decode()
    assert 'id="activity"' in html


def test_panel_shows_a_lost_lead(client, exec_, branch):
    reason = LossReason.objects.create(name="Price")
    lead = make_lead(exec_, branch, stage="LOST", loss_reason=reason)
    client.force_login(exec_)
    panel = panel_html(client, lead)
    assert "kanban__dot--lost" in panel and "Lost</span>" in panel
