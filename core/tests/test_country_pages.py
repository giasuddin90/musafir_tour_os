"""Country settings pages: rows, wording and the form layout."""

import pytest

from core.models import Country

pytestmark = pytest.mark.django_db


def test_country_list_rows(client, superadmin):
    Country.objects.filter(code="JP").update(is_active=False)
    client.force_login(superadmin)
    response = client.get("/settings/countries/?q=japan")
    assert "core/settings/_country_rows.html" in [t.name for t in response.templates]
    html = response.content.decode()
    assert '<span class="mono">JP</span>' in html
    assert "mf-status--inactive" in html
    assert 'placeholder="Country name or ISO code"' in html
    assert "Add country" in html


def test_country_form_layout(client, superadmin):
    client.force_login(superadmin)
    response = client.get("/settings/countries/new/")
    names = [t.name for t in response.templates]
    assert "core/settings/_country_fields.html" in names
    assert "core/settings/_country_help.html" in names
    assert response.context["form"].fields["code"].label == "ISO code"
    assert "Add country" in response.content.decode()
