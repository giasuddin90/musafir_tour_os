"""Data: the standard lead sources become rows; campaign tag texts become tag rows.

Codes stay what `Lead.source` already holds (`PHONE`, `WHATSAPP`…), so 0004 can turn the
column into a foreign key without touching a lead. Reversing writes each lead's tag name back
into the text field and removes the rows again.
"""

from typing import Any

from django.db import migrations

# The sources that were fixed in code before this migration: (code, name, kind).
STANDARD_SOURCES = [
    ("WHATSAPP", "WhatsApp", "WHATSAPP"),
    ("MESSENGER", "Messenger", "MESSENGER"),
    ("PHONE", "Phone call", "MANUAL"),
    ("WALK_IN", "Walk-in", "MANUAL"),
    ("WEBSITE", "Website", "MANUAL"),
    ("INSTAGRAM", "Instagram", "MANUAL"),
    ("EMAIL", "Email", "MANUAL"),
    ("REFERRAL", "Referral", "MANUAL"),
    ("OTHER", "Other", "MANUAL"),
]


def forward(apps: Any, schema_editor: Any) -> None:
    """Create the source rows (plus any unknown code a lead holds) and the tag rows."""
    LeadSource = apps.get_model("crm", "LeadSource")
    CampaignTag = apps.get_model("crm", "CampaignTag")
    Lead = apps.get_model("crm", "Lead")
    for order, (code, name, kind) in enumerate(STANDARD_SOURCES):
        LeadSource.objects.get_or_create(
            code=code, defaults={"name": name, "kind": kind, "sort_order": order}
        )
    known = set(LeadSource.objects.values_list("code", flat=True))
    used = set(Lead._base_manager.values_list("source", flat=True).distinct())
    for code in sorted(used - known):
        LeadSource.objects.create(code=code, name=code.replace("_", " ").title(), sort_order=99)
    for lead in Lead._base_manager.exclude(campaign_tag=""):
        name = lead.campaign_tag.strip()
        if name:
            lead.campaign_tag_link, _created = CampaignTag.objects.get_or_create(name=name)
            lead.save(update_fields=["campaign_tag_link"])


def backward(apps: Any, schema_editor: Any) -> None:
    """Put tag names back into the text field; remove the rows."""
    Lead = apps.get_model("crm", "Lead")
    for lead in Lead._base_manager.filter(campaign_tag_link__isnull=False).select_related(
        "campaign_tag_link"
    ):
        lead.campaign_tag = lead.campaign_tag_link.name
        lead.campaign_tag_link = None
        lead.save(update_fields=["campaign_tag", "campaign_tag_link"])
    apps.get_model("crm", "CampaignTag").objects.all().delete()
    apps.get_model("crm", "LeadSource").objects.all().delete()


class Migration(migrations.Migration):
    """Fill LeadSource and CampaignTag from the old fixed values."""

    dependencies = [
        ("crm", "0002_leadsource_campaigntag"),
    ]

    operations = [migrations.RunPython(forward, backward)]
