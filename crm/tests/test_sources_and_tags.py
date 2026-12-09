"""Configurable lists (Feature Scope 007): lead sources and campaign tags are tables staff edit."""

import pytest
from django.db import IntegrityError, transaction

from core.constants import DataLevel, Module
from core.templatetags.core_tags import channel_icon
from crm.constants import SourceKind
from crm.forms import LeadEditForm, ManualLeadForm
from crm.models import CampaignTag, Lead, LeadSource
from crm.services import create_manual_lead

pytestmark = pytest.mark.django_db


def test_the_migration_creates_the_standard_sources():
    sources = {s.code: s for s in LeadSource.objects.all()}
    assert {"WHATSAPP", "MESSENGER", "PHONE", "WALK_IN", "REFERRAL", "OTHER"} <= set(sources)
    assert sources["WHATSAPP"].kind == SourceKind.WHATSAPP
    assert sources["MESSENGER"].kind == SourceKind.MESSENGER
    assert sources["PHONE"].kind == SourceKind.MANUAL
    assert str(sources["WALK_IN"]) == "Walk-in"


def test_only_the_system_rows_may_be_automatic():
    with pytest.raises(IntegrityError), transaction.atomic():
        LeadSource.objects.create(code="FB_AD", name="Facebook ad", kind=SourceKind.WHATSAPP)
    with pytest.raises(IntegrityError), transaction.atomic():
        LeadSource.objects.create(code="bad code", name="Bad", kind=SourceKind.MANUAL)


def test_owner_rule_still_works_for_a_renamed_whatsapp_source(branch):
    whatsapp = LeadSource.objects.get(code="WHATSAPP")
    whatsapp.name = "WhatsApp Business"
    whatsapp.save()
    Lead.objects.create(source=whatsapp, service="VISA", branch=branch)
    walk_in = LeadSource.objects.create(code="FAIR", name="Travel fair", kind=SourceKind.MANUAL)
    with pytest.raises(IntegrityError), transaction.atomic():
        Lead.objects.create(source=walk_in, service="VISA", branch=branch)


def test_manual_lead_form_offers_active_manual_sources_and_tags():
    LeadSource.objects.filter(code="EMAIL").update(is_active=False)
    CampaignTag.objects.create(name="Umrah early bird (sample)")
    CampaignTag.objects.create(name="Old campaign (sample)", is_active=False)
    form = ManualLeadForm()
    codes = [str(value) for value, _label in form.fields["source"].choices]
    assert codes[0] == "PHONE"  # no blank choice: the form opens on Phone call
    assert "PHONE" in codes and "WHATSAPP" not in codes and "EMAIL" not in codes
    tags = [str(label) for _value, label in form.fields["campaign_tag"].choices]
    assert "Umrah early bird (sample)" in tags and "Old campaign (sample)" not in tags
    assert [str(t) for t in LeadEditForm().fields["campaign_tag"].queryset] == [
        "Umrah early bird (sample)"
    ]


def test_create_manual_lead_with_a_staff_added_source_and_tag(make_user, branch):
    user = make_user(perms=["crm.add_lead"], levels={Module.CRM: DataLevel.OWN})
    fair = LeadSource.objects.create(code="FAIR", name="Travel fair", kind=SourceKind.MANUAL)
    tag = CampaignTag.objects.create(name="Winter fair 2026 (sample)")
    lead = create_manual_lead(
        {
            "contact_name": "Sample Customer",
            "contact_phone": "+8801700000099",
            "service": "TOUR",
            "source": fair,
            "campaign_tag": tag,
        },
        user,
    )
    assert lead.source == fair and lead.campaign_tag == tag and lead.owner == user


def test_create_manual_lead_defaults_to_phone_and_refuses_whatsapp(make_user):
    from core.exceptions import DomainError

    user = make_user(perms=["crm.add_lead"], levels={Module.CRM: DataLevel.OWN})
    data = {"contact_name": "Sample", "contact_phone": "+8801700000098", "service": "VISA"}
    assert create_manual_lead(data, user).source_id == "PHONE"
    with pytest.raises(DomainError):
        create_manual_lead(
            {**data, "service": "TOUR", "source": LeadSource.objects.get(code="WHATSAPP")}, user
        )


def test_settings_pages_for_sources_and_tags(client, superadmin, make_user):
    client.force_login(superadmin)
    for url in ("/settings/lead-sources/", "/settings/campaign-tags/"):
        assert client.get(url).status_code == 200
        assert client.get(url + "new/").status_code == 200
    response = client.post(
        "/settings/lead-sources/new/", {"name": "Facebook ad", "sort_order": 5, "is_active": "on"}
    )
    assert response.status_code == 302
    fb = LeadSource.objects.get(name="Facebook ad")
    assert fb.code == "FACEBOOK_AD" and fb.kind == SourceKind.MANUAL
    # Editing renames it but never changes the code leads point at.
    client.post(f"/settings/lead-sources/{fb.pk}/", {"name": "Facebook ads", "sort_order": 5})
    fb.refresh_from_db()
    assert (fb.code, fb.name, fb.is_active) == ("FACEBOOK_AD", "Facebook ads", False)
    # A system source can be renamed but not switched off.
    whatsapp = LeadSource.objects.get(code="WHATSAPP")
    client.post(f"/settings/lead-sources/{whatsapp.pk}/", {"name": "WhatsApp", "sort_order": 0})
    whatsapp.refresh_from_db()
    assert whatsapp.is_active
    response = client.post(
        "/settings/campaign-tags/new/",
        {"name": "Hajj 2027 (sample)", "sort_order": 1, "is_active": "on"},
    )
    assert response.status_code == 302 and CampaignTag.objects.filter(name="Hajj 2027 (sample)")
    client.force_login(make_user())
    assert client.get("/settings/lead-sources/").status_code == 404
    assert client.get("/settings/campaign-tags/").status_code == 404


def test_a_new_source_name_must_be_unique_and_get_a_free_code(client, superadmin):
    client.force_login(superadmin)
    client.post("/settings/lead-sources/new/", {"name": "Walk in", "sort_order": 1})
    assert LeadSource.objects.get(name="Walk in").code == "WALK_IN_2"
    response = client.post("/settings/lead-sources/new/", {"name": "Walk in", "sort_order": 1})
    assert response.status_code == 200 and "name" in response.context["form"].errors


def test_channel_icon_falls_back_for_staff_added_sources():
    assert channel_icon("WHATSAPP") == "whatsapp"
    assert channel_icon("FACEBOOK_AD") == "chat-dots"
