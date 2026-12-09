"""Add the checklist → country links next to the old text field (filled in 0004)."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0007_seed_countries"),
        ("operations", "0002_case_decided_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="checklisttemplate",
            name="country_links",
            field=models.ManyToManyField(blank=True, related_name="+", to="core.country"),
        ),
    ]
