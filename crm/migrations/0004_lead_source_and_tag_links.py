"""Schema: `Lead.source` and `Lead.campaign_tag` become links to the new tables.

`source` keeps its values (the source codes) and becomes a foreign key to `LeadSource.code`;
the owner rule is dropped first and added back unchanged afterwards. The text `campaign_tag` is
replaced by the link 0003 filled in.
"""

import django.db.models.deletion
from django.db import migrations, models

OWNER_RULE = models.CheckConstraint(
    condition=models.Q(
        ("owner__isnull", False), ("source__in", ["WHATSAPP", "MESSENGER"]), _connector="OR"
    ),
    name="crm_lead_owner_or_auto_source",
)


class Migration(migrations.Migration):
    """Link leads to LeadSource and CampaignTag."""

    dependencies = [
        ("crm", "0003_fill_sources_and_tags"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="lead", name="crm_lead_owner_or_auto_source"),
        migrations.AlterField(
            model_name="lead",
            name="source",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="leads",
                to="crm.leadsource",
                to_field="code",
            ),
        ),
        migrations.AddConstraint(model_name="lead", constraint=OWNER_RULE),
        migrations.RemoveField(model_name="lead", name="campaign_tag"),
        migrations.RenameField(
            model_name="lead", old_name="campaign_tag_link", new_name="campaign_tag"
        ),
        migrations.AlterField(
            model_name="lead",
            name="campaign_tag",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="leads",
                to="crm.campaigntag",
            ),
        ),
    ]
