"""Schema: the lead source and campaign tag tables (Feature Scope 007).

`Lead.campaign_tag_link` is a temporary column: 0003 fills it from the old text field and
0004 replaces the text field with it.
"""

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    """Create LeadSource and CampaignTag."""

    dependencies = [
        ("crm", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="LeadSource",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(
                        db_index=True, default=django.utils.timezone.now, editable=False
                    ),
                ),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("code", models.CharField(max_length=20, unique=True)),
                ("name", models.CharField(max_length=80, unique=True)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("WHATSAPP", "WhatsApp (automatic)"),
                            ("MESSENGER", "Messenger (automatic)"),
                            ("MANUAL", "Entered by staff"),
                        ],
                        default="MANUAL",
                        max_length=10,
                    ),
                ),
                ("is_active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveIntegerField(default=0)),
            ],
            options={
                "ordering": ["sort_order", "name"],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[A-Z0-9_]+$")),
                        name="crm_leadsource_code_format",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("kind", "MANUAL"),
                                models.Q(("code__in", ["WHATSAPP", "MESSENGER"]), _negated=True),
                            ),
                            models.Q(("code", "WHATSAPP"), ("kind", "WHATSAPP")),
                            models.Q(("code", "MESSENGER"), ("kind", "MESSENGER")),
                            _connector="OR",
                        ),
                        name="crm_leadsource_system_kind_matches_code",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="CampaignTag",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(
                        db_index=True, default=django.utils.timezone.now, editable=False
                    ),
                ),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=60, unique=True)),
                ("is_active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveIntegerField(default=0)),
            ],
            options={"ordering": ["sort_order", "name"]},
        ),
        migrations.AddField(
            model_name="lead",
            name="campaign_tag_link",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to="crm.campaigntag",
            ),
        ),
    ]
