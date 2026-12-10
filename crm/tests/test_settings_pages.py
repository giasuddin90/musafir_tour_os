"""CRM settings pages: assignment rules, loss reasons, lead sources and campaign tags."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from crm.models import AssignmentRule, CampaignTag, Lead, LeadSource, LossReason

pytestmark = pytest.mark.django_db


def make_lead(branch, **extra):
    fields = {"contact_name": "Rahim", "source_id": "WHATSAPP", "service": "VISA", "branch": branch}
    return Lead.objects.create(**{**fields, **extra})


def _queries(client, url) -> int:
    with CaptureQueriesContext(connection) as ctx:
        client.get(url)
    return len(ctx.captured_queries)


def _templates(response) -> list[str]:
    return [t.name for t in response.templates]


def test_rule_list_rows(client, superadmin, make_user, branch):
    visa = AssignmentRule.objects.create(
        name="Visa desk", priority=10, service="VISA", strategy="ROUND_ROBIN", branch=branch
    )
    visa.pool.add(make_user(), make_user())
    AssignmentRule.objects.create(
        name="Everything else", priority=900, strategy="MANUAL", response_minutes=30
    )
    client.force_login(superadmin)
    response = client.get("/settings/assignment-rules/")
    assert "crm/settings/_rule_rows.html" in _templates(response)
    html = response.content.decode()
    assert "Round robin" in html
    assert "Any service" in html
    assert "Any branch" in html
    assert "Dhaka" in html
    assert "2 staff" in html
    assert "Company default" in html
    assert "30 min" in html
    assert "Add assignment rule" in html
    assert "lowest priority number" in html


def test_rule_list_query_count_does_not_grow(client, superadmin, make_user):
    client.force_login(superadmin)
    AssignmentRule.objects.create(name="A", strategy="MANUAL").pool.add(make_user())
    before = _queries(client, "/settings/assignment-rules/")
    for i in range(4):
        AssignmentRule.objects.create(name=f"R{i}", strategy="FIXED_USER").pool.add(make_user())
    assert _queries(client, "/settings/assignment-rules/") == before


def test_rule_form_sections_and_translated_help(client, superadmin):
    client.force_login(superadmin)
    response = client.get("/settings/assignment-rules/new/")
    assert "crm/settings/_rule_fields.html" in _templates(response)
    form = response.context["form"]
    assert form.fields["service"].help_text == "Leave blank to match any service."
    assert form.fields["is_active"].label == "Active"
    html = response.content.decode()
    for heading in ("Which leads", "Who gets them"):
        assert f">{heading}</h2>" in html
    assert "How assignment rules work" in html
    assert "Add assignment rule" in html


def test_loss_reason_list_counts_leads_but_not_deleted_ones(client, superadmin, branch):
    price = LossReason.objects.create(name="Price too high", sort_order=1)
    LossReason.objects.create(name="Went elsewhere", sort_order=2)
    make_lead(branch, stage="LOST", loss_reason=price)
    make_lead(branch, stage="LOST", loss_reason=price)
    make_lead(branch, stage="LOST", loss_reason=price).soft_delete()
    client.force_login(superadmin)
    response = client.get("/settings/loss-reasons/")
    assert "crm/settings/_lead_count_rows.html" in _templates(response)
    html = response.content.decode()
    assert "Used by 2 leads" in html
    assert "Not used yet" in html
    assert "Add loss reason" in html


def test_loss_reason_form_wording(client, superadmin):
    client.force_login(superadmin)
    response = client.get("/settings/loss-reasons/new/")
    assert "crm/settings/_order_fields.html" in _templates(response)
    assert response.context["form"].fields["sort_order"].label == "Order"
    assert "How loss reasons are used" in response.content.decode()


def test_lead_source_list_rows(client, superadmin, branch):
    make_lead(branch, source_id="WHATSAPP")
    client.force_login(superadmin)
    response = client.get("/settings/lead-sources/")
    assert "crm/settings/_source_rows.html" in _templates(response)
    html = response.content.decode()
    assert "bi-whatsapp" in html
    assert '<span class="mono">WHATSAPP</span>' in html
    assert "WhatsApp (automatic)" in html
    assert "Used by 1 lead" in html
    assert "Add lead source" in html


def test_lead_source_form_explains_the_fixed_code(client, superadmin):
    whatsapp = LeadSource.objects.get(code="WHATSAPP")
    client.force_login(superadmin)
    response = client.get(f"/settings/lead-sources/{whatsapp.pk}/")
    assert "crm/settings/_order_fields.html" in _templates(response)
    html = response.content.decode()
    assert "How lead sources are used" in html
    assert "this source stays on" in html


def test_campaign_tag_list_and_form(client, superadmin, branch):
    eid = CampaignTag.objects.create(name="Eid offer 2026", sort_order=1)
    make_lead(branch, campaign_tag=eid)
    client.force_login(superadmin)
    response = client.get("/settings/campaign-tags/")
    assert "crm/settings/_lead_count_rows.html" in _templates(response)
    html = response.content.decode()
    assert "Used by 1 lead" in html
    assert "Add campaign tag" in html
    html = client.get("/settings/campaign-tags/new/").content.decode()
    assert "How campaign tags are used" in html


@pytest.mark.parametrize(
    "url", ["/settings/loss-reasons/", "/settings/lead-sources/", "/settings/campaign-tags/"]
)
def test_lead_count_lists_query_count_does_not_grow(client, superadmin, branch, url):
    def add(i):
        reason = LossReason.objects.create(name=f"Reason {i}")
        tag = CampaignTag.objects.create(name=f"Tag {i}")
        LeadSource.objects.create(name=f"Source {i}")
        make_lead(branch, stage="LOST", loss_reason=reason, campaign_tag=tag)

    client.force_login(superadmin)
    add(0)
    before = _queries(client, url)
    for i in range(1, 4):
        add(i)
    assert _queries(client, url) == before
