"""Drop the old text field; the links take its name."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("operations", "0004_fill_checklist_countries")]

    operations = [
        migrations.RemoveField(model_name="checklisttemplate", name="countries"),
        migrations.RenameField(
            model_name="checklisttemplate", old_name="country_links", new_name="countries"
        ),
        migrations.AlterField(
            model_name="checklisttemplate",
            name="countries",
            field=models.ManyToManyField(
                blank=True,
                help_text="Countries this list applies to (none = any country).",
                related_name="checklist_templates",
                to="core.country",
            ),
        ),
    ]
