"""Data migration company 0004: the head office's contact details fill a blank company profile."""

import pytest

from core.tests.migration_helpers import latest, migrate

BEFORE = [("company", "0003_alter_messagetemplate_key")]
AFTER = [("company", "0004_head_office_contact_to_profile")]


@pytest.mark.django_db(transaction=True)
def test_blank_profile_fields_take_the_head_office_details():
    back_to = latest("company")
    try:
        apps = migrate(BEFORE)
        Branch = apps.get_model("company", "Branch")
        Profile = apps.get_model("company", "CompanyProfile")
        Branch.objects.create(name="Closed", code="OLD", address="Old road", is_active=False)
        Branch.objects.create(
            name="Dhaka",
            code="DHK",
            address="House 12, Gulshan (sample)",
            phone="+8801711000001",
            email="dhaka@musafir.test",
        )
        Branch.objects.create(name="Chattogram", code="CTG", address="Agrabad (sample)")
        Profile.objects.create(pk=1, name="Musafir Tours", phone="+8801700000000")

        apps = migrate(AFTER)
        profile = apps.get_model("company", "CompanyProfile").objects.get(pk=1)
        assert profile.address == "House 12, Gulshan (sample)"
        assert profile.phone == "+8801700000000"  # already filled in: kept
        assert profile.email == "dhaka@musafir.test"
    finally:
        migrate(back_to)
