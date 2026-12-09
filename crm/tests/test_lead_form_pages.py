"""Lead create, lead edit and follow-up form pages: sections, one primary action, a way back."""

import pytest

from core.constants import DataLevel, Module
from crm.models import Lead

pytestmark = pytest.mark.django_db
PERMS = ["crm.view_lead", "crm.add_lead", "crm.change_lead", "crm.add_followup"]


@pytest.fixture
def exec_(make_user):
    return make_user(perms=PERMS, levels={Module.CRM: DataLevel.OWN})


@pytest.fixture
def lead(exec_, branch):
    return Lead.objects.create(
        contact_name="Rahim", source_id="PHONE", service="VISA", owner=exec_, branch=branch
    )


def test_new_lead_form_is_sectioned(client, exec_):
    client.force_login(exec_)
    html = client.get("/leads/new/").content.decode()
    assert html.count("btn-primary") == 1
    assert 'id="lead-contact-h"' in html and 'id="lead-enquiry-h"' in html
    assert 'class="crm-form__more"' in html
    assert 'href="/leads/"' in html


def test_new_lead_form_keeps_values_on_error(client, exec_):
    client.force_login(exec_)
    html = client.post("/leads/new/", {"contact_name": "Karim", "service": "VISA"}).content.decode()
    assert 'value="Karim"' in html
    assert "mf-field--error" in html and "Check the highlighted fields" in html


def test_edit_lead_form(client, exec_, lead):
    client.force_login(exec_)
    html = client.get(f"/leads/{lead.pk}/edit/").content.decode()
    assert html.count("btn-primary") == 1
    assert 'id="lead-enquiry-h"' in html
    assert f'href="/leads/{lead.pk}/"' in html


def test_follow_up_form_names_the_lead_and_links_back(client, exec_, lead):
    client.force_login(exec_)
    html = client.get(f"/follow-ups/new/?lead={lead.pk}").content.decode()
    assert html.count("btn-primary") == 1
    assert "Rahim" in html
    assert f'href="/leads/{lead.pk}/"' in html


def test_form_pages_404_without_permission(client, make_user, lead):
    client.force_login(make_user(perms=["crm.view_lead"]))
    assert client.get("/leads/new/").status_code == 404
    assert client.get(f"/leads/{lead.pk}/edit/").status_code == 404
    assert client.get(f"/follow-ups/new/?lead={lead.pk}").status_code == 404
