"""Data migration 0003: text sources and campaign tags move into tables, and back again."""

import pytest

from core.tests.migration_helpers import latest, make_base_rows, migrate

OLD = [("crm", "0001_initial")]
NEW = [("crm", "0004_lead_source_and_tag_links")]


@pytest.mark.django_db(transaction=True)
def test_sources_and_tags_move_into_tables_and_back():
    back_to = latest("crm")
    try:
        apps = migrate(OLD)
        rows = make_base_rows(apps)
        Lead = apps.get_model("crm", "Lead")
        common = {"service": "VISA", "branch": rows["dhk"], "owner": rows["user"]}
        tagged = Lead.objects.create(source="PHONE", campaign_tag="Eid offer", **common)
        same = Lead.objects.create(source="REFERRAL", campaign_tag=" Eid offer ", **common)
        plain = Lead.objects.create(source="WHATSAPP", campaign_tag="", **common)

        apps = migrate(NEW)
        Lead = apps.get_model("crm", "Lead")
        CampaignTag = apps.get_model("crm", "CampaignTag")
        assert Lead.objects.get(pk=tagged.pk).source_id == "PHONE"
        assert Lead.objects.get(pk=plain.pk).source_id == "WHATSAPP"
        assert CampaignTag.objects.get().name == "Eid offer"
        assert Lead.objects.get(pk=same.pk).campaign_tag.name == "Eid offer"
        assert Lead.objects.get(pk=plain.pk).campaign_tag_id is None

        apps = migrate(OLD)
        Lead = apps.get_model("crm", "Lead")
        assert Lead.objects.get(pk=tagged.pk).campaign_tag == "Eid offer"
        assert Lead.objects.get(pk=plain.pk).source == "WHATSAPP"
    finally:
        migrate(back_to)
