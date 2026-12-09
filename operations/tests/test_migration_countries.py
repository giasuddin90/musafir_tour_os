"""Data migration 0004: comma-separated checklist countries become links to `core.Country`."""

import pytest

from core.tests.migration_helpers import latest, migrate

OLD = [("operations", "0002_case_decided_at")]
NEW = [("operations", "0005_checklist_countries_link")]
SEEDED = [
    ("GB", "United Kingdom"),
    ("SA", "Saudi Arabia"),
    ("DE", "Germany"),
    ("FR", "France"),
    ("JP", "Japan"),
]


@pytest.mark.django_db(transaction=True)
def test_country_text_moves_into_links_and_back():
    back_to = latest("operations")
    try:
        apps = migrate(OLD + [("core", "0007_seed_countries")])
        # The seeded countries (core 0007) are gone if an earlier transaction=True test
        # flushed the database, so make the ones this test matches against.
        Seeded = apps.get_model("core", "Country")
        for code, name in SEEDED:
            Seeded.objects.get_or_create(code=code, defaults={"name": name})
        Template = apps.get_model("operations", "ChecklistTemplate")
        schengen = Template.objects.create(
            name="Schengen", service_type="VISA", countries="Schengen, Germany , France"
        )
        uk = Template.objects.create(name="UK", service_type="VISA", countries="United Kingdom, UK")
        saudi = Template.objects.create(name="Saudi", service_type="VISA", countries="KSA")
        odd = Template.objects.create(name="Odd", service_type="VISA", countries="Narnia, japan")
        anywhere = Template.objects.create(name="Any", service_type="VISA", countries="")

        apps = migrate(NEW)
        Template = apps.get_model("operations", "ChecklistTemplate")
        Country = apps.get_model("core", "Country")

        def codes(template):
            return set(
                Template.objects.get(pk=template.pk).countries.values_list("name", flat=True)
            )

        assert codes(schengen) == {"Germany", "France"}
        assert codes(uk) == {"United Kingdom"}
        assert codes(saudi) == {"Saudi Arabia"}
        assert codes(odd) == {"Narnia", "Japan"}
        assert Country.objects.get(name="Narnia").code is None
        assert codes(anywhere) == set()

        apps = migrate(OLD)
        Template = apps.get_model("operations", "ChecklistTemplate")
        assert Template.objects.get(pk=schengen.pk).countries == "France, Germany"
        assert Template.objects.get(pk=saudi.pk).countries == "Saudi Arabia"
        assert Template.objects.get(pk=anywhere.pk).countries == ""
    finally:
        migrate(back_to)
