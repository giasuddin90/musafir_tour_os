"""Document checklist settings pages: rows with document counts, form sections and help."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from core.models import Country
from operations.models import ChecklistItem, ChecklistTemplate

pytestmark = pytest.mark.django_db


def _checklist(name, *, optional=0, mandatory=2, countries=(), **extra):
    template = ChecklistTemplate.objects.create(name=name, service_type="VISA", **extra)
    for i in range(mandatory):
        ChecklistItem.objects.create(template=template, position=i, name=f"Doc {i}")
    for i in range(optional):
        ChecklistItem.objects.create(
            template=template, position=10 + i, name=f"Extra {i}", is_mandatory=False
        )
    template.countries.set(Country.objects.filter(code__in=countries))
    return template


def _queries(client, url) -> int:
    with CaptureQueriesContext(connection) as ctx:
        client.get(url)
    return len(ctx.captured_queries)


def test_checklist_list_rows(client, superadmin):
    _checklist("Japan tourist", mandatory=6, optional=2, countries=["JP"], visa_type="Tourist")
    _checklist("Any visa", mandatory=1)
    client.force_login(superadmin)
    response = client.get("/settings/checklists/")
    assert "operations/settings/_checklist_rows.html" in [t.name for t in response.templates]
    html = response.content.decode()
    assert "bi-passport" in html
    assert "8 documents" in html
    assert "2 optional" in html
    assert "1 document" in html
    assert "Japan" in html
    assert "Any country" in html
    assert "Any visa type" in html
    assert "Add checklist" in html


def test_country_search_does_not_multiply_counts(client, superadmin):
    _checklist("Schengen", mandatory=3, countries=["DE", "FR"])
    client.force_login(superadmin)
    html = client.get("/settings/checklists/?q=a").content.decode()
    assert "3 documents" in html
    assert "6 documents" not in html


def test_checklist_list_query_count_does_not_grow(client, superadmin):
    client.force_login(superadmin)
    _checklist("One", countries=["JP"])
    before = _queries(client, "/settings/checklists/")
    for i in range(4):
        _checklist(f"More {i}", optional=1, countries=["DE", "FR"])
    assert _queries(client, "/settings/checklists/") == before


def test_checklist_form_sections_and_help(client, superadmin):
    client.force_login(superadmin)
    response = client.get("/settings/checklists/new/")
    names = [t.name for t in response.templates]
    assert "operations/settings/_checklist_fields.html" in names
    assert "operations/settings/_checklist_help.html" in names
    form = response.context["form"]
    assert form.fields["visa_type"].help_text == "Only for this visa type. Leave blank for any."
    html = response.content.decode()
    for heading in ("Checklist", "Documents"):
        assert f">{heading}</h2>" in html
    assert "Add checklist" in html
