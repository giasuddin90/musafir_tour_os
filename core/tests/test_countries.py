"""Countries (Feature Scope 005): a seeded table that checklists and other screens link to."""

import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse

from core.models import Country

pytestmark = pytest.mark.django_db


def test_the_migration_seeds_every_country():
    assert Country.objects.count() >= 240
    germany = Country.objects.get(code="DE")
    assert str(germany) == "Germany" and germany.is_active
    assert Country.objects.get(code="GB").name == "United Kingdom"
    assert Country.objects.get(code="BD").name == "Bangladesh"


def test_match_finds_by_name_or_code_ignoring_case():
    assert Country.objects.match(" germany ").code == "DE"
    assert Country.objects.match("th").name == "Thailand"
    assert Country.objects.match("Narnia") is None
    assert Country.objects.match("") is None


def test_names_are_unique_and_codes_unique_when_set():
    with pytest.raises(IntegrityError), transaction.atomic():
        Country.objects.create(name="Germany")
    with pytest.raises(IntegrityError), transaction.atomic():
        Country.objects.create(name="Germania", code="DE")
    Country.objects.create(name="Sample land A")
    Country.objects.create(name="Sample land B")  # several rows may have no code


def test_country_settings_pages(client, superadmin, make_user):
    client.force_login(superadmin)
    page = client.get(reverse("core:country-list"), {"q": "thai"})
    assert page.status_code == 200 and "Thailand" in page.content.decode()
    assert "Germany" not in page.content.decode()
    response = client.post(
        reverse("core:country-new"),
        {"name": "Sample island", "code": "", "is_active": "on"},
    )
    assert response.status_code == 302
    sample = Country.objects.get(name="Sample island")
    response = client.post(
        reverse("core:country-edit", args=[sample.pk]),
        {"name": "Sample island", "code": "xs", "is_active": ""},
    )
    sample.refresh_from_db()
    assert sample.code == "XS" and not sample.is_active
    bad = client.post(reverse("core:country-new"), {"name": "Other", "code": "D1"})
    assert bad.status_code == 200 and Country.objects.filter(name="Other").count() == 0

    client.force_login(make_user())
    assert client.get(reverse("core:country-list")).status_code == 404
    assert client.get(reverse("core:country-edit", args=[sample.pk])).status_code == 404
