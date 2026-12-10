"""T048 (company part): company settings screens."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from company.models import Branch, CompanyProfile, CompanySettings, MessageTemplate

pytestmark = pytest.mark.django_db
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 30


def test_company_profile(client, make_user):
    client.force_login(make_user())
    assert client.get("/settings/company/").status_code == 404
    client.force_login(make_user(perms=["company.change_companyprofile"]))
    response = client.post(
        "/settings/company/",
        {
            "name": "Musafir Tours Ltd",
            "trade_licence_no": "TL-1",
            "iata_code": "IATA-9",
            "atab_no": "A-1",
            "address": "Gulshan",
            "phone": "01711000000",
            "email": "a@b.co",
            "website": "",
            "logo": SimpleUploadedFile("logo.png", PNG, content_type="image/png"),
        },
    )
    assert response.status_code == 302
    profile = CompanyProfile.load()
    assert profile.name == "Musafir Tours Ltd"
    assert profile.logo.name.startswith("company/")


def test_preferences_vat_switch(client, make_user):
    client.force_login(make_user(perms=["company.change_companysettings"]))
    response = client.post(
        "/settings/preferences/",
        {
            "vat_enabled": "on",
            "vat_rate": "15",
            "lead_response_minutes": 30,
            "follow_up_reminder_minutes": 30,
            "passport_warning_months": 6,
            "vendor_due_alert_days": 3,
        },
    )
    assert response.status_code == 302
    from company.services import get_settings

    assert get_settings().vat_enabled is True
    assert CompanySettings.load().vat_rate == 15


def test_branches(client, make_user):
    client.force_login(
        make_user(perms=["company.view_branch", "company.add_branch", "company.change_branch"])
    )
    assert client.get("/settings/branches/").status_code == 200
    response = client.post(
        "/settings/branches/new/",
        {
            "name": "Sylhet",
            "code": "SYL",
            "address": "Zindabazar",
            "phone": "",
            "email": "",
            "is_active": "on",
            "hours_sat": "09:30-18:00",
        },
    )
    assert response.status_code == 302
    branch = Branch.objects.get(code="SYL")
    assert branch.working_hours["sat"] == ["09:30", "18:00"]
    bad = client.post("/settings/branches/new/", {"name": "X", "code": "x1", "is_active": "on"})
    assert bad.status_code == 200


def test_templates_validate_placeholders(client, make_user):
    client.force_login(
        make_user(
            perms=[
                "company.view_messagetemplate",
                "company.add_messagetemplate",
                "company.change_messagetemplate",
            ]
        )
    )
    assert client.get("/settings/templates/").status_code == 200
    bad = client.post(
        "/settings/templates/new/",
        {"key": "BIRTHDAY", "channel": "SMS", "body": "Hi {passport}", "is_active": "on"},
    )
    assert bad.status_code == 200
    good = client.post(
        "/settings/templates/new/",
        {"key": "BIRTHDAY", "channel": "SMS", "body": "Hi {customer_name}", "is_active": "on"},
    )
    assert good.status_code == 302
    assert MessageTemplate.objects.filter(key="BIRTHDAY").exists()


def test_profile_logo_preview_goes_through_its_view(client, make_user):
    """The logo is previewed from the logo view, never linked from MEDIA_URL."""
    client.force_login(make_user(perms=["company.change_companyprofile"]))
    html = client.get("/settings/company/").content.decode()
    assert "mf-logo-preview__img" not in html
    assert 'name="logo"' in html
    assert 'name="logo-clear"' not in html
    profile = CompanyProfile.load()
    profile.logo = SimpleUploadedFile("logo.png", PNG, content_type="image/png")
    profile.save()
    html = client.get("/settings/company/").content.decode()
    assert "/branding/logo/?v=" in html
    assert 'name="logo-clear"' in html
    assert "/media/" not in html
    assert "Licences" in html


def test_preferences_grouped(client, make_user):
    client.force_login(make_user(perms=["company.change_companysettings"]))
    html = client.get("/settings/preferences/").content.decode()
    assert "Alert windows" in html


def test_branch_list_rows(client, make_user):
    client.force_login(make_user(perms=["company.view_branch", "company.add_branch"]))
    Branch.objects.create(name="Sylhet", code="SYL", address="Zindabazar, Sylhet")
    html = client.get("/settings/branches/").content.decode()
    assert "Add branch" in html
    assert "Zindabazar, Sylhet" in html
    assert 'class="mono">SYL<' in html


def test_profile_remove_logo(client, make_user):
    """The hand-drawn "Remove logo" checkbox still clears the file."""
    client.force_login(make_user(perms=["company.change_companyprofile"]))
    profile = CompanyProfile.load()
    profile.logo = SimpleUploadedFile("logo.png", PNG, content_type="image/png")
    profile.save()
    response = client.post(
        "/settings/company/", {"name": "Musafir Tours", "logo-clear": "on", "address": "Gulshan"}
    )
    assert response.status_code == 302
    assert not CompanyProfile.load().logo


def test_branch_form_sections(client, make_user):
    client.force_login(make_user(perms=["company.add_branch"]))
    html = client.get("/settings/branches/new/").content.decode()
    assert "Working hours" in html
    assert 'name="hours_fri"' in html


def test_template_list_and_help(client, make_user):
    client.force_login(
        make_user(perms=["company.view_messagetemplate", "company.add_messagetemplate"])
    )
    MessageTemplate.objects.create(
        key="BIRTHDAY", channel="SMS", body="Happy birthday {customer_name}, from {company}"
    )
    html = client.get("/settings/templates/").content.decode()
    assert "Add template" in html
    assert "Happy birthday {customer_name}" in html
    help_html = client.get("/settings/templates/new/").content.decode()
    assert "Birthday greeting" in help_html
    assert "<code>{customer_name}</code>" in help_html
