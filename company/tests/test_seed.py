"""Company demo seed: sample profile and branch details, filled in only where blank."""

from io import StringIO

import pytest
from django.core.management import call_command

from company.models import Branch, CompanyProfile

pytestmark = pytest.mark.django_db


def test_demo_seed_fills_blank_details_with_samples_only(settings, tmp_path):
    settings.BASE_DIR = tmp_path  # `.env.demo` goes to the temp folder
    profile = CompanyProfile.load()
    profile.iata_code = "IATA-TYPED-BY-STAFF"
    profile.save()

    call_command("seed_release1", "--demo", stdout=StringIO())

    profile = CompanyProfile.load()
    assert profile.iata_code == "IATA-TYPED-BY-STAFF"  # never overwritten
    assert "SAMPLE" in profile.trade_licence_no and "SAMPLE" in profile.atab_no
    assert profile.address and profile.phone and profile.email and profile.website
    for branch in Branch.objects.filter(code__in=["DHK", "CTG"]):
        assert branch.name and branch.address and branch.phone and branch.email, branch

    before = CompanyProfile.load().updated_at
    call_command("seed_release1", "--demo", stdout=StringIO())
    assert CompanyProfile.load().updated_at == before  # nothing left to fill: no write
