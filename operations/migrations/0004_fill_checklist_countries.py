"""Split each checklist's comma-separated countries into links to `core.Country`."""

from django.db import migrations

# Short forms found in the old free-text lists. "Schengen" is not a country: the Schengen
# checklists already list every member state, so it is dropped.
ALIASES = {"uk": "GB", "ksa": "SA", "uae": "AE", "usa": "US", "turkey": "TR", "schengen": None}


def split(apps, schema_editor):
    """Link every name to a country; a name that matches none becomes a country without a code."""
    Template = apps.get_model("operations", "ChecklistTemplate")
    Country = apps.get_model("core", "Country")
    for template in Template.objects.exclude(countries=""):
        links = {}
        for raw in template.countries.split(","):
            name = raw.strip()
            if not name:
                continue
            key = name.lower()
            if key in ALIASES:
                if ALIASES[key] is None:
                    continue
                country = Country.objects.filter(code=ALIASES[key]).first()
            else:
                country = (
                    Country.objects.filter(name__iexact=name).first()
                    or Country.objects.filter(code__iexact=name).first()
                )
            if country is None:
                country = Country.objects.create(name=name[:80])
            links[country.pk] = country  # "United Kingdom, UK" is one country
        template.country_links.set(links.values())


def join(apps, schema_editor):
    """Write the linked names back as text."""
    Template = apps.get_model("operations", "ChecklistTemplate")
    for template in Template.objects.all():
        names = sorted(template.country_links.values_list("name", flat=True))
        template.countries = ", ".join(names)[:400]
        template.save(update_fields=["countries"])


class Migration(migrations.Migration):
    dependencies = [("operations", "0003_checklist_country_links")]

    operations = [migrations.RunPython(split, join)]
