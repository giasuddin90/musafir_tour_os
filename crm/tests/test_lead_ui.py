"""Lead list panel, score buttons and stage pills (prototype CRM-01 layout)."""

import pytest

from core.constants import DataLevel, Module
from core.templatetags.core_tags import channel_icon, initials, short_age
from crm.models import Lead
from crm.views import stage_steps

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
    assert "Lead score (set manually)" in html
    assert f'action="/leads/{first.pk}/score/set/"' in html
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
    # No customer yet, so no Create invoice and no empty footer under the panel.
    assert "crm-split__actions" not in html
